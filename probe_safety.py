import urllib.request, urllib.parse, pathlib
UA={"User-Agent":"bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
out=pathlib.Path("probe"); out.mkdir(exist_ok=True)
log=[]
for name,u in [("ptp_2026_11.pdf","https://www.mvr.bg/upload/351459/5. Пътнотранспортни произшествия до НОЕМВРИ 2026 г..pdf"),
               ("tptp_2026_11.pdf","https://www.mvr.bg/upload/351460/7. ТЕЖКИ ПТП ДО НОЕМВРИ 2026 г.  ПО МЕСЕЦИ.pdf"),
               ("ptp_2025.pdf","https://www.mvr.bg/upload/307486/Пътнотранспортни произшествия през 2025 г..pdf"),
               ("tptp_2025.pdf","https://www.mvr.bg/upload/307691/ТЕЖКИ ПТП ПО МЕСЕЦИ - ПРЕЗ 2025 Г..pdf"),
               ("road_2026_11.xlsx","https://www.mvr.bg/upload/350040/ПТП ПО МЯСТО НА НАСТЪПВАНЕ - ВИД НА ПЪТЯ - 01.01.2026 Г. - 30.11.2026 Г..xlsx"),
               ("trav_1951_2017.xls","https://www.mvr.bg/upload/19428/травматизъм-1951-2017.xls")]:
    q=urllib.parse.quote(u,safe=":/%?=&")
    try:
        b=urllib.request.urlopen(urllib.request.Request(q,headers=UA),timeout=60).read(); (out/name).write_bytes(b); log.append(f"OK {name} {len(b)}")
    except Exception as e: log.append(f"FAIL {name} {e}")
(out/"log.txt").write_text("\n".join(log))
