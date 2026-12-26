"""Sondeo temporal de fuentes nuevas (solo lectura). Imprime un resumen JSON."""
import io, json, re, sys, zipfile, csv, urllib.request, urllib.parse
UA = {"User-Agent": "indec-dashboard/1.0 (+https://github.com/lautarorodriguezlopez/indec-dashboard)"}
out = {}
def get(url, n=None, t=90):
    r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=t)
    return r.read() if n is None else r.read(n)
def intento(nombre, f):
    try: out[nombre] = f()
    except Exception as e: out[nombre] = "ERROR " + repr(e)[:300]

# A. Presupuesto Abierto
def pa_pagina():
    h = get("https://www.presupuestoabierto.gob.ar/sici/datos-abiertos").decode("utf-8", "replace")
    links = sorted(set(re.findall(r'https?://[^"\'\s<>]+\.zip', h)))
    return {"largo": len(h), "zips": links[:80], "otros": sorted(set(re.findall(r'href="([^"]*(?:datasets|repository|api)[^"]*)"', h)))[:40]}
intento("pa_pagina", pa_pagina)
def zipinfo(url):
    b = get(url, t=180)
    z = zipfile.ZipFile(io.BytesIO(b))
    res = {"bytes": len(b), "archivos": []}
    for n in z.namelist():
        raw = z.read(n)
        txt = raw[:200000].decode("utf-8-sig", "replace")
        lineas = txt.splitlines()
        res["archivos"].append({"n": n, "bytes": len(raw), "filas_aprox": raw.count(b"\n"), "cab": lineas[0][:1500], "fila1": lineas[1][:1500] if len(lineas) > 1 else "", "fila2": lineas[2][:1500] if len(lineas) > 2 else ""})
    return res
base = "https://dgsiaf-repo.mecon.gob.ar/repository/pa/datasets/2026/"
for n in ["credito-diario-2026.zip", "credito-mensual-2026.zip", "credito-anual-2026.zip", "recurso-diario-2026.zip", "recurso-mensual-2026.zip", "recurso-anual-2026.zip", "d-ubicacion-geografica-2026.zip", "d-finalidad-funcion-2026.zip"]:
    intento("pa_" + n, lambda n=n: zipinfo(base + n))
intento("pa_2025_anual", lambda: {k: v for k, v in zipinfo(base.replace("2026", "2025") + "credito-anual-2025.zip").items() if k == "bytes"})

# B. datos.gob.ar renovado
def series_ult(ids):
    r = {}
    for i in ids:
        try:
            j = json.loads(get("https://apis.datos.gob.ar/series/api/series/?ids=%s&last=1&metadata=full" % i))
            m = j["meta"][1]
            r[i] = {"ult": j["data"][-1], "fin": m.get("field", {}).get("time_index_end"), "titulo": m.get("field", {}).get("description", "")[:80], "ds_mod": m.get("dataset", {}).get("modified") or m.get("distribution", {}).get("modified")}
        except Exception as e: r[i] = "ERROR " + repr(e)[:160]
    return r
resp = [s for s in json.load(open("ingesta/series.json")) if isinstance(s, dict)] if isinstance(json.load(open("ingesta/series.json")), list) else json.load(open("ingesta/series.json"))
def ids_series():
    j = json.load(open("ingesta/series.json"))
    L = j if isinstance(j, list) else j.get("series", [])
    return [(s.get("clave"), s.get("id"), s.get("respaldo", False)) for s in L]
intento("series_json_forma", lambda: ids_series()[:80])
intento("series_estado", lambda: series_ult([i for _, i, _ in ids_series() if i]))
def buscar(q, extra=""):
    j = json.loads(get("https://apis.datos.gob.ar/series/api/search/?q=%s&limit=25&sort_by=hits_90_days%s" % (urllib.parse.quote(q), extra)))
    return {"n": j.get("count"), "res": [{"id": d["field"]["id"], "t": d["field"].get("description", "")[:90], "fin": d["field"].get("time_index_end"), "frec": d["field"].get("frequency"), "u": d["field"].get("units"), "ds": d["dataset"].get("title", "")[:50], "org": d["dataset"].get("source", "")[:40]} for d in j.get("data", [])]}
for q in ["canasta basica total", "pobreza", "patentamientos", "energia electrica demanda", "exportaciones provincia", "recaudacion", "empleo registrado provincia", "combustibles ventas", "petroleo produccion", "gas produccion", "riesgo pais", "credito hipotecario", "jubilacion minima", "salario minimo", "transferencias provincias coparticipacion", "tipo de cambio real multilateral", "cosecha soja", "faena", "cemento despachos", "automotores produccion"]:
    intento("buscar_" + q, lambda q=q: buscar(q))
def portal():
    h = get("https://datos.gob.ar/", n=400000).decode("utf-8", "replace")
    return {"largo": len(h), "title": re.findall(r"<title>(.*?)</title>", h, re.S)[:1], "gen": re.findall(r'<meta name="generator" content="([^"]+)"', h), "ckan": re.findall(r"Versi[oó]n:?\s*([\d.]+)", h)[:2], "apis": sorted(set(re.findall(r'href="([^"]*api[^"]*)"', h)))[:30]}
intento("portal", portal)
intento("portal_ckan", lambda: json.loads(get("https://datos.gob.ar/api/3/action/status_show")))
intento("portal_recientes", lambda: [(p["title"][:70], p.get("metadata_modified", "")[:10], (p.get("organization") or {}).get("title", "")[:40]) for p in json.loads(get("https://datos.gob.ar/api/3/action/package_search?rows=40&sort=metadata_modified%20desc"))["result"]["results"]])

# C. BA Data
intento("ba_status", lambda: json.loads(get("https://data.buenosaires.gob.ar/api/3/action/status_show")))
def ba_buscar(q):
    j = json.loads(get("https://data.buenosaires.gob.ar/api/3/action/package_search?rows=12&q=" + urllib.parse.quote(q)))["result"]
    return {"n": j["count"], "res": [{"name": p["name"], "t": p["title"][:70], "mod": p.get("metadata_modified", "")[:10], "rec": [(r.get("name", "")[:50], r.get("format"), r.get("url", "")[:160], r.get("datastore_active"), r.get("id")) for r in p.get("resources", [])[:6]]} for p in j["results"]]}
for q in ["ipcba", "indice de precios", "inflacion", "salarios", "empleo", "canasta", "actividad economica", "pobreza", "alquileres", "turismo"]:
    intento("ba_" + q, lambda q=q: ba_buscar(q))

# D. Georef y mapas
def georef():
    j = json.loads(get("https://apis.datos.gob.ar/georef/api/v2.0/provincias?campos=completo&max=30"))
    return {"n": j.get("total"), "ej": j["provincias"][:2], "nombres": [(p["id"], p["nombre"], p.get("iso_id"), round(p["centroide"]["lat"], 2), round(p["centroide"]["lon"], 2)) for p in j["provincias"]]}
intento("georef", georef)
for u in ["https://apis.datos.gob.ar/georef/api/v2.0/provincias.geojson", "https://infra.datos.gob.ar/georef/provincias.geojson", "https://apis.datos.gob.ar/georef/api/v2.0/provincias?formato=geojson&max=30", "https://apis.datos.gob.ar/georef/api/v2.0/provincias?formato=shp&max=30",
          "https://wms.ign.gob.ar/geoserver/ows?service=WFS&version=1.1.0&request=GetFeature&typeName=ign:provincia&outputFormat=application/json&srsName=EPSG:4326"]:
    def g(u=u):
        b = get(u, t=180)
        d = {"bytes": len(b), "ini": b[:300].decode("utf-8", "replace")}
        try:
            j = json.loads(b); f = j["features"]
            d.update({"feats": len(f), "geom": sorted(set(x["geometry"]["type"] for x in f)), "props": f[0]["properties"]})
        except Exception as e: d["json"] = repr(e)[:100]
        return d
    intento("geo_" + u[:70], g)
print(json.dumps(out, ensure_ascii=False))
