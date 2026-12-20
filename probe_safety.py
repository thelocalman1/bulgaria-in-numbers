import json, re, urllib.request, urllib.parse, sys, html
UA={"User-Agent":"bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
def get(u, n=None):
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60)
        b=r.read(); return r.status, r.headers.get("Content-Type",""), b
    except Exception as e:
        return getattr(e,"code",None), str(e), b""
# 1. Eurostat TOC
s,ct,b=get("https://ec.europa.eu/eurostat/api/dissemination/catalogue/toc/txt?lang=en")
for line in b.decode("utf-8","replace").splitlines():
    if re.search(r'"(crim_|tran_sf_road|sdg_11_40|sdg_16_|ilc_mddw03|hlth_cd_aro|road_)', line.lower()):
        print("TOC", line[:220])
API="https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
for ds,q in [("tran_sf_roadus",[("geo","BG")]),("sdg_11_40",[("geo","BG"),("geo","EU27_2020")]),
             ("crim_off_cat",[("geo","BG")]),("crim_hom_vrel",[("geo","BG")]),("crim_hom_soff",[("geo","BG")]),
             ("crim_pris_cap",[("geo","BG")]),("tran_sf_roadse",[("geo","BG")]),("tran_sf_roadag",[("geo","BG")]),("tran_sf_roadro",[("geo","BG")]),("ilc_mddw03",[("geo","BG")])]:
    s,ct,b=get(API+ds+"?"+urllib.parse.urlencode(q+[("lang","EN")]))
    if s!=200: print("DS",ds,s,ct); continue
    d=json.loads(b); t=list(d["dimension"]["time"]["category"]["index"])
    print("DS",ds,d.get("label"),"updated",d.get("updated"),"time",t[0],"..",t[-1])
    for dim in d["id"]:
        c=d["dimension"][dim]["category"]
        if dim in("time","geo"):continue
        print("   ",dim,{k:c.get("label",{}).get(k) for k in list(c["index"])[:40]})
# 2. MVR
for u in ["https://www.mvr.bg/","https://www.mvr.bg/press/актуална-информация/статистика",
          "https://www.mvr.bg/opp/статистика","https://www.mvr.bg/статистика",
          "https://www.mvr.bg/press/%D0%B0%D0%BA%D1%82%D1%83%D0%B0%D0%BB%D0%BD%D0%B0-%D0%B8%D0%BD%D1%84%D0%BE%D1%80%D0%BC%D0%B0%D1%86%D0%B8%D1%8F/%D1%81%D1%82%D0%B0%D1%82%D0%B8%D1%81%D1%82%D0%B8%D0%BA%D0%B0"]:
    uu=urllib.parse.quote(u,safe=":/%")
    s,ct,b=get(uu); t=b.decode("utf-8","replace")
    print("MVR",u,s,ct,len(b))
    for m in re.finditer(r'href="([^"]+)"[^>]*>([^<]{0,120})',t):
        h,txt=m[1],html.unescape(m[2]).strip()
        hl=urllib.parse.unquote(h).lower()
        if any(k in hl+txt.lower() for k in ("статист","пътнотранспорт","престъп",".pdf",".xls","stat")):
            print("   ",urllib.parse.unquote(h)[:160],"|",txt[:80])
# 3. NSI justice
for u in ["https://www.nsi.bg/en/statistical-data/178","https://www.nsi.bg/en/content/6236/crime-and-criminal-justice","https://www.nsi.bg/en/statistical-data"]:
    s,ct,b=get(u); t=b.decode("utf-8","replace"); print("NSI",u,s,len(b))
    for m in re.finditer(r'href="([^"]+)"[^>]*>([^<]{0,120})',t):
        if re.search(r"(?i)crim|justice|convict|offen|traffic",m[0]): print("   ",m[1][:150],"|",m[2].strip()[:80])
