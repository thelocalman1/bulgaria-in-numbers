import io, zipfile, urllib.request, re, json
UA = {"User-Agent": "bulgaria-in-numbers/1.0"}
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120) as r:
        print("==", u, r.status, r.headers.get("Last-Modified"))
        return r.read()
z = zipfile.ZipFile(io.BytesIO(get("https://ec.europa.eu/economy_finance/db_indicators/ameco/documents/ameco0.zip")))
for i in z.infolist(): print("  ", i.filename, i.file_size, i.date_time)
codes = ("OVGD", "ZCPIH", "ZUTN", "UDGG", "UBLGE", "PCPH", "UBCA", "HWCDW", "OIGT", "OPVGD")
for name in z.namelist():
    txt = z.read(name).decode("utf-8", errors="replace")
    lines = txt.splitlines()
    if name == z.namelist()[0]: print("HEADER", lines[0][:300], "...", lines[0][-120:])
    for l in lines:
        c = l.split(";")[0]
        if (c.startswith("BGR.") or c.startswith("EU27.")) and c.split(".")[-1] in codes:
            p = l.split(";")
            print(name, "|", ";".join(p[:5])[:200], "|", ";".join(p[-8:]))
b = get("https://api.worldbank.org/v2/sources/27/indicators?format=json&per_page=100")
for x in json.loads(b)[1]: print("  WB", x["id"], x["name"])
# run Sun Dec 20 17:51:03 UTC 2026
# r2
