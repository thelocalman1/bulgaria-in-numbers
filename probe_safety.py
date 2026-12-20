import re, urllib.request, urllib.parse, html
UA={"User-Agent":"bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
def get(u):
    u=urllib.parse.quote(u,safe=":/%?=&")
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60); return r.status,r.headers.get("Content-Type",""),r.read()
    except Exception as e: return getattr(e,"code",None),str(e),b""
seen=set()
def links(u,depth):
    if u in seen or depth<0: return
    seen.add(u)
    s,ct,b=get(u); t=b.decode("utf-8","replace")
    print("PAGE",u,s,len(b))
    sub=[]
    for m in re.finditer(r'href="([^"]+)"[^>]*>(.{0,200}?)</a>',t,re.S):
        h=urllib.parse.unquote(html.unescape(m[1])); txt=re.sub(r"<[^>]+>|\s+"," ",html.unescape(m[2])).strip()
        if re.search(r"(?i)\.(pdf|xlsx?|docx?|csv|zip)$|/media/|/file",h) or (("статистик" in h or "бюлетин" in h) and h not in seen):
            print("   ",h[:200],"|",txt[:100])
            if "статистик" in h and not re.search(r"\.(pdf|xls)",h):
                sub.append(urllib.parse.urljoin("https://www.mvr.bg/",h))
    for x in sub[:25]: links(x,depth-1)
for u in ["https://www.mvr.bg/dkiad/статистически-данни/статистика/месечен-бюлетин",
          "https://www.mvr.bg/programni-dokumenti-otcheti-analizi/статистика",
          "https://www.mvr.bg/programni-dokumenti-otcheti-analizi/статистика/преглед",
          "https://www.mvr.bg/programni-dokumenti-otcheti-analizi/статистика/годишен-бюлетин-полицейска-статистика",
          "https://www.mvr.bg/opp/статистически-данни"]:
    links(u,1)
