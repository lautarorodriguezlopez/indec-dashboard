"""Sondeo temporal 2 (solo lectura)."""
import io, json, re, zipfile, urllib.request, urllib.parse, base64, gzip, os
import duckdb
UA = {"User-Agent": "indec-dashboard/1.0 (+https://github.com/lautarorodriguezlopez/indec-dashboard)"}
out = {}
def get(url, n=None, t=180):
    r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=t)
    return r.read() if n is None else r.read(n)
import time, sys
T0 = time.time()
def intento(nombre, f):
    try: out[nombre] = f()
    except Exception as e: out[nombre] = "ERROR " + repr(e)[:300]
    print("%6.0fs %s" % (time.time() - T0, nombre), file=sys.stderr, flush=True)
    open("s.json", "w").write(json.dumps(out, ensure_ascii=False))

open("geo.json", "wb").write(get("https://apis.datos.gob.ar/georef/api/v2.0/provincias.geojson"))
base = "https://dgsiaf-repo.mecon.gob.ar/repository/pa/datasets/%d/%s-%d.zip"
def existe(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA, method="HEAD"), timeout=20)
        return [r.status, r.headers.get("Content-Length"), r.headers.get("Last-Modified")]
    except Exception as e: return repr(e)[:80]
intento("pa_nombres", lambda: {n: existe(base % (2026, n, 2026)) for n in ["recursos-diario", "recursos-mensual", "recursos-anual", "recurso-diario", "recursos", "recurso", "credito-diario", "credito-mensual", "credito-anual", "pef", "fisica-trimestral", "metas-fisicas", "transversal-financiero", "d-jurisdiccion", "d-institucion", "d-inciso", "d-objeto-gasto", "d-rubro-recurso"]})
def pa_js():
    h = get("https://www.presupuestoabierto.gob.ar/sici/datos-abiertos").decode("utf-8", "replace")
    srcs = re.findall(r'<script[^>]+src="([^"]+)"', h)
    res = {"srcs": srcs, "hall": []}
    for s in srcs[:12]:
        u = urllib.parse.urljoin("https://www.presupuestoabierto.gob.ar/sici/datos-abiertos", s)
        try:
            j = get(u, t=30).decode("utf-8", "replace")
            res["hall"] += sorted(set(re.findall(r'[\w\-/.:{}$]*(?:datasets|\.zip|/api/)[\w\-/.:{}$?=&]*', j)))[:60]
        except Exception as e: res["hall"].append(s + " " + repr(e)[:60])
    return res
intento("pa_js", pa_js)

def cargar(anio, cual="credito-mensual"):
    b = get(base % (anio, cual, anio), t=300)
    z = zipfile.ZipFile(io.BytesIO(b)); n = z.namelist()[0]; z.extract(n, "/tmp/pa")
    return "/tmp/pa/" + n
con = duckdb.connect()
def q(sql): return [list(r) for r in con.execute(sql).fetchall()]
def pa(anio):
    f = cargar(anio)
    con.execute(f"create or replace table c as select * from read_csv('{f}', header=true, all_varchar=true)")
    num = lambda c: f"sum(cast(replace({c}, ',', '.') as double))"
    r = {"filas": q("select count(*) from c")[0][0], "act": q("select distinct ultima_actualizacion_fecha from c limit 3")}
    r["mes"] = q(f"select impacto_presupuestario_mes, {num('credito_presupuestado')}, {num('credito_vigente')}, {num('credito_comprometido')}, {num('credito_devengado')}, {num('credito_pagado')} from c group by 1 order by cast(impacto_presupuestario_mes as int)")
    r["caracter"] = q(f"select sector_desc, subsector_desc, caracter_desc, {num('credito_devengado')} from c group by 1,2,3 order by 4 desc")
    r["finfun"] = q(f"select finalidad_id, finalidad_desc, funcion_id, funcion_desc, {num('credito_vigente')}, {num('credito_devengado')} from c group by 1,2,3,4 order by 6 desc")
    r["ubic"] = q(f"select ubicacion_geografica_id, ubicacion_geografica_desc, {num('credito_vigente')}, {num('credito_devengado')} from c group by 1,2 order by 4 desc")
    r["juris"] = q(f"select jurisdiccion_id, jurisdiccion_desc, {num('credito_vigente')}, {num('credito_devengado')} from c group by 1,2 order by 4 desc")
    r["inciso"] = q(f"select inciso_id, inciso_desc, {num('credito_devengado')} from c group by 1,2 order by 3 desc")
    r["econ"] = q(f"select substr(clasificador_economico_8_digitos_id,1,2), min(clasificador_economico_8_digitos_desc), {num('credito_devengado')} from c group by 1 order by 3 desc")
    r["mes_fin"] = q(f"select impacto_presupuestario_mes, finalidad_desc, {num('credito_devengado')} from c group by 1,2 order by 1,2")
    r["prog_top"] = q(f"select jurisdiccion_desc, programa_desc, {num('credito_devengado')} from c group by 1,2 order by 3 desc limit 25")
    return r
for a in (2026, 2025):
    intento("pa_%d" % a, lambda a=a: pa(a))
def pa_anual():
    f = cargar(2026, "credito-anual")
    con.execute(f"create or replace table a as select * from read_csv('{f}', header=true, all_varchar=true)")
    return q("select sum(cast(replace(credito_presupuestado, ',', '.') as double)), sum(cast(replace(credito_vigente, ',', '.') as double)), sum(cast(replace(credito_devengado, ',', '.') as double)), sum(cast(replace(credito_pagado, ',', '.') as double)) from a")
intento("pa_anual_tot", pa_anual)
def pa_diario():
    f = cargar(2026, "credito-diario")
    con.execute(f"create or replace table d as select impacto_presupuestario_fecha f, cast(replace(credito_devengado, ',', '.') as double) dev, cast(replace(credito_pagado, ',', '.') as double) pag from read_csv('{f}', header=true, all_varchar=true)")
    return {"rango": q("select min(f), max(f), count(distinct f) from d"), "ult": q("select f, sum(dev), sum(pag) from d group by 1 order by 1 desc limit 12")}

# BA Data
def ba(pk):
    j = json.loads(get("https://data.buenosaires.gob.ar/api/3/action/package_show?id=" + pk))["result"]
    res = {"mod": j.get("metadata_modified"), "frec": j.get("accrualPeriodicity") or j.get("update_frequency"), "rec": []}
    for r in j["resources"]:
        d = {"n": r.get("name"), "f": r.get("format"), "u": r.get("url"), "ds": r.get("datastore_active"), "id": r.get("id"), "lm": r.get("last_modified")}
        if (r.get("format") or "").upper() == "CSV" and len(res["rec"]) < 14:
            try:
                t = get(r["url"], t=40).decode("utf-8-sig", "replace").splitlines()
                d["filas"] = len(t); d["cab"] = t[0][:300]; d["ini"] = t[1:3]; d["fin"] = t[-3:]
            except Exception as e: d["err"] = repr(e)[:100]
        res["rec"].append(d)
    return res
for pk in ["alquileres", "mercado-inmobiliario", "mercado-laboral", "ingresos", "competitividad-turistica"]:
    intento("ba_" + pk, lambda pk=pk: ba(pk))
intento("ba_grupos", lambda: [(g["name"], g["package_count"]) for g in json.loads(get("https://data.buenosaires.gob.ar/api/3/action/group_list?all_fields=true"))["result"]])
intento("ba_eco", lambda: [(p["name"], p["title"][:60]) for p in json.loads(get("https://data.buenosaires.gob.ar/api/3/action/package_search?rows=80&fq=groups:economia-y-finanzas"))["result"]["results"]])

open("s.json", "w").write(json.dumps(out, ensure_ascii=False))
open("geo.json", "wb").write(get("https://apis.datos.gob.ar/georef/api/v2.0/provincias.geojson"))
