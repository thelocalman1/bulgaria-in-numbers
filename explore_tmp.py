import urllib.request, json, sys
sys.path.insert(0, "scripts")
import eurostat as es
out = open("tmpx/report.txt", "w")
qs = {
 "ggdebt": ("gov_10q_ggdebt", [("unit","PC_GDP"),("sector","S13"),("na_item","GD"),("geo","BG"),("geo","EU27_2020"),("geo","EA20"),("geo","EA21"),("sinceTimePeriod","2023-Q1")]),
 "ggnfa": ("gov_10q_ggnfa", [("unit","PC_GDP"),("sector","S13"),("na_item","B9"),("na_item","TR"),("na_item","TE"),("geo","BG"),("sinceTimePeriod","2024-Q1")]),
 "edpt1": ("gov_10dd_edpt1", [("unit","PC_GDP"),("sector","S13"),("na_item","B9"),("na_item","GD"),("geo","BG"),("geo","EU27_2020"),("sinceTimePeriod","2023")]),
 "exp": ("gov_10a_exp", [("unit","PC_TOT"),("sector","S13"),("na_item","TE"),("geo","BG"),("lastTimePeriod","1")]),
 "main": ("gov_10a_main", [("unit","PC_GDP"),("sector","S13"),("na_item","TR"),("na_item","TE"),("geo","BG"),("geo","EU27_2020"),("lastTimePeriod","2")]),
}
for k,(ds,p) in qs.items():
    try:
        d = es.download(es.url(ds,p))
        out.write(f"\n=== {k} {ds} updated={d.get('updated')} label={d.get('label')}\n")
        for dim in d["id"]:
            cat = d["dimension"][dim]["category"]
            out.write(f"  {dim}: {list(cat['index'])[:15]} {[cat.get('label',{}).get(x) for x in list(cat['index'])[:12]] if dim in ('cofog99','na_item','geo') else ''}\n")
        for r in es.rows(d)[:60]: out.write(f"  {r}\n")
    except Exception as e:
        out.write(f"\n=== {k} FAIL {e}\n")
req = urllib.request.Request("https://api.imf.org/external/sdmx/2.1/data/IMF.RES,WEO/BGR..A", headers={"Accept":"application/vnd.sdmx.data+csv","User-Agent":"bulgaria-in-numbers/1.0"})
b = urllib.request.urlopen(req, timeout=90).read()
open("tmpx/weo_bgr.csv","wb").write(b)
out.write(f"\nWEO len {len(b)}\n")
out.close()
