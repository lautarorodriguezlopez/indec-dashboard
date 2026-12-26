"""Lista las planillas (xls/xlsx) enlazadas en las páginas de tema del INDEC. Solo lectura; para planificar."""
import json, re, sys, time, urllib.request
from html import unescape
H = {"User-Agent": "indec-dashboard/1.0 (+https://github.com/lautarorodriguezlopez/indec-dashboard)"}
BASE = "https://www.indec.gob.ar"
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except Exception as e:
        print("ERR", u, e, file=sys.stderr); return ""
cola = [f"{BASE}/Nivel3/Tema/3/{i}" for i in (1, 2, 3, 6, 9, 13, 35, 42)] + [f"{BASE}/Nivel4/Tema/3/6/15", f"{BASE}/Nivel4/Tema/3/13/55", f"{BASE}/Nivel4/Tema/3/1/34", f"{BASE}/Nivel4/Tema/4/31/61", f"{BASE}/indec/web/Calendario-Fecha-0"]
vistas, links, cal = set(), {}, ""
while cola and len(vistas) < 90:
    u = cola.pop(0)
    if u in vistas: continue
    vistas.add(u); h = get(u); time.sleep(0.4)
    if "Calendario" in u:
        cal = re.sub(r"\s+", " ", re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S))[:200]
        links["__cal_len"] = len(h); links["__cal_urls"] = sorted(set(re.findall(r'''["']([^"']*(?:alendario|\.json|\.ics|api)[^"']*)["']''', h)))[:60]
        continue
    for m in re.finditer(r'''["'(]([^"'()\s]*?\.xlsx?)["')]''', h, re.I):
        href = m.group(1); ctx = re.sub(r"<[^>]+>", " ", h[max(0, m.start()-260):m.start()])
        links.setdefault(href.split("/")[-1], [u.replace(BASE, ""), " ".join(unescape(ctx).split())[-150:]])
    for m in re.finditer(r'''href=["'](/Nivel4/Tema/3/\d+/\d+)["']''', h):
        cola.append(BASE + m.group(1))
print(json.dumps({"paginas": len(vistas), "links": links}, ensure_ascii=False))
