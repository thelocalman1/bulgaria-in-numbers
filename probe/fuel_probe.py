import re, sys, urllib.request
sys.path.insert(0, "scripts")
from xlsx_read import read_workbook
PAGE = "https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en"
def get(u):
    req = urllib.request.Request(u, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        print("GOT", r.status, r.geturl(), r.headers.get("Content-Type"), r.headers.get("Last-Modified"))
        return r.read()
html = get(PAGE).decode("utf-8", "replace")
links = sorted(set(re.findall(r'href="([^"]*document/download[^"]*)"', html)))
for l in links:
    if "xlsx" in l.lower(): print("LINK", l)
for m in re.finditer(r'(?i)(last update|updated|published)[^<]{0,80}', html):
    print("DATE?", m.group(0))
for l in links:
    if "xlsx" not in l.lower() or "Duties" in l: continue
    u = l if l.startswith("http") else "https://energy.ec.europa.eu" + l
    u = u.replace("&amp;", "&")
    data = get(u)
    wb = read_workbook(data)
    print("=== FILE", u, len(data))
    for name, rows in wb.items():
        print("--- SHEET", repr(name), "rows", len(rows), "maxcols", max((len(r) for r in rows), default=0))
        for i, r in enumerate(rows[:12]):
            print(i, r[:14])
        for i, r in enumerate(rows[-4:]):
            print("tail", r[:14])
        # find BG row
        for i, r in enumerate(rows[:400]):
            if r and any(isinstance(c, str) and c.strip() in ("BG", "Bulgaria", "Bulgarie") for c in r[:3]):
                print("BGROW", i, r[:14]); break
