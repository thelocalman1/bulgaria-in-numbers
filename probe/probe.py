import json, sys, urllib.request, urllib.parse, csv, io
sys.path.insert(0, "scripts")
import eurostat as es
UA = {"User-Agent": "bulgaria-in-numbers/1.0"}
def get(u, accept=None, n=400):
    h = dict(UA)
    if accept: h["Accept"] = accept
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=90) as r:
            b = r.read()
            print(f"== {u}\n   {r.status} {len(b)} bytes {r.headers.get('Content-Type')}")
            return b
    except Exception as e:
        print(f"== {u}\n   FAIL {e}")
        return b""
def es_probe(ds, params):
    u = es.url(ds, params + [("lang", "EN")])
    b = get(u)
    if not b: return
    d = json.loads(b)
    print("   label:", d.get("label"), "| updated:", d.get("updated"))
    for k in d["id"]:
        lab = d["dimension"][k]["category"]["label"]
        items = list(lab.items())
        print(f"   {k} ({len(items)}):", items[:12] if k != "time" else (items[0][0], items[-1][0]))
    rows = es.rows(d)
    bg = [r for r in rows if r.get("geo") == "BG"]
    for r in bg[-8:]: print("   ", r)
    print("   statuses:", sorted({r["status"] for r in rows}))
es_probe("prc_hpi_q", [("geo","BG"),("sinceTimePeriod","2024-Q1")])
es_probe("prc_hpi_a", [("geo","BG"),("sinceTimePeriod","2022")])
es_probe("ilc_li02", [("geo","BG"),("sinceTimePeriod","2022")])
es_probe("ilc_peps01n", [("geo","BG"),("sinceTimePeriod","2023"),("sex","T")])
es_probe("ilc_di12", [("geo","BG"),("sinceTimePeriod","2022")])
es_probe("ilc_di11", [("geo","BG"),("sinceTimePeriod","2022")])
es_probe("ilc_mdsd11", [("geo","BG"),("sinceTimePeriod","2023"),("sex","T")])
es_probe("ilc_li01", [("geo","BG"),("sinceTimePeriod","2023")])
es_probe("ilc_mdes01", [("geo","BG"),("sinceTimePeriod","2023")])
es_probe("ilc_lvho07a", [("geo","BG"),("sinceTimePeriod","2023")])
es_probe("ilc_di03", [("geo","BG"),("sinceTimePeriod","2023")])
# ECB mirror of AMECO
for key in ["A.BGR.1.0.0.0.OVGD", "A.BGR.*.*.*.*.OVGD", "A.BGR.*.*.*.*.ZCPIH", "A.BGR.*.*.*.*.ZUTN", "A.BGR.*.*.*.*.UDGG", "A.BGR.*.*.*.*.UBLGE"]:
    b = get(f"https://data-api.ecb.europa.eu/service/data/AME/{key}?format=csvdata&startPeriod=2022")
    for line in b.decode(errors="replace").splitlines()[:14]: print("   ", line[:300])
# AMECO bulk
for u in ["https://ec.europa.eu/economy_finance/db_indicators/ameco/documents/ameco0.zip",
          "https://ec.europa.eu/economy_finance/db_indicators/ameco/documents/ameco1.zip",
          "https://economy-finance.ec.europa.eu/economic-research-and-databases/economic-databases/ameco-database_en"]:
    b = get(u)
    if u.endswith("_en"):
        import re
        print("   ", re.findall(r"Last [Uu]pdate[^<]{0,120}", b.decode(errors="replace"))[:3])
        print("   ", sorted(set(re.findall(r'href="([^"]*ameco[^"]*\.(?:zip|xlsx|csv)[^"]*)"', b.decode(errors="replace"))))[:20])
# World Bank GEP
for ind in ["NYGDPMKTPKDZ", "FPCPITOTLZG"]:
    b = get(f"https://api.worldbank.org/v2/country/BGR/indicator/{ind}?source=27&format=json&per_page=50")
    print("   ", b[:800])
b = get("https://api.worldbank.org/v2/sources/27?format=json"); print("   ", b[:500])
b = get("https://api.worldbank.org/v2/country/BGR?format=json"); print("   ", b[:600])
# IMF WEO macro
b = get("https://api.imf.org/external/sdmx/2.1/data/IMF.RES,WEO/BGR.NGDP_RPCH+PCPIPCH+LUR+BCA_NGDPD.A", "application/vnd.sdmx.data+csv")
rows = list(csv.DictReader(io.StringIO(b.decode(errors="replace"))))
print("   cols:", list(rows[0].keys()) if rows else None)
for r in rows[-12:]: print("   ", {k: r.get(k) for k in ("INDICATOR","TIME_PERIOD","OBS_VALUE","LATEST_ACTUAL_ANNUAL_DATA","PUBLICATION_DATE")})
