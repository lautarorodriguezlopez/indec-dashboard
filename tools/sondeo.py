"""Sondeo temporal 3 (solo lectura, suave con el servidor de Hacienda)."""
import io, json, zipfile, urllib.request, time, sys
import duckdb
UA = {"User-Agent": "indec-dashboard/1.0 (+https://github.com/lautarorodriguezlopez/indec-dashboard)"}
out = {}
T0 = time.time()
def get(url, t=300):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=t).read()
def intento(nombre, f):
    try: out[nombre] = f()
    except Exception as e: out[nombre] = "ERROR " + repr(e)[:300]
    print("%6.0fs %s" % (time.time() - T0, nombre), file=sys.stderr, flush=True)
    open("s.json", "w").write(json.dumps(out, ensure_ascii=False))
open("geo.json", "wb").write(get("https://apis.datos.gob.ar/georef/api/v2.0/provincias.geojson"))
base = "https://dgsiaf-repo.mecon.gob.ar/repository/pa/datasets/%d/%s-%d.zip"
def cargar(anio, cual):
    time.sleep(40)
    b = get(base % (anio, cual, anio))
    z = zipfile.ZipFile(io.BytesIO(b)); n = z.namelist()[0]; z.extract(n, "/tmp/pa")
    return "/tmp/pa/" + n
con = duckdb.connect()
def q(sql): return [list(r) for r in con.execute(sql).fetchall()]
num = lambda c: f"sum(cast(replace({c}, ',', '.') as double))"
def pa(anio):
    f = cargar(anio, "credito-mensual")
    con.execute(f"create or replace table c as select * from read_csv('{f}', header=true, all_varchar=true)")
    r = {"filas": q("select count(*) from c")[0][0], "act": q("select distinct ultima_actualizacion_fecha from c limit 3")}
    r["mes"] = q(f"select impacto_presupuestario_mes, {num('credito_presupuestado')}, {num('credito_vigente')}, {num('credito_comprometido')}, {num('credito_devengado')}, {num('credito_pagado')} from c group by 1 order by cast(impacto_presupuestario_mes as int)")
    r["caracter"] = q(f"select sector_desc, subsector_desc, caracter_desc, {num('credito_devengado')} from c group by 1,2,3 order by 4 desc")
    r["finfun"] = q(f"select finalidad_id, finalidad_desc, funcion_id, funcion_desc, {num('credito_vigente')}, {num('credito_devengado')} from c group by 1,2,3,4 order by 6 desc")
    r["ubic"] = q(f"select ubicacion_geografica_id, ubicacion_geografica_desc, {num('credito_vigente')}, {num('credito_devengado')} from c group by 1,2 order by 4 desc")
    r["juris"] = q(f"select jurisdiccion_id, jurisdiccion_desc, {num('credito_vigente')}, {num('credito_devengado')} from c group by 1,2 order by 4 desc")
    r["inciso"] = q(f"select inciso_id, inciso_desc, {num('credito_devengado')} from c group by 1,2 order by 3 desc")
    r["econ"] = q(f"select substr(clasificador_economico_8_digitos_id,1,2), min(clasificador_economico_8_digitos_desc), {num('credito_devengado')} from c group by 1 order by 3 desc")
    r["prog_top"] = q(f"select jurisdiccion_desc, programa_desc, {num('credito_devengado')} from c group by 1,2 order by 3 desc limit 25")
    r["grupos"] = q("select count(*) from (select 1 from c group by impacto_presupuestario_mes, finalidad_id, funcion_id, ubicacion_geografica_id, jurisdiccion_id, inciso_id)")[0][0]
    r["grupos2"] = q("select count(*) from (select 1 from c group by impacto_presupuestario_mes, finalidad_id, funcion_id, ubicacion_geografica_id, jurisdiccion_id, inciso_id, caracter_id, substr(clasificador_economico_8_digitos_id,1,2))")[0][0]
    return r
def rec(anio):
    f = cargar(anio, "recursos-mensual")
    con.execute(f"create or replace table r as select * from read_csv('{f}', header=true, all_varchar=true)")
    cols = [c[0] for c in con.execute("describe r").fetchall()]
    r = {"cols": cols, "filas": q("select count(*) from r")[0][0], "ej": q("select * from r limit 2")}
    val = [c for c in cols if c.startswith("recurso_")]
    r["val"] = val
    sel = ", ".join(num(c) for c in val)
    r["mes"] = q(f"select impacto_presupuestario_mes, {sel} from r group by 1 order by cast(impacto_presupuestario_mes as int)")
    for dim in ("tipo_desc", "clase_desc", "concepto_desc", "caracter_desc", "sector_desc", "subsector_desc", "fuente_financiamiento_desc"):
        if dim in cols: r[dim] = q(f"select {dim}, {sel} from r group by 1 order by 2 desc limit 30")
    return r
intento("pa_2026", lambda: pa(2026))
intento("rec_2026", lambda: rec(2026))
def anual():
    f = cargar(2026, "credito-anual")
    return q(f"select {num('credito_presupuestado')}, {num('credito_vigente')}, {num('credito_devengado')}, {num('credito_pagado')} from read_csv('{f}', header=true, all_varchar=true)")
intento("pa_anual_tot", anual)
intento("pa_2025", lambda: pa(2025))
intento("rec_2025", lambda: rec(2025))
