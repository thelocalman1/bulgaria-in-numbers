import sys
sys.path.insert(0, "scripts")
import eurostat as es
out = open("tmpx/report.txt", "w")
for ds, p in [("nrg_pc_204", [("lastTimePeriod","2"),("geo","BG"),("geo","EU27_2020")]),
              ("nrg_pc_205", [("lastTimePeriod","2"),("geo","BG"),("geo","EU27_2020")])]:
    try:
        d = es.download(es.url(ds, p))
        out.write(f"\n=== {ds} updated={d.get('updated')} label={d.get('label')}\n")
        for dim in d["id"]:
            cat = d["dimension"][dim]["category"]
            out.write(f"  {dim}: {list(cat['index'])} {list(cat.get('label',{}).values())[:12]}\n")
        rows = es.rows(d)
        for r in rows:
            if r.get("tax") in ("I_TAX", "X_TAX") and r.get("currency") == "EUR" and r.get("consom") in ("KWH2500-4999", "MWH500-1999"):
                out.write(f"  {r}\n")
    except Exception as e:
        out.write(f"{ds} FAIL {e}\n")
out.close()
