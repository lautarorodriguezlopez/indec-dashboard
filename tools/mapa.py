"""Genera site/mapa.json: el contorno simplificado de las 24 jurisdicciones, listo
para dibujar como SVG. Se corre a mano cuando haga falta rehacer el mapa:

    curl -o geo.json https://apis.datos.gob.ar/georef/api/v2.0/provincias.geojson
    python tools/mapa.py geo.json

Fuente: API Georef (datos.gob.ar), con geometrías del Instituto Geográfico Nacional.
Por escala no se dibujan la Antártida ni las islas Georgias y Sandwich del Sur
(sí Tierra del Fuego y las Islas Malvinas).
"""
import json, math, sys
from pathlib import Path

ORIGEN = Path(sys.argv[1] if len(sys.argv) > 1 else "geo.json")
DESTINO = Path(__file__).resolve().parent.parent / "site" / "mapa.json"
ALTO = 560
TOL = 0.9          # tolerancia de simplificación, en unidades del dibujo
AREA_MIN = 3.0     # islas más chicas que esto no se dibujan
LAT0 = math.radians(-38)
LON_MIN, LON_MAX, LAT_MIN, LAT_MAX = -74.0, -53.0, -55.3, -21.5

def visible(anillo):
    lon = sum(p[0] for p in anillo) / len(anillo); lat = sum(p[1] for p in anillo) / len(anillo)
    return LON_MIN <= lon <= LON_MAX and LAT_MIN <= lat <= LAT_MAX

esc = ALTO / (LAT_MAX - LAT_MIN)
def proy(p):
    return ((p[0] - LON_MIN) * math.cos(LAT0) * esc, (LAT_MAX - p[1]) * esc)

def dp(pts, tol):
    """Douglas-Peucker iterativo."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True
    pila = [(0, len(pts) - 1)]
    while pila:
        a, b = pila.pop()
        (x1, y1), (x2, y2) = pts[a], pts[b]
        dx, dy = x2 - x1, y2 - y1
        n = math.hypot(dx, dy) or 1e-12
        dmax, imax = 0.0, None
        for i in range(a + 1, b):
            d = abs(dy * (pts[i][0] - x1) - dx * (pts[i][1] - y1)) / n if n > 1e-9 else math.hypot(pts[i][0] - x1, pts[i][1] - y1)
            if d > dmax:
                dmax, imax = d, i
        if imax is not None and dmax > tol:
            keep[imax] = True
            pila += [(a, imax), (imax, b)]
    return [p for p, k in zip(pts, keep) if k]

def area(pts):
    return abs(sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts)))) / 2

geo = json.loads(ORIGEN.read_text(encoding="utf-8"))
provincias, ancho = [], 0
for f in geo["features"]:
    g = f["geometry"]
    polis = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    trazos, cx, cy, amax = [], 0, 0, 0
    for poli in polis:
        ext = poli[0]
        if not visible(ext):
            continue
        pts = [proy(p) for p in ext]
        a = area(pts)
        if a < AREA_MIN and f["properties"]["id"] != "02":
            continue
        # el anillo es cerrado: se parte en dos mitades para simplificar sin perder el cierre
        m = len(pts) // 2
        s = dp(pts[:m + 1], TOL)[:-1] + dp(pts[m:], TOL)[:-1]
        if len(s) < 3:
            continue
        trazos.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in s) + "Z")
        ancho = max(ancho, max(x for x, _ in s))
        if a > amax:
            amax, cx, cy = a, sum(x for x, _ in s) / len(s), sum(y for _, y in s) / len(s)
    provincias.append({"id": int(f["properties"]["id"]), "n": f["properties"]["nombre"], "d": "".join(trazos),
                       "c": [round(cx, 1), round(cy, 1)]})
provincias.sort(key=lambda p: p["id"])
salida = {"fuente": "API Georef (datos.gob.ar) con geometrías del Instituto Geográfico Nacional",
          "w": math.ceil(ancho) + 2, "h": ALTO, "provincias": provincias}
DESTINO.write_text(json.dumps(salida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(len(provincias), "jurisdicciones ·", DESTINO.stat().st_size, "bytes · ancho", salida["w"])
