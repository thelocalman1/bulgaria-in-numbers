"""Freeze the data for the municipal waste recycling article (December 23, 2026).

Writes data/analysis/recycling-2024/:
- waste.csv: copy of data/waste/waste.csv (Eurostat cei_wm011, env_wasmun, env_ac_cur);
- bulgaria_treatment.csv: Eurostat env_wasmun, Bulgaria, thousand tonnes by treatment, from 2010;
- destinations_2024.csv: the same dataset for every EU country in 2024;
- nsi_municipal_waste.csv: table 6.2 of the NSI yearbook "Environment 2024" (PDF).
Run once; it does nothing when meta.json exists. With a folder as argument, saved copies of the
two API answers (bg.json, eu.json) and of the PDF (nsi.pdf) are read from it instead.
Recycled over generated must match the rates in waste.csv, so a wrong copy is refused.
"""
from __future__ import annotations

import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat import EU_MEMBERS  # noqa: E402

SRC = ROOT / "data" / "waste"
OUT = ROOT / "data" / "analysis" / "recycling-2024"
YEAR = "2024"
API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/env_wasmun?unit=THS_T&lang=EN"
URLS = {"bg.json": f"{API}&geo=BG&sinceTimePeriod=2010",
        "eu.json": f"{API}&time={YEAR}" + "".join(f"&geo={g}" for g in [*EU_MEMBERS, "EU27_2020"]),
        "nsi.pdf": "https://www.nsi.bg/en/file/37561/Okolna_sreda_2024.pdf"}
OPS = ["GEN", "TRT", "RCY", "RCY_M", "RCY_C_D", "DSP_L_OTH", "DSP_I_RCV_E", "PRP_REU"]
# Label at the end of the table row in the PDF -> our column.
NSI_ROWS = {"Total generated municipal wastes": "generated", "Delivered for landfilliling municipal waste": "landfill_direct",
            "Delivered for preliminary treatment": "preliminary_treatment",
            "Delivered for recycling municipal waste": "recycling_direct"}


def cells(js: dict, along: str) -> list[dict]:
    """Rows of a JSON-stat answer that varies by treatment and one more dimension."""
    ids, size = js["id"], js["size"]
    ops, keys = (js["dimension"][d]["category"]["index"] for d in ("wst_oper", along))
    step = {d: 1 for d in ids}
    for i in range(len(ids) - 2, -1, -1):
        step[ids[i]] = step[ids[i + 1]] * size[i + 1]
    rows = []
    for k, ki in keys.items():
        for op in OPS:
            i = str(ops[op] * step["wst_oper"] + ki * step[along])
            if js["value"].get(i) is not None:
                rows.append({along: k, "wst_oper": op, "thousand_tonnes": js["value"][i],
                             "status": js.get("status", {}).get(i, "")})
    return rows


def check(rows: list[dict], along: str, rates: dict) -> None:
    v = {(r[along], r["wst_oper"]): r["thousand_tonnes"] for r in rows}
    for k in {r[along] for r in rows}:
        want = rates.get(("BG", k) if along == "time" else (k, YEAR))
        if want is None or (k, "GEN") not in v or (k, "RCY") not in v:
            continue
        got = 100 * v[(k, "RCY")] / v[(k, "GEN")]
        if abs(got - want) > 0.25:
            raise SystemExit(f"{along} {k}: recycled/generated is {got:.1f}%, Eurostat's rate is {want}%.")


def nsi_table(pdf: Path) -> list[dict]:
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    table = text[text.index("6.2. Битови отпадъци"):][:6000]
    years = re.search(r"(20\d\d)(?:\s+20\d\d){4}", table).group(0).split()
    out = {y: {"year": y} for y in years}
    for label, col in NSI_ROWS.items():
        line = next(x for x in table.splitlines() if x.rstrip().endswith(label))
        nums = re.findall(r"\b\d+\b", line)
        if len(nums) != len(years):
            raise SystemExit(f"NSI table: {len(nums)} numbers for {label}.")
        for y, n in zip(years, nums):
            out[y][col] = int(n)
    for y, r in out.items():
        if abs(r["generated"] - r["landfill_direct"] - r["preliminary_treatment"] - r["recycling_direct"]) > 25:
            raise SystemExit(f"NSI table: the parts do not add up for {y}: {r}")
    return list(out.values())


def write(name: str, rows: list[dict]) -> None:
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    if (OUT / "meta.json").exists():
        print("recycling-2024: already frozen.")
        return
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tmp)
        if len(sys.argv) < 2:
            for name, url in URLS.items():
                with urllib.request.urlopen(url, timeout=120) as r:
                    (folder / name).write_bytes(r.read())
        bg, eu = (json.loads((folder / n).read_text()) for n in ("bg.json", "eu.json"))
        nsi = nsi_table(folder / "nsi.pdf")
    with (SRC / "waste.csv").open(newline="", encoding="utf-8") as f:
        rates = {(r["geo"], r["period"]): float(r["value"]) for r in csv.DictReader(f)
                 if r["series"] == "municipal_recycling" and r["value"]}
    bg_rows, eu_rows = cells(bg, "time"), cells(eu, "geo")
    check(bg_rows, "time", rates)
    check(eu_rows, "geo", rates)
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copy(SRC / "waste.csv", OUT / "waste.csv")
    write("bulgaria_treatment.csv", bg_rows)
    write("destinations_2024.csv", eu_rows)
    write("nsi_municipal_waste.csv", nsi)
    src = json.loads((SRC / "meta.json").read_text())
    meta = {"year": YEAR, "peak": "2020", "waste": src, "retrieved": "2026-12-22",
            "treatment": {"dataset": "env_wasmun", "label": "Municipal waste by waste management operations",
                          "eurostat_updated": bg["updated"], "bulgaria_url": URLS["bg.json"], "eu_url": URLS["eu.json"]},
            "nsi": {"label": "Environment 2024, table 6.2", "url": URLS["nsi.pdf"]}}
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
    print("recycling-2024: frozen.")


if __name__ == "__main__":
    main()
