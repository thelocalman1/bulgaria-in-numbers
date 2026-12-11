"""Write a SYNTHETIC JSON-stat response for tests. The values are made up
(a smooth pattern) and are never published; they only exercise the code."""
import json
import math
from pathlib import Path

geos = ["BG", "EA", "EU27_2020"]
times = [f"{y}-{m:02d}" for y in range(2021, 2027) for m in range(1, 13)][:-1]  # to 2026-11
value, status = {}, {}
for g_i, g in enumerate(geos):
    for t_i, t in enumerate(times):
        if g == "EU27_2020" and t == times[-1]:
            continue  # EU lags a month
        flat = g_i * len(times) + t_i
        value[str(flat)] = round(3 + 2 * math.sin(t_i / 9 + g_i), 1)
        if t == times[-1]:
            status[str(flat)] = "e"
doc = {
    "version": "2.0", "class": "dataset", "label": "SYNTHETIC TEST DATA",
    "updated": "2026-12-02T23:00:00+0100",
    "id": ["freq", "unit", "coicop18", "geo", "time"], "size": [1, 1, 1, 3, len(times)],
    "dimension": {
        "freq": {"category": {"index": {"M": 0}}},
        "unit": {"category": {"index": {"RCH_A": 0}}},
        "coicop18": {"category": {"index": {"TOTAL": 0}}},
        "geo": {"category": {"index": {g: i for i, g in enumerate(geos)}}},
        "time": {"category": {"index": {t: i for i, t in enumerate(times)}}},
    },
    "value": value, "status": status,
    "extension": {"status": {"label": {"e": "estimated"}}},
}
Path(__file__).with_name("fixtures").mkdir(exist_ok=True)
Path(__file__).with_name("fixtures").joinpath("synthetic_jsonstat.json").write_text(json.dumps(doc))
