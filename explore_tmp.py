import urllib.request, os
UA={"User-Agent":"Mozilla/5.0 (bulgaria-in-numbers data bot)"}
B="https://www.bnb.bg"
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=90) as r: return r.read(), r.headers.get("Content-Type")
    except Exception as e: return None, str(e)
os.makedirs("tmpx",exist_ok=True)
D="/bnbweb/groups/public/documents/bnb_download/"
for f in ["01-s_bop_stan_pres_en.xlsx","s_bop_stan_total_en.xlsx","s_bop_goods_en.xlsx","s_bop_dir_invest_en.xlsx","bop_geo_brakedown_en.xlsx"]:
    d,ct=get(B+D+f); print(f, ct, d and len(d))
    if d: open("tmpx/"+f,"wb").write(d)
for i,q in enumerate(open("di_urls.txt").read().split("\n")):
    for lang in ["&toLang=_EN",""]:
        u=B+"/Statistics/StExternalSector/StDirectInvestments/StDIBulgaria/index.htm"+q+lang
        d,ct=get(u); print(i,lang,ct,d and len(d), d and d[:60])
        if d: open(f"tmpx/di_{i}{lang and '_en'}.bin","wb").write(d)
