import urllib.request, re, os
UA={"User-Agent":"Mozilla/5.0 (bulgaria-in-numbers data bot)"}
B="https://www.bnb.bg"
def get(u, raw=False):
    try:
        with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60) as r:
            d=r.read(); return d if raw else d.decode("utf-8","replace")
    except Exception as e: return f"ERR {e}"
os.makedirs("tmpx",exist_ok=True)
D="/bnbweb/groups/public/documents/bnb_download/"
for f in ["s_bop_press_a2_en.xlsx","s_bop_press_a2_bg.xlsx","s_trade_tables-exports_en.xls","s_trade_tables-imports_en.xls","s_trade_tables-exports_bg.xls","202610_s_bop_press_a1_en.pdf","s_bop_press_a3_en.pdf","s_bop_press_a3_bg.pdf"]:
    d=get(B+D+f,True); print(f, d[:80] if isinstance(d,str) else len(d))
    if not isinstance(d,str): open("tmpx/"+f,"wb").write(d)
for u in ["/Statistics/StExternalSector/StBalancePayments/StSearchStandard/index.htm","/Statistics/StExternalSector/StBalancePayments/StSearchAnalytical/index.htm",
          "/Statistics/StExternalSector/StDirectInvestments/StDIBulgaria/index.htm","/Statistics/StExternalSector/StForeignTrade/StFTImports/index.htm",
          "/AboutUs/PressOffice/POStatisticalPressReleases/POPRSBalancePayments/index.htm","/Statistics/StExternalSector/StForeignTrade/StFTExports/index.htm"]:
    for lang in ["?toLang=_EN",""]:
        t=get(B+u+lang)
        open("tmpx/"+u.strip("/").replace("/","_")+(lang and "_EN")+".html","w").write(t)
