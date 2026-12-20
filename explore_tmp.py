import urllib.request, ssl, re, os, json, subprocess, hashlib
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "en,bg;q=0.8"}
ctx = ssl.create_default_context()
ctx.set_ciphers("DEFAULT:@SECLEVEL=1")
out = open("tmpx/report.txt", "w")
def get(url, n=0):
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40, context=ctx)
        b = r.read()
        return r.status, dict(r.headers), b
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except Exception as e:
        return None, {}, repr(e).encode()
def save(url, b):
    name = hashlib.md5(url.encode()).hexdigest()[:10]
    open(f"tmpx/{name}.bin", "wb").write(b[:3_000_000])
    return name
seeds = {
 "minfin": ["https://www.minfin.bg/en/", "https://www.minfin.bg/bg/", "https://minfin.bg/en/news/12740",
            "https://minfin.bg/upload/60954/BULETIN_February_2025.pdf", "https://www.minfin.bg/en/statistics", "https://www.minfin.bg/bg/statistics"],
 "ibex": ["https://ibex.bg/", "https://ibex.bg/en/"],
 "noi": ["https://www.nssi.bg/", "https://www.nssi.bg/en/"],
 "imf": ["https://www.imf.org/external/datamapper/api/v1/NGDP_RPCH/BGR", "https://www.imf.org/external/datamapper/api/v1/indicators"],
 "wb": ["https://api.worldbank.org/v2/country/BGR/indicator/NY.GDP.PCAP.CD?format=json&per_page=5"],
}
kw = re.compile(r"statist|upload|bulletin|buletin|fiscal|budget|kfp|cfp|debt|dam|market|data|pension|пенси|xls|pdf|csv", re.I)
for host, urls in seeds.items():
    for u in urls:
        s, h, b = get(u)
        name = save(u, b)
        out.write(f"\n=== {host} {u} -> {s} {h.get('Content-Type')} len={len(b)} server={h.get('Server')} file={name}\n")
        out.write(b[:300].decode("utf-8", "replace").replace("\n", " ") + "\n")
        if s == 200 and b"<html" in b[:5000].lower():
            links = sorted(set(re.findall(r'href="([^"#]+)"', b.decode("utf-8", "replace"))))
            for l in links:
                if kw.search(l): out.write("  L " + l + "\n")
# headless chrome on minfin
for u in ["https://www.minfin.bg/en/", "https://minfin.bg/en/news/12740"]:
    try:
        r = subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=15000", "--dump-dom", u], capture_output=True, timeout=90)
        d = r.stdout
        name = save("chrome:" + u, d)
        out.write(f"\n=== CHROME {u} len={len(d)} file={name}\n{d[:300]!r}\n")
        for l in sorted(set(re.findall(r'href="([^"#]+)"', d.decode('utf-8','replace')))):
            if kw.search(l): out.write("  L " + l + "\n")
    except Exception as e:
        out.write(f"CHROME fail {e}\n")
out.close()
