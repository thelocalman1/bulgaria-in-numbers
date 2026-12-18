import urllib.request, re
UA={"User-Agent":"Mozilla/5.0 (bulgaria-in-numbers data bot)"}
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60) as r: return r.read().decode("utf-8","replace")
    except Exception as e: return f"ERR {e}"
for u in ["https://www.bnb.bg/AboutUs/PressOffice/POStatisticalPressReleases/POPRSBalancePayments/index.htm?toLang=_EN",
          "https://www.bnb.bg/Statistics/StExternalSector/StBalancePayments/index.htm?toLang=_EN",
          "https://www.bnb.bg/Statistics/StExternalSector/StDirectInvestments/index.htm?toLang=_EN",
          "https://www.bnb.bg/Statistics/StExternalSector/StForeignTrade/StFTExports/index.htm?toLang=_EN",
          "https://www.bnb.bg/Statistics/StExternalSector/StForeignTrade/index.htm?toLang=_EN"]:
    t=get(u); print("=====",u,len(t))
    if t.startswith("ERR"): print(t); continue
    for m in re.finditer(r'href="([^"]+)"[^>]*>(.*?)</a>',t,re.S):
        h,x=m.group(1),re.sub(r"<[^>]+>|\s+"," ",m.group(2)).strip()
        if re.search(r"xls|csv|pdf|zip|Balance|Invest|Trade|Export|Import|getData|download",h+x,re.I): print(h,"|",x[:100])
