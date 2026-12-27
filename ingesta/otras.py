"""Otras fuentes oficiales que publican un archivo abierto con una serie útil
para el tablero. Por ahora:

- BA Data (Gobierno de la Ciudad de Buenos Aires, Dirección General de
  Estadística y Censos): precio de publicación de departamentos en alquiler,
  por cantidad de ambientes.

Seguridad (OWASP A08/A10, API10): lista blanca fija de direcciones (no sigue
links ni consulta catálogos), se descartan las redirecciones fuera del servidor
esperado, tope de tamaño, y el CSV se lee como datos. Nunca corta la corrida:
los problemas quedan en estado_otras.json y los revisa ingesta/alertas.py; si
una fuente falla se conservan sus datos anteriores.

Salida: data/parquet/otras.parquet y estado_otras.json (mismo esquema que
planillas.parquet).
"""

from __future__ import annotations

import io
import json
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
DIR = RAIZ / "data" / "parquet"
ARCHIVO = DIR / "otras.parquet"
ESTADO = DIR / "estado_otras.json"
HEADERS = {"User-Agent": "indec-dashboard/1.0 (+https://github.com/lautarorodriguezlopez/indec-dashboard)"}
MAX_BYTES = 5 * 1024 * 1024
HOY = date.today()


def bajar(url: str) -> bytes:
    esperado = urllib.parse.urlparse(url).hostname
    error = None
    for intento in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60) as r:
                final = urllib.parse.urlparse(r.geturl())
                if final.scheme != "https" or final.hostname != esperado:
                    raise RuntimeError(f"redirección fuera de {esperado}: {final.hostname}")
                datos = r.read(MAX_BYTES + 1)
            if len(datos) > MAX_BYTES:
                raise RuntimeError("archivo más grande que el tope permitido")
            if datos.lstrip()[:1] == b"<":
                raise RuntimeError("la respuesta no es un CSV (¿movieron el archivo?)")
            return datos
        except Exception as e:  # noqa: BLE001
            error = e
            if "no es un CSV" in str(e) or "tope" in str(e):
                break
            time.sleep(4 * (intento + 1))
    raise RuntimeError(f"{type(error).__name__}: {error}")


def alquileres(datos: bytes) -> dict[str, pd.Series]:
    """CSV 'anio;mes;ambientes;precio' -> una serie mensual por cantidad de ambientes."""
    df = pd.read_csv(io.BytesIO(datos), sep=";", dtype=str, encoding="utf-8-sig")
    df.columns = [c.strip().lower() for c in df.columns]
    if not {"anio", "mes", "ambientes", "precio"} <= set(df.columns):
        raise RuntimeError(f"columnas inesperadas: {list(df.columns)[:6]}")
    for c in ("anio", "mes", "ambientes"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["precio"] = pd.to_numeric(df["precio"].str.replace(",", ".", regex=False), errors="coerce")
    df = df.dropna()
    df = df[(df["anio"].between(2000, HOY.year)) & (df["mes"].between(1, 12)) & (df["precio"] > 0)]
    df["fecha"] = pd.to_datetime(dict(year=df["anio"].astype(int), month=df["mes"].astype(int), day=1))
    return {f"alquiler_{int(a)}amb": g.drop_duplicates("fecha", keep="last").set_index("fecha")["precio"].sort_index()
            for a, g in df.groupby("ambientes") if int(a) in (1, 2, 3)}


FUENTES = [
    {
        "url": "https://cdn.buenosaires.gob.ar/datosabiertos/datasets/direccion-general-de-estadisticas-y-censos/alquileres/precios_alquileres.csv",
        "fuente": "BA Data (Gobierno de la Ciudad de Buenos Aires)",
        "leer": alquileres,
        "max_dias": 200,  # la Ciudad lo publica con unos tres meses de demora
        "series": [
            ("alquiler_1amb", "precios", "Alquiler de un departamento de 1 ambiente en la Ciudad de Buenos Aires", "Pesos por mes", "M"),
            ("alquiler_2amb", "precios", "Alquiler de un departamento de 2 ambientes en la Ciudad de Buenos Aires", "Pesos por mes", "M"),
            ("alquiler_3amb", "precios", "Alquiler de un departamento de 3 ambientes en la Ciudad de Buenos Aires", "Pesos por mes", "M"),
        ],
    },
]


def main() -> int:
    DIR.mkdir(parents=True, exist_ok=True)
    previo = pd.read_parquet(ARCHIVO) if ARCHIVO.exists() else pd.DataFrame()
    partes, estado = [], []
    for fu in FUENTES:
        leidas, err = {}, None
        try:
            leidas = fu["leer"](bajar(fu["url"]))
        except Exception as e:  # noqa: BLE001
            err = str(e)[:200]
        for clave, grupo, titulo, unidad, frec in fu["series"]:
            info = {"clave": clave, "id": fu["url"].rsplit("/", 1)[-1], "grupo": grupo, "nombre": titulo, "unidad": unidad,
                    "frecuencia": frec, "fuente": fu["fuente"], "ok": False, "error": None, "ultimo": None,
                    "atrasada": False, "discontinuada": False}
            try:
                if err:
                    raise RuntimeError(err)
                s = leidas.get(clave)
                if s is None or len(s) < 4:
                    raise RuntimeError("la serie no vino en el archivo")
                df = pd.DataFrame({"fecha": s.index, "valor": s.values})
                info.update(ok=True, filas=len(df))
            except Exception as e:  # noqa: BLE001
                info["error"] = str(e)[:200]
                df = previo[previo["clave"] == clave][["fecha", "valor"]] if not previo.empty else pd.DataFrame()
            if not df.empty:
                df = df.assign(clave=clave, id=info["id"], grupo=grupo, nombre=titulo, unidad=unidad, frecuencia=frec)
                f = pd.to_datetime(df["fecha"])
                df["anio"], df["mes"] = f.dt.year.astype("int32"), f.dt.month.astype("int32")
                partes.append(df)
                info["ultimo"] = f.max().strftime("%Y-%m")
                info["atrasada"] = (HOY - f.max().date()).days > fu["max_dias"]
            estado.append(info)
            print(f"{'ok' if info['ok'] else 'FALLÓ':5} {clave:22} {info['ultimo']}  {info['error'] or ''}")
    if partes:
        pd.concat(partes, ignore_index=True).to_parquet(ARCHIVO, index=False)
    ESTADO.write_text(json.dumps({
        "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fuente": "Otras fuentes oficiales (BA Data)",
        "series_ok": sum(s["ok"] for s in estado),
        "series_total": len(estado),
        "atrasadas": sum(s["atrasada"] for s in estado),
        "series": estado,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
