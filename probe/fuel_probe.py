import sys, urllib.request
sys.path.insert(0, "scripts")
from xlsx_read import read_workbook
U = "https://energy.ec.europa.eu/document/download/906e60ca-8b6a-44e7-8589-652854d2fd3f_en?filename=Weekly_Oil_Bulletin_Prices_History_maticni_4web.xlsx"
req = urllib.request.Request(U, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
with urllib.request.urlopen(req, timeout=90) as r:
    print(dict(r.headers))
    wb = read_workbook(r.read())
rows = wb["Prices with taxes"]
for i, h in enumerate(rows[0]):
    print("H", i, repr(h), "|", repr(rows[2][i] if i < len(rows[2]) else None), "|", repr(rows[3][i] if i < len(rows[3]) else None))
dates = [r[0] for r in rows[3:] if r and isinstance(r[0], float)]
print("NDATES", len(dates), dates[:3], dates[-3:])
# BG block rows over time
bgi = [i for i, h in enumerate(rows[0]) if isinstance(h, str) and h.startswith("BG")]
print("BG cols", bgi)
for r in rows[3:12] + rows[50:53] + rows[100:103] + [x for x in rows if x and isinstance(x[0], float)][-3:]:
    print("BG", r[0], [r[i] if i < len(r) else None for i in range(min(bgi)-1, max(bgi)+1)])
for name in ("Prices wo taxes", "Consumption", "VAT"):
    print("==", name, wb[name][0][:20]); print(wb[name][3][:20] if len(wb[name])>3 else "")
