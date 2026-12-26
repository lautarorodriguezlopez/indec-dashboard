"""Revisa el estado de la ingesta y falla si hay algo que atender.

Corre como último paso del workflow: si falla, GitHub te manda un mail
avisando que la corrida no salió bien. Motivos:
- algún servicio del Catálogo API-INDEC no se pudo actualizar;
- alguna serie de datos.gob.ar o de las planillas del INDEC no se pudo leer;
- al token le quedan menos de DIAS_AVISO días;
- (solo los lunes, en la pasada principal, para no mandar un mail por día) hay series atrasadas.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

DIAS_AVISO = 15
DIR = Path(__file__).resolve().parent.parent / "data" / "parquet"

estado = json.loads((DIR / "estado.json").read_text(encoding="utf-8"))
problemas, avisos = [], []

for s in estado["servicios"]:
    if not s.get("ok"):
        problemas.append(f"{s['tabla']}: {s.get('error')}")

dias = estado.get("token_dias_restantes")
if dias is not None and dias < DIAS_AVISO:
    problemas.append(
        f"el token vence el {estado['token_vence']} (quedan {dias} días): "
        "generá uno nuevo en api.indec.gob.ar y actualizá el secreto INDEC_API_TOKEN"
    )

archivo_series = DIR / "estado_series.json"
if archivo_series.exists():
    es = json.loads(archivo_series.read_text(encoding="utf-8"))
    for s in es["series"]:
        if s.get("respaldo"):  # respaldo de una planilla del INDEC: si falla, solo se anota
            if not s.get("ok"):
                print(f"::notice::serie de respaldo {s['clave']} no respondió: {s.get('error')}")
            continue
        if not s.get("ok"):
            problemas.append(f"serie {s['clave']} ({s['id']}): {s.get('error')}")
        elif s.get("atrasada"):
            avisos.append(f"serie {s['clave']} atrasada: último dato {s.get('ultimo')} ({s.get('dias')} días)")
else:
    problemas.append("no se generó estado_series.json (falló la ingesta de datos.gob.ar)")

archivo_planillas = DIR / "estado_planillas.json"
if archivo_planillas.exists():
    ep = json.loads(archivo_planillas.read_text(encoding="utf-8"))
    for s in ep["series"]:
        if not s.get("ok"):
            problemas.append(f"planilla {s['id']} / {s['clave']}: {s.get('error')}")
        elif s.get("atrasada"):
            avisos.append(f"planilla {s['clave']} atrasada: último dato {s.get('ultimo')}")
else:
    problemas.append("no se generó estado_planillas.json (falló la lectura de planillas del INDEC)")

archivo_bcra = DIR / "estado_bcra.json"
if archivo_bcra.exists():
    eb = json.loads(archivo_bcra.read_text(encoding="utf-8"))
    for s in eb["series"]:
        if not s.get("ok"):
            problemas.append(f"BCRA {s['clave']} (id {s['id']}): {s.get('error')}")
        elif s.get("atrasada"):
            avisos.append(f"BCRA {s['clave']} sin dato nuevo: último {s.get('ultimo')} ({s.get('dias')} días)")
else:
    problemas.append("no se generó estado_bcra.json (falló la ingesta del BCRA)")

for a in avisos:
    print(f"::warning::{a}")
# Resumen semanal por mail: los lunes (hora argentina) y solo en la pasada principal del día
hoy_ar = datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()
if avisos and hoy_ar.weekday() == 0 and os.environ.get("PRINCIPAL", "1") == "1":
    problemas.append(f"{len(avisos)} serie(s) atrasadas (ver avisos)")

if problemas:
    for p in problemas:
        print(f"::error::{p}")
    sys.exit(1)

detalle = "todas las series al día" if not avisos else f"{len(avisos)} serie(s) atrasada(s) en su fuente (ver avisos)"
print(f"Todo OK: {estado['servicios_ok']} de {estado['servicios_total']} servicios; {detalle}.")
