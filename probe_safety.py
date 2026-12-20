import re, urllib.request, urllib.parse, html, pathlib
UA={"User-Agent":"bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
out=pathlib.Path("probe"); out.mkdir(exist_ok=True)
def get(u):
    q=urllib.parse.quote(u,safe=":/%?=&")
    try:
        r=urllib.request.urlopen(urllib.request.Request(q,headers=UA),timeout=60); return r.status,r.read()
    except Exception as e: return getattr(e,"code",str(e)),b""
log=[]
for name,u in [("gdnp.html","https://www.mvr.bg/gdnp"),("opp.html","https://www.mvr.bg/opp"),
    ("abp.html","https://www.abp.bg/"),("abp_stat.html","https://www.abp.bg/statistika"),
    ("roadsafety.html","https://roadsafety.bg/"),
    ("gdnp_stat.html","https://www.mvr.bg/gdnp/статистика"),
    ("press_ptp.html","https://www.mvr.bg/press/актуална-информация/актуална-информация/пътна-безопасност"),
    ("egov.html","https://data.egov.bg/data/search?q=%D0%BF%D1%8A%D1%82%D0%BD%D0%BE%D1%82%D1%80%D0%B0%D0%BD%D1%81%D0%BF%D0%BE%D1%80%D1%82%D0%BD%D0%B8")]:
    s,b=get(u); log.append(f"{name} {u} {s} {len(b)}")
    if b: (out/name).write_bytes(b)
(out/"log.txt").write_text("\n".join(log))
