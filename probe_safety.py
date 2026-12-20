import urllib.request, urllib.parse, pathlib, subprocess
UA={"User-Agent":"bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
out=pathlib.Path("probe"); out.mkdir(exist_ok=True)
for name,u in [("stat_2025.xlsx","https://www.mvr.bg/upload/315961/STAT_2025.xlsx"),
               ("stat_2024.xlsx","https://www.mvr.bg/upload/280197/stat_2024.xlsx"),
               ("ptp_2000_2013.xlsx","https://www.mvr.bg/upload/9516/93fd836f-ptp-xlsx.xlsx"),
               ("bul_2026_10.pdf","https://www.mvr.bg/upload/349903/1БЮЛЕТИН_October.pdf"),
               ("bul_2025_12.pdf","https://www.mvr.bg/upload/302932/БЮЛЕТИН_December.pdf"),
               ("monthly.html","https://www.mvr.bg/dkiad/статистически-данни/статистика/месечен-бюлетин"),
               ("annual.html","https://www.mvr.bg/dkiad/статистически-данни/статистика/годишен-бюлетин-полицейска-статистика")]:
    q=urllib.parse.quote(u,safe=":/%?=&")
    try:
        (out/name).write_bytes(urllib.request.urlopen(urllib.request.Request(q,headers=UA),timeout=90).read()); print("OK",name)
    except Exception as e: print("FAIL",name,e)
