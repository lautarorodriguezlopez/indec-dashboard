import json, re, sys, time, urllib.request
H = {"User-Agent": "indec-dashboard/1.0 (+https://github.com/lautarorodriguezlopez/indec-dashboard)"}
BASE = "https://www.indec.gob.ar"
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except Exception as e:
        return ""
out = {"n4": {}, "xls": {}}
n4 = set()
for u in ["/Nivel2/Tema/3", "/Nivel3/Tema/3/1", "/Nivel3/Tema/3/6", "/Nivel3/Tema/3/35", "/Nivel3/Tema/3/13", "/Nivel3/Tema/4/31"] + [f"/Nivel3/Tema/3/{i}" for i in range(2, 46) if i not in (1, 6, 35, 13)]:
    h = get(BASE + u); time.sleep(0.3)
    for m in re.finditer(r'''(?i)["'](/?Nivel4/Tema/3/\d+/\d+)["'][^>]*>(.{0,90}?)<''', h, re.S):
        p = "/" + m.group(1).lstrip("/"); n4.add(p); out["n4"].setdefault(p, re.sub(r"\s+", " ", m.group(2)).strip())
quiero = re.compile(r"(?i)mayorist|centros de compra|shopping|servicios p|sint.tico de servicios|autoservicio")
for p, t in list(out["n4"].items()):
    if quiero.search(t):
        h = get(BASE + p); time.sleep(0.3)
        out["xls"][p] = sorted(set(x.split("/")[-1] for x in re.findall(r'''["'(]([^"'()\s]*?\.xlsx?)["')]''', h, re.I)))[:40]
print(json.dumps(out, ensure_ascii=False))
