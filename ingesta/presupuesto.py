"""Ingesta de Presupuesto Abierto (Ministerio de Economía, Secretaría de Hacienda):
el gasto de la Administración Nacional (crédito y ejecución, mes a mes) y sus
recursos, con datos que Hacienda actualiza a diario.

Qué baja: por cada año, dos archivos ZIP con un CSV adentro
(credito-mensual-AAAA.zip, ~13 MB, y recursos-mensual-AAAA.zip, ~150 KB).
El CSV de gasto trae unas 420.000 filas con todo el detalle (programa, obra,
partida...). Acá se resume a las dimensiones que usa el sitio (unas 27.000 filas
por año) y eso es lo que se guarda.

Historia: el año en curso se vuelve a bajar todos los días. Los años anteriores
quedan guardados y se completan hacia atrás de a uno por corrida, hasta ANIO_INICIO.
El año anterior se refresca mientras Hacienda lo sigue ajustando (enero a marzo).

Seguridad (OWASP A08/A10, API10 "consumo inseguro de APIs"):
- Un solo servidor y nombres de archivo armados acá (lista blanca): no sigue links.
- Si una redirección saca del servidor de Hacienda, se descarta.
- Tope de tamaño de descarga y del CSV descomprimido (contra "zip bombs"),
  verificación de firma ZIP y un único archivo .csv adentro, que nunca se
  extrae con el nombre que trae el ZIP.
- El CSV se lee como texto y se suman números: nada de lo que trae se ejecuta.
- Suave con el servidor: pocas descargas por corrida, con pausa entre una y otra,
  y no más de una actualización cada 20 horas (corta las conexiones si se le pide mucho).
- Nunca corta la corrida: los problemas quedan en estado_presupuesto.json y los
  revisa ingesta/alertas.py. Si algo falla se conservan los datos anteriores.

Salida: data/parquet/presupuesto_gasto.parquet, presupuesto_recursos.parquet y
estado_presupuesto.json. Importes en millones de pesos corrientes.
"""

from __future__ import annotations

import io
import json
import os
import re
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
DIR = RAIZ / "data" / "parquet"
GASTO = DIR / "presupuesto_gasto.parquet"
RECURSOS = DIR / "presupuesto_recursos.parquet"
ESTADO = DIR / "estado_presupuesto.json"
SERVIDOR = "dgsiaf-repo.mecon.gob.ar"
BASE = f"https://{SERVIDOR}/repository/pa/datasets"
HEADERS = {"User-Agent": "indec-dashboard/1.0 (+https://github.com/lautarorodriguezlopez/indec-dashboard)"}
MAX_ZIP = 120 * 1024 * 1024
MAX_CSV = 2 * 1024 ** 3
ANIO_INICIO = 2017
PAUSA = 40  # segundos entre descargas
HORAS_MINIMAS = 20
MAX_DIAS = 12  # sin actualización de Hacienda: se marca atrasada
HOY = date.today()
MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
         "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}

num = lambda c: f"sum(try_cast(replace({c}, ',', '.') as double))"  # noqa: E731
SQL_GASTO = f"""
select cast(impacto_presupuestario_anio as integer) anio, cast(impacto_presupuestario_mes as integer) mes,
       caracter_desc caracter,
       cast(jurisdiccion_id as integer) jurisdiccion_id, jurisdiccion_desc jurisdiccion,
       cast(finalidad_id as integer) finalidad_id, finalidad_desc finalidad,
       cast(funcion_id as integer) funcion_id, funcion_desc funcion,
       cast(inciso_id as integer) inciso_id, inciso_desc inciso,
       cast(ubicacion_geografica_id as integer) ubicacion_id, ubicacion_geografica_desc ubicacion,
       {num('credito_presupuestado')} presupuestado, {num('credito_vigente')} vigente,
       {num('credito_comprometido')} comprometido, {num('credito_devengado')} devengado, {num('credito_pagado')} pagado,
       max(ultima_actualizacion_fecha) actualizacion
from t group by all
"""
SQL_RECURSOS = f"""
select cast(impacto_presupuestario_anio as integer) anio, cast(impacto_presupuestario_mes as integer) mes,
       caracter_desc caracter, tipo_desc tipo, clase_desc clase, concepto_desc concepto,
       {num('recurso_inicial')} inicial, {num('recurso_vigente')} vigente, {num('recurso_ingresado_percibido')} percibido,
       max(ultima_actualizacion_fecha) actualizacion
from t group by all
"""


def bajar(cual: str, anio: int) -> bytes:
    if cual not in ("credito-mensual", "recursos-mensual") or not (1995 <= anio <= HOY.year):
        raise ValueError("archivo no permitido")
    url = f"{BASE}/{anio}/{cual}-{anio}.zip"
    error = None
    for intento in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=180) as r:
                final = urllib.parse.urlparse(r.geturl())
                if final.scheme != "https" or final.hostname != SERVIDOR:
                    raise RuntimeError(f"redirección fuera de Hacienda: {final.hostname}")
                datos = r.read(MAX_ZIP + 1)
            if len(datos) > MAX_ZIP:
                raise RuntimeError("archivo más grande que el tope permitido")
            if not datos.startswith(b"PK\x03\x04"):
                raise RuntimeError("la respuesta no es un ZIP (¿Hacienda movió el archivo?)")
            return datos
        except urllib.error.HTTPError as e:
            error = e
            if e.code == 404:
                raise FileNotFoundError(f"{cual}-{anio}.zip todavía no está publicado") from e
        except Exception as e:  # noqa: BLE001
            error = e
            if "no es un ZIP" in str(e) or "tope" in str(e):
                break
        time.sleep(60 * (intento + 1))
    raise RuntimeError(f"{type(error).__name__}: {error}")


def resumir(datos: bytes, sql: str) -> pd.DataFrame:
    import duckdb

    z = zipfile.ZipFile(io.BytesIO(datos))
    csvs = [i for i in z.infolist() if i.filename.lower().endswith(".csv")]
    if len(z.infolist()) != 1 or len(csvs) != 1:
        raise RuntimeError("el ZIP no trae un único CSV")
    if csvs[0].file_size > MAX_CSV:
        raise RuntimeError("el CSV descomprimido supera el tope permitido")
    with tempfile.TemporaryDirectory() as tmp:
        destino = Path(tmp) / "datos.csv"  # nombre propio: no se usa el que viene en el ZIP
        with z.open(csvs[0]) as src, open(destino, "wb") as dst:
            while bloque := src.read(8 * 1024 * 1024):
                dst.write(bloque)
        con = duckdb.connect()
        con.execute(f"create view t as select * from read_csv('{destino.as_posix()}', header=true, all_varchar=true, delim=',', quote='\"')")
        df = con.execute(sql).df()
        con.close()
    if df.empty:
        raise RuntimeError("el archivo vino vacío")
    return df


def fecha_actualizacion(texto: str | None) -> date | None:
    """'Última actualización del ejercicio 2026: 22 Diciembre 2026.' -> date(2026, 12, 22)"""
    m = re.search(r"(\d{1,2})\s+([A-Za-zñ]+)\s+(\d{4})", str(texto or ""))
    if not m or m.group(2).lower() not in MESES:
        return None
    try:
        return date(int(m.group(3)), MESES[m.group(2).lower()], int(m.group(1)))
    except ValueError:
        return None


def main() -> int:
    DIR.mkdir(parents=True, exist_ok=True)
    previo = json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() else {}
    ahora = datetime.now(timezone.utc)
    ultima_ok = previo.get("ultima_descarga_ok")
    if ultima_ok and GASTO.exists() and RECURSOS.exists() and os.environ.get("PRESUPUESTO_FORZAR") != "1":
        horas = (ahora - datetime.fromisoformat(ultima_ok)).total_seconds() / 3600
        if horas < HORAS_MINIMAS:
            print(f"Presupuesto: última descarga hace {horas:.0f} h; no se vuelve a pedir hasta las {HORAS_MINIMAS} h.")
            return 0

    gasto = pd.read_parquet(GASTO) if GASTO.exists() else pd.DataFrame()
    recursos = pd.read_parquet(RECURSOS) if RECURSOS.exists() else pd.DataFrame()
    tengo = set(gasto["anio"].unique()) & set(recursos["anio"].unique()) if len(gasto) and len(recursos) else set()

    anios = [HOY.year]
    if HOY.year - 1 not in tengo or HOY.month <= 3:
        anios.append(HOY.year - 1)
    faltan = [a for a in range(HOY.year - 2, ANIO_INICIO - 1, -1) if a not in tengo]
    if faltan and len(anios) == 1:
        anios.append(faltan[0])  # completa la historia de a un año por corrida

    notas, errores, primera = [], [], True
    for anio in anios:
        nuevos = {}
        try:
            for cual, sql in (("credito-mensual", SQL_GASTO), ("recursos-mensual", SQL_RECURSOS)):
                if not primera:
                    time.sleep(PAUSA)
                primera = False
                nuevos[cual] = resumir(bajar(cual, anio), sql)
        except FileNotFoundError as e:
            # En los primeros días de enero el año nuevo todavía no existe: no es una falla
            (notas if anio == HOY.year and HOY.month == 1 else errores).append(f"{anio}: {e}")
            continue
        except Exception as e:  # noqa: BLE001
            errores.append(f"{anio}: {str(e)[:200]}")
            continue
        g, r = nuevos["credito-mensual"], nuevos["recursos-mensual"]
        if set(g["anio"].unique()) != {anio} or set(r["anio"].unique()) != {anio}:
            errores.append(f"{anio}: el archivo trae otro ejercicio")
            continue
        gasto = pd.concat([gasto[gasto["anio"] != anio] if len(gasto) else gasto, g], ignore_index=True)
        recursos = pd.concat([recursos[recursos["anio"] != anio] if len(recursos) else recursos, r], ignore_index=True)
        print(f"ok    {anio}: gasto {len(g)} filas, recursos {len(r)} filas")

    if len(gasto):
        gasto.sort_values(["anio", "mes"]).to_parquet(GASTO, index=False)
        recursos.sort_values(["anio", "mes"]).to_parquet(RECURSOS, index=False)

    act = None
    if len(gasto):
        actual = gasto[gasto["anio"] == gasto["anio"].max()]
        act = fecha_actualizacion(actual["actualizacion"].iloc[0])
    ok_actual = not any(e.startswith(f"{HOY.year}:") for e in errores)
    en_enero_sin_anio = any(n.startswith(f"{HOY.year}:") for n in notas)
    atrasada = bool(act) and (HOY - act).days > MAX_DIAS and not en_enero_sin_anio
    for e in errores:
        print(f"FALLÓ {e}")
    ESTADO.write_text(json.dumps({
        "generado": ahora.isoformat(timespec="seconds"),
        "ultima_descarga_ok": ahora.isoformat(timespec="seconds") if ok_actual and len(gasto) else ultima_ok,
        "fuente": "Presupuesto Abierto (Ministerio de Economía, Secretaría de Hacienda)",
        "ok": ok_actual and len(gasto) > 0,
        "errores": errores,
        "notas": notas,
        "actualizado": act.isoformat() if act else None,
        "atrasada": atrasada,
        "anios": sorted(int(a) for a in gasto["anio"].unique()) if len(gasto) else [],
        "filas_gasto": int(len(gasto)),
        "filas_recursos": int(len(recursos)),
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
