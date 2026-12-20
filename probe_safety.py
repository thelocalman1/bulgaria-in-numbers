import urllib.request, urllib.parse, pathlib
UA={"User-Agent":"bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
out=pathlib.Path("probe"); out.mkdir(exist_ok=True)
B="https://www.mvr.bg/opp/полезна-информация1/безопасност-на-пътя/статистика"
log=[]
for name,u in [("st.html",B),("st_obshta.html",B+"/обща-статистика"),("st_years.html",B+"/загинали-при-птп-по-години"),
               ("st_road.html",B+"/птп-клас-път"),("st_obshtini.html",B+"/птп-загинали-общини")]:
    q=urllib.parse.quote(u,safe=":/%?=&")
    try:
        b=urllib.request.urlopen(urllib.request.Request(q,headers=UA),timeout=60).read(); (out/name).write_bytes(b); log.append(f"OK {name} {len(b)}")
    except Exception as e: log.append(f"FAIL {name} {e}")
(out/"log.txt").write_text("\n".join(log))
