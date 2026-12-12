"""Temporary probe: what kolkostruva.bg serves to GitHub Actions. Removed before merge."""
import collections, csv, io, re, statistics, sys, urllib.request, zipfile
sys.path.insert(0, "scripts")
import kzp
UA = {"User-Agent": "bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
def get(u, t=180):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t) as r:
        return r.status, dict(r.headers), r.read()
for u in ["https://kolkostruva.bg/robots.txt", "https://kolkostruva.bg/"]:
    try:
        s, h, b = get(u); t = b.decode("utf-8", "replace"); print("==", u, s, len(b))
        if "robots" in u: print(t[:1000])
        else:
            print("LINKS:", sorted(set(re.findall(r'href="([^"#]+)"', t)))[:80])
    except Exception as e: print("ERR", u, e)
s, h, b = get("https://kolkostruva.bg/opendata"); t = b.decode("utf-8", "replace")
txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)); print("== opendata", s, len(b)); print("TEXT:", txt[:2500])
zips = sorted(set(re.findall(r'href="([^"]*opendata_files/[^"]+\.zip)"', t))); print("ZIPS:", zips)
z = zips[-1]; z = z if z.startswith("http") else "https://kolkostruva.bg" + ("" if z.startswith("/") else "/") + z
s, h, b = get(z, 300); print("== zip", z, s, len(b), h.get("Last-Modified"))
zf = zipfile.ZipFile(io.BytesIO(b)); names = zf.namelist(); print("MEMBERS", len(names), names[:70])
for n in names[:4]:
    print("HEAD", n, repr(zf.read(n)[:400].decode("utf-8-sig", "replace")))
res = kzp.parse_archive(b)
print("PARSED files", res["files"], "rows", res["rows"], "stores", res["stores"])
for k, v in res["items"].items(): print("ITEM", k, v)
print("TOTAL", kzp.basket_total(res["items"]))
# raw names and kept/dropped per basket group
grp = collections.defaultdict(list)
for n in names:
    for ek, st, nm, code, g, reg, pr in kzp.read_rows(zf.read(n)):
        if g.isdigit() and int(g) in kzp.GROUPS: grp[int(g)].append((nm, reg))
for g, rows in sorted(grp.items()):
    item = kzp.GROUPS[g]; c = collections.Counter(); dropped = collections.Counter()
    for nm, reg in rows:
        p = kzp.to_float(reg)
        if p is None: continue
        (c if kzp.unit_price(item, nm, p) is not None else dropped)[nm] += 1
    print(f"GROUP {g} {item['id']} kept={sum(c.values())} dropped={sum(dropped.values())}")
    print("  KEPT:", " | ".join(f"{a} ({k})" for a, k in c.most_common(15)))
    print("  DROPPED:", " | ".join(f"{a} ({k})" for a, k in dropped.most_common(15)))
