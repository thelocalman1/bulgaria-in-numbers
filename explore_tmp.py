import urllib.request, ssl, re, json
UA = {"User-Agent": "BulgariaInNumbersBot/1.0 (+https://bulgariainnumbers.eu)", "Accept": "*/*"}
ctx = ssl.create_default_context(); ctx.set_ciphers("DEFAULT:@SECLEVEL=1")
out = open("tmpx/report.txt", "w")
def get(url, data=None, hdr=None):
    h = dict(UA); h.update(hdr or {})
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=40, context=ctx)
        return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except Exception as e:
        return None, {}, repr(e).encode()
def rep(tag, u, s, h, b, links=None):
    out.write(f"\n=== {tag} {u} -> {s} {h.get('Content-Type')} len={len(b)}\n" + b[:400].decode("utf-8","replace").replace("\n"," ") + "\n")
    if links:
        for l in sorted(set(re.findall(r'href="([^"#]+)"', b.decode("utf-8","replace")))):
            if re.search(links, l, re.I): out.write("  L " + l + "\n")
for u in ["https://www.nssi.bg/publikacii/statistika/", "https://www.nssi.bg/en/statistics/"]:
    s,h,b = get(u); rep("noi", u, s, h, b, r"xls|pdf|statist|uploads/|pension")
for u in ["https://api.imf.org/external/sdmx/2.1/dataflow"]:
    s,h,b = get(u); rep("imf", u, s, h, b)
s,h,b = get("https://api.imf.org/external/sdmx/2.1/data/IMF.RES,WEO/BGR.NGDP_RPCH.A", hdr={"Accept":"application/vnd.sdmx.data+csv"}); rep("imf-data", "WEO BGR", s, h, b)
s,h,b = get("https://data.egov.bg/api/searchDataset", data=json.dumps({"criteria":{"keywords":"бюджет"},"records_per_page":50}).encode(), hdr={"Content-Type":"application/json"}); rep("egov", "searchDataset", s, h, b[:3000])
open("tmpx/egov.json","wb").write(b[:2_000_000])
s,h,b = get("https://data.egov.bg/api/listOrganisations", data=json.dumps({"criteria":{"keywords":"финансите"}}).encode(), hdr={"Content-Type":"application/json"}); rep("egov", "listOrganisations", s, h, b[:3000])
out.close()
