"""Decide which sources the data workflow checks on this run, to save GitHub Actions minutes.

A private repository gets 2,000 free Actions minutes a month. Most runs used to fetch every
source, rebuild every page and upload the site even when nothing had changed. Now:

- Once a day (the first scheduled run of the Sofia day, at night right after NSI's website
  allowance resets) every source is checked and the site is rebuilt and uploaded.
  Nothing can go more than a day without a check.
- The other scheduled runs check only sources with a reason to look:
  * the official release calendar (data/releases/calendar.ics) lists a release for it that
    started in the last 36 hours,
  * the release watch (releases.yml) saw a new release for it today or yesterday
    (data/releases/hits.json),
  * Eurostat's table of contents says one of its datasets was updated today or yesterday,
  * it failed earlier today (same-day retry),
  * it is a weekly source and this is one of its usual publication days.
- A push to main (a merge) checks only sources whose fetch script changed, then rebuilds and
  uploads the site from the stored data. A manual run checks everything.
- The site is rebuilt and uploaded only on the daily full run, on a push or manual run, or
  when a fetched data file actually changed.

Usage:
  run_plan.py plan     writes due=" id id ", full=, idle= to $GITHUB_OUTPUT
  run_plan.py record   after the fetch steps: remembers failures and the daily full check
                       (needs STEPS = toJSON(steps) and DUE in the environment)
  run_plan.py toc      prints when Eurostat last updated each dataset the sources use

ADDING A SOURCE: add a Source line to SOURCES below with the workflow step id, then give the
step in .github/workflows/daily.yml
    if: contains(steps.plan.outputs.due, ' <id> ')
tests/test_run_plan.py checks that every fetch step and every Source match.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "data" / "runs" / "state.json"
CALENDAR = ROOT / "data" / "releases" / "calendar.ics"
HITS = ROOT / "data" / "releases" / "hits.json"
WORKFLOW = ROOT / ".github" / "workflows" / "daily.yml"
TOC_URL = "https://ec.europa.eu/eurostat/api/dissemination/catalogue/toc/txt?lang=en"
UA = {"User-Agent": "bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}

# Shared code: a change here can affect every source, so a push that touches it checks all.
SHARED = {"common.py", "eurostat.py", "xlsx_read.py", "kzp.py", "run_plan.py"}


@dataclass
class Source:
    id: str                       # the step id in daily.yml
    script: str                   # fetch script, so a push that changes it re-checks the source
    eurostat: tuple = ()          # Eurostat dataset codes: checked when the table of contents moves
    calendar: str = ""            # regex on the release calendar's SUMMARY lines
    watch: str = ""               # regex on release-watch hits: "<feed> | <title> | <pages>"
    weekdays: tuple = ()          # Sofia weekdays (0 = Monday) to check on every run
    daily_only: bool = False      # checked only on the daily full run (one-off or daily data)
    paths: tuple = ()             # other repo paths whose change in a push makes it due (inboxes)


SOURCES = [
    Source("inflation", "fetch_inflation.py", ("prc_hicp_minr",),
           calendar=r"^Eurostat: HICP inflation", watch=r"^(Eurostat|Euro indicators).*/inflation/"),
    Source("inflationeu", "fetch_inflation_eu.py", ("prc_hicp_minr",),
           calendar=r"^Eurostat: HICP inflation", watch=r"^(Eurostat|Euro indicators).*/inflation/"),
    Source("coreinflation", "fetch_core_inflation.py", ("prc_hicp_minr",),
           calendar=r"^Eurostat: HICP inflation", watch=r"^(Eurostat|Euro indicators).*/inflation/",
           paths=("scripts/eurostat_topic.py",)),
    Source("cpi", "fetch_cpi.py", calendar=r"^NSI: Inflation(?! flash)", watch=r"^NSI \|.*/inflation/"),
    Source("cpiitems", "fetch_cpi_items.py", calendar=r"^NSI: Inflation(?! flash)",
           watch=r"^NSI \|.*/inflation/"),
    Source("wages", "fetch_wages.py", ("nama_10_fte",), calendar=r"^NSI: Average wage",
           watch=r"^NSI \|.*/wages/"),
    Source("unemployment", "fetch_unemployment.py", ("une_rt_m",),
           calendar=r"^Eurostat: Unemployment", watch=r"/unemployment/"),
    Source("minwage", "fetch_minimum_wage.py", ("earn_mw_cur",), calendar=r"Minimum wages",
           watch=r"^(Eurostat|Euro indicators).*/wages/"),
    Source("population", "fetch_population.py", ("demo_gind",), calendar=r"Population",
           watch=r"/population/"),
    Source("gdp", "fetch_gdp.py", ("prc_ppp_ind_1", "nama_10_pc"), calendar=r"PPS|Price levels",
           watch=r"/gdp-per-person/"),
    Source("growth", "fetch_growth.py", ("namq_10_gdp", "namq_10_pe", "nama_10_gdp"), watch=r"/economic-growth/",
           paths=("scripts/eurostat_topic.py",)),
    Source("laborcosts", "fetch_labor_costs.py", ("lc_lci_r2_q", "lc_lci_lev"), watch=r"/labor-costs/",
           paths=("scripts/eurostat_topic.py",)),
    Source("construction", "fetch_construction.py", ("sts_copr_m",), watch=r"/construction/",
           paths=("scripts/eurostat_topic.py",)),
    Source("innovation", "fetch_innovation.py", ("isoc_e_aits", "isoc_eb_ai", "inn_cis14_bas")),
    Source("industry", "fetch_industry.py", ("sts_inpr_m",),
           watch=r"^(Eurostat|Euro indicators).*/industrial-production/"),
    Source("industrynsi", "fetch_industry_nsi.py", watch=r"^NSI \|.*/(industrial-production|producer-prices)/"),
    Source("vacancies", "fetch_vacancies.py", ("jvs_q_r21",), watch=r"/job-vacancies/"),
    Source("regions", "fetch_regions.py",
           ("demo_r_pjanaggr3", "demo_r_gind3", "nama_10r_3gdp", "lfst_r_lfu3rt", "lfst_r_lfe2emprt"),
           watch=r"/provinces/"),
    Source("publicfinance", "fetch_public_finances.py",
           ("gov_10q_ggdebt", "gov_10dd_edpt1", "gov_10a_main", "gov_10a_exp"), watch=r"/government-debt-and-budget/"),
    # Ember's monthly wholesale file has no feed; the daily full check picks up a new month.
    Source("electricity", "fetch_electricity.py", ("nrg_pc_204", "nrg_pc_205"), watch=r"/electricity-prices/"),
    Source("powermix", "fetch_power_mix.py", ("nrg_cb_pem",), watch=r"/electricity-prices/",
           paths=("scripts/eurostat_topic.py",)),
    Source("renewableenergy", "fetch_renewable_energy.py", ("nrg_ind_ren",), watch=r"/electricity-prices/",
           paths=("scripts/eurostat_topic.py",)),
    # KEVR's yearly price decisions; the daily full check finds a new one on its list.
    Source("householdenergy", "fetch_household_energy.py", ("prc_hicp_minr", "nrg_pc_204"),
           calendar=r"^Eurostat: HICP inflation", watch=r"^KEVR", paths=("scripts/eurostat_topic.py", "data/household-energy/notices.csv")),
    Source("gas", "fetch_gas.py", ("nrg_pc_202", "nrg_pc_203", "nrg_pc_202_c", "nrg_d_hhq"), watch=r"/natural-gas-prices/",
           paths=("scripts/eurostat_topic.py",)),
    # KEVR decides the gas price around the first of each month; the daily full check finds a new decision.
    Source("gaskevr", "fetch_gas_kevr.py", watch=r"^KEVR", paths=("scripts/fetch_household_energy.py",)),
    Source("housing", "fetch_housing.py", ("ilc_lvho05a", "ilc_lvho02", "ilc_lvho07a", "ilc_lvho08a", "ilc_lvho03", "ilc_lvps08",
                                           "ilc_mdes01", "ilc_mdho01", "ilc_mddw01", "ilc_mdho05"),
           watch=r"/housing-conditions/", paths=("scripts/eurostat_topic.py",)),
    Source("migration", "fetch_migration.py", calendar=r"^NSI: Population and demographic",
           watch=r"^NSI \|.*/(migration|population)/"),
    Source("protection", "fetch_protection.py", ("migr_asytpsm", "migr_asytpspop"), watch=r"^Eurostat.*/migration/",
           paths=("scripts/eurostat_topic.py",)),
    Source("trade", "fetch_trade.py", watch=r"^BNB.*/trade-and-investment/"),
    # NOI posts its quarterly pensions bulletin without a feed; the daily full check finds it.
    Source("pensions", "fetch_pensions.py", ("spr_exp_pens",)),
    Source("bnbmoney", "fetch_bnb_money.py",
           watch=r"^BNB.*/(interest-rates-and-loans|external-debt-and-reserves)/"),
    Source("rail", "fetch_rail.py", ("tran_sf_railac", "tran_sf_railvi", "rail_tf_trainmv"),
           watch=r"/rail-safety/"),
    # MVR posts its monthly road and crime reports on no fixed day and has no feed; the daily
    # full check picks up a new report within a day.
    Source("road", "fetch_road.py", ("sdg_11_40", "tran_sf_roadus"), watch=r"/road-safety/",
           paths=("scripts/mvr.py",)),
    Source("crime", "fetch_crime.py", ("crim_off_cat",), watch=r"/crime/", paths=("scripts/mvr.py",)),
    # NSI lists the yearly road report without a press release; the daily full check finds it.
    Source("roadnsi", "fetch_road_nsi.py", watch=r"^NSI \|.*/road-safety/",
           paths=("scripts/mvr.py", "scripts/fetch_industry_nsi.py")),
    # Monthly PDFs on no fixed day, like "road"; the daily full check finds a new one.
    Source("roadpolice", "fetch_road_police.py", paths=("scripts/mvr.py", "scripts/fetch_road.py")),
    Source("justice", "fetch_justice.py", watch=r"^NSI \|.*/crime/",
           paths=("scripts/fetch_nsi_tables.py", "scripts/fetch_industry_nsi.py")),
    Source("farm", "fetch_farm.py", ("aact_eaa06", "aact_eaa01"), watch=r"/farm-productivity/"),
    Source("taxes", "fetch_taxes.py", ("gov_10a_taxag",), watch=r"/taxes/",
           paths=("scripts/eurostat_topic.py",)),
    # The Commission replaces its yearly file each autumn, without a feed; the daily full check finds it.
    Source("eumoney", "fetch_eu_money.py", daily_only=True),
    Source("waste", "fetch_waste.py", ("cei_wm011", "env_ac_cur", "env_wasmun"), watch=r"/waste-and-recycling/",
           paths=("scripts/eurostat_topic.py",)),
    # Business surveys, border crossings, energy products and producer prices of services: one script.
    Source("nsitables", "fetch_nsi_tables.py",
           watch=r"^NSI \|.*/(business-climate|producer-prices|tourism|electricity-prices)/",
           paths=("scripts/eurostat_topic.py", "scripts/fetch_industry_nsi.py")),
    Source("sentiment", "fetch_sentiment.py", ("ei_bssi_m_r2", "ei_bsco_m", "ei_bsin_q_r2"),
           paths=("scripts/eurostat_topic.py",)),
    Source("emissions", "fetch_emissions.py", ("env_air_gge", "sdg_13_10", "nrg_chdd_a", "sdg_13_40"),
           paths=("scripts/eurostat_topic.py",)),
    Source("quality", "fetch_quality.py", ("ilc_pw01", "ilc_pw05", "ilc_pw01b", "ilc_pw03", "sdg_03_11", "sdg_16_40", "sdg_16_50"),
           paths=("scripts/eurostat_topic.py",)),
    Source("eutrade", "fetch_eu_trade.py", ("ext_lt_intratrd",), paths=("scripts/eurostat_topic.py",)),
    Source("jobless", "fetch_jobless.py", ("sdg_08_40", "sdg_08_20"), paths=("scripts/eurostat_topic.py",)),
    Source("producerprices", "fetch_producer_prices.py", ("sts_inpp_m", "sts_inppd_m", "sts_inppnd_m", "sts_sepp_q"),
           paths=("scripts/eurostat_topic.py",)),
    Source("investmentposition", "fetch_investment_position.py", ("tipsii40", "bop_iip6_q"),
           paths=("scripts/eurostat_topic.py",)),
    Source("births", "fetch_births.py", ("demo_find", "demo_nind", "demo_gind", "demo_fasec", "demo_pjangroup"),
           watch=r"/births-and-families/", paths=("scripts/eurostat_topic.py",)),
    Source("online", "fetch_online.py", ("isoc_ci_ifp_iu", "isoc_ec_ib20", "isoc_ci_ac_i", "isoc_ciegi_ac",
                                         "sdg_04_70", "isoc_ci_in_h"),
           watch=r"/life-online/", paths=("scripts/eurostat_topic.py",)),
    Source("health", "fetch_health.py", ("demo_mlexpec", "hlth_sha11_hf", "demo_minfind", "hlth_silc_08",
                                         "hlth_rinpat2", "hlth_ralos1", "hlth_rs_prs2",
                                         "hlth_cd_asdr2", "sdg_11_52", "sdg_03_30"), watch=r"/health/", paths=("scripts/eurostat_topic.py",)),
    Source("education", "fetch_education.py", ("edat_lfse_14", "edat_lfse_03", "trng_lfse_01", "gov_10a_exp", "sdg_04_40"),
           watch=r"/education/", paths=("scripts/eurostat_topic.py",)),
    Source("tourism", "fetch_tourism.py", ("tour_occ_nim", "tour_occ_arm", "tour_occ_ninat", "tour_occ_arnat"),
           watch=r"/tourism/", paths=("scripts/eurostat_topic.py",)),
    # CIK has no feed or calendar here; the daily full check picks up a new election's final page.
    Source("elections", "fetch_elections.py", daily_only=True),
    Source("houseprices", "fetch_house_prices.py", ("prc_hpi_q",), calendar=r"House price", watch=r"/house-prices/"),
    Source("poverty", "fetch_poverty.py", ("ilc_li02", "ilc_peps01n", "ilc_mdsd11", "ilc_di12", "ilc_di11",
                                           "ilc_mdes01", "ilc_mdes03", "ilc_li01", "ilc_di03"),
           calendar=r"[Pp]overty|living conditions", watch=r"/poverty-and-inequality/"),
    # EC, BNB, IMF and World Bank forecasts come a few times a year; the daily full check finds them.
    Source("forecasts", "fetch_forecasts.py", daily_only=True),
    # The Weekly Oil Bulletin usually comes out on Monday or Tuesday, sometimes later in a
    # holiday week; a check is four seconds and builds nothing unless a new week appeared.
    Source("fuel", "fetch_fuel.py", weekdays=(0, 1, 2, 3)),
    Source("fuelhicp", "fetch_fuel_hicp.py", ("prc_hicp_minr",), calendar=r"^Eurostat: HICP inflation",
           watch=r"^(Eurostat|Euro indicators).*/fuel-prices/", paths=("scripts/eurostat_topic.py",)),
    Source("food", "fetch_food_inflation.py", ("prc_hicp_minr",), calendar=r"^Eurostat: HICP inflation"),
    Source("foodspend", "fetch_food_spending.py", ("nama_10_cp18",)),
    # KZP publishes one file a day. The daily full run is now at night, possibly before
    # that day's file, so every run looks (4 seconds; it builds only on a new file).
    Source("basket", "fetch_basket.py", weekdays=(0, 1, 2, 3, 4, 5, 6)),
    Source("euro", "fetch_euro_prices.py", ("prc_hicp_minr",), calendar=r"^Eurostat: HICP inflation"),
    Source("accidents", "fetch_accidents.py", ("hsw_ph3_06",)),
    # Article data, fetched once and then frozen; a new article arrives with a push.
    Source("foodprices", "fetch_food_markups.py", daily_only=True),
    Source("caarticle", "fetch_current_account_article.py", daily_only=True),
    # A new article's photo.json arrives with its push, so the photo is fetched in that run.
    Source("photos", "commons_photo.py", daily_only=True, paths=("data/analysis/",)),
    # Files Pesho uploads on github.com (a push to main); the daily run retries what is left.
    Source("minfin", "read_minfin_inbox.py", daily_only=True, paths=("inbox/minfin/",)),
    Source("ibex", "read_ibex_inbox.py", daily_only=True, paths=("inbox/ibex/",)),
]
BY_ID = {s.id: s for s in SOURCES}


# ---------------------------------------------------------------- time and state

def sofia_now(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        return now.astimezone(ZoneInfo("Europe/Sofia"))
    except Exception:  # noqa: BLE001  no tz database: winter offset is close enough
        return now.astimezone(timezone(timedelta(hours=2)))


def load_state(path: Path = STATE) -> dict:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return {}


def save_state(state: dict, path: Path = STATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n")


# ---------------------------------------------------------------- reasons to look

def calendar_due(text: str, now: datetime) -> list[tuple[datetime, str]]:
    """Calendar releases that started in the last 36 hours: [(start, summary)].
    `now` is Sofia local time."""
    out = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        start = re.search(r"^DTSTART[^:]*:(\d{8}T\d{4})", block, re.M)
        summary = re.search(r"^SUMMARY:(.+)$", block, re.M)
        if not (start and summary):
            continue
        when = datetime.strptime(start.group(1), "%Y%m%dT%H%M")  # Sofia local time
        if when <= now.replace(tzinfo=None) <= when + timedelta(hours=36):
            out.append((when, summary.group(1).strip().replace("\\,", ",")))
    return out


def recent_hits(hits: list[dict], today: date) -> list[str]:
    """Release-watch hits from today or yesterday as "<feed> | <title> | <pages>" lines."""
    keep = {today.isoformat(), (today - timedelta(days=1)).isoformat()}
    return [f"{h.get('feed', '')} | {h.get('title', '')} | {' '.join(h.get('pages', []))}"
            for h in hits if h.get("day") in keep]


def parse_toc(text: str) -> dict[str, date]:
    """Eurostat table of contents (TXT, tab separated) -> {dataset code: last data update}."""
    lines = text.splitlines()
    if not lines:
        raise ValueError("empty table of contents")
    head = [h.strip().strip('"').lower() for h in lines[0].split("\t")]
    code_i = next(i for i, h in enumerate(head) if h == "code")
    upd_i = next(i for i, h in enumerate(head) if "last update of data" in h)
    out = {}
    for line in lines[1:]:
        cells = [c.strip().strip('"') for c in line.split("\t")]
        if len(cells) <= max(code_i, upd_i):
            continue
        m = re.match(r"(\d{2})\.(\d{2})\.(\d{4})", cells[upd_i])
        if m:
            d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            code = cells[code_i].lower()
            out[code] = max(d, out.get(code, d))
    if not out:
        raise ValueError("no dataset dates found in the table of contents")
    return out


def fetch_toc() -> dict[str, date]:
    req = urllib.request.Request(TOC_URL, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return parse_toc(r.read().decode("utf-8", "replace"))


def changed_paths(before: str) -> set[str] | None:
    """Repository paths changed since `before`, or None if that cannot be told."""
    if not before or set(before) == {"0"}:
        return None
    try:
        out = subprocess.run(["git", "diff", "--name-only", before, "HEAD"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout
    except Exception:  # noqa: BLE001
        return None
    return set(out.split())


# ---------------------------------------------------------------- the plan

def plan(event: str, now: datetime, state: dict, calendar_text: str, hits: list[dict],
         toc: dict[str, date] | None, changed: set[str] | None) -> dict:
    """Return {"full": bool, "due": {id: reason}, "notes": [...]}."""
    local = sofia_now(now)
    today = local.date()
    notes = []
    if event == "workflow_dispatch":
        return {"full": True, "due": {s.id: "manual run" for s in SOURCES}, "notes": notes}
    if event == "push":
        if changed is None or {"scripts/" + f for f in SHARED} & changed:
            why = "push changed shared code" if changed else "push (changes unknown)"
            return {"full": False, "due": {s.id: why for s in SOURCES}, "notes": notes}
        due = {}
        for s in SOURCES:
            hit = sorted(p for p in changed if p == "scripts/" + s.script or p.startswith(s.paths or ("\0",)))
            if hit:
                due[s.id] = "push changed " + hit[0]
        return {"full": False, "due": due, "notes": notes}
    if state.get("full_check") != today.isoformat():
        return {"full": True, "due": {s.id: "daily full check" for s in SOURCES}, "notes": notes}

    due: dict[str, str] = {}
    failed = state.get("failed", {})
    events = calendar_due(calendar_text, local)
    hit_lines = recent_hits(hits, today)
    window = {today, today - timedelta(days=1)}
    if toc is None:
        notes.append("Eurostat table of contents not readable: Eurostat sources checked anyway.")
    for s in SOURCES:
        if failed.get(s.id) == today.isoformat():
            due[s.id] = "failed earlier today, retrying"
        elif s.daily_only:
            continue
        elif s.calendar and any(re.search(s.calendar, summ) for _, summ in events):
            summ = next(summ for _, summ in events if re.search(s.calendar, summ))
            due[s.id] = "release calendar: " + summ
        elif s.watch and any(re.search(s.watch, h) for h in hit_lines):
            due[s.id] = "release watch: " + next(h for h in hit_lines if re.search(s.watch, h))[:120]
        elif s.eurostat and toc is None:
            due[s.id] = "Eurostat table of contents not readable"
        elif s.eurostat and any(toc.get(code) in window for code in s.eurostat):
            codes = [c for c in s.eurostat if toc.get(c) in window]
            due[s.id] = "Eurostat updated " + ", ".join(codes)
        elif local.weekday() in s.weekdays:
            due[s.id] = "weekly publication day"
    return {"full": False, "due": due, "notes": notes}


def record(state: dict, due: list[str], steps: dict, full: bool, today: date) -> dict:
    """Update state after the fetch steps: failures to retry today, and the daily full check."""
    failed = {k: v for k, v in state.get("failed", {}).items() if v == today.isoformat()}
    completed = True
    for sid in due:
        outcome = (steps.get(sid) or {}).get("outcome")
        if outcome == "success":
            failed.pop(sid, None)
        else:  # failed, or skipped because an earlier step stopped the run
            failed[sid] = today.isoformat()
            completed = completed and outcome == "failure"
    state = dict(state)
    state["failed"] = dict(sorted(failed.items()))
    # A full check that was cut short (a step never ran) is done again on the next run.
    if full and completed:
        state["full_check"] = today.isoformat()
    return state


# ---------------------------------------------------------------- command line

def _output(**kv) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    lines = [f"{k}={v}" for k, v in kv.items()]
    if path:
        with open(path, "a") as f:
            f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def _summary(text: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a") as f:
            f.write(text + "\n")


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "plan"
    now = datetime.now(timezone.utc)
    today = sofia_now(now).date()
    state = load_state()
    if cmd == "plan":
        event = os.environ.get("PLAN_EVENT") or os.environ.get("GITHUB_EVENT_NAME", "schedule")
        toc = None
        needs_toc = event == "schedule" and state.get("full_check") == today.isoformat()
        if needs_toc:
            try:
                toc = fetch_toc()
            except Exception as e:  # noqa: BLE001
                print(f"Eurostat table of contents failed: {e}")
        hits = []
        try:
            hits = json.loads(HITS.read_text())
        except (FileNotFoundError, ValueError):
            pass
        cal = CALENDAR.read_text(encoding="utf-8") if CALENDAR.exists() else ""
        scripts = changed_paths(os.environ.get("BEFORE_SHA", "")) if event == "push" else None
        p = plan(event, now, state, cal, hits, toc, scripts)
        rows = "\n".join(f"| {sid} | {why} |" for sid, why in p["due"].items()) or "| (none) | |"
        kind = "full check of every source" if p["full"] else "checking only sources with a reason"
        report = f"### Run plan: {kind}\n\n| Source | Why |\n|---|---|\n{rows}\n"
        for n in p["notes"]:
            report += f"\n{n}\n"
        print(report)
        _summary(report)
        due = " ".join(p["due"])
        idle = "true" if not p["due"] and event == "schedule" else "false"
        _output(due=f" {due} ", full=str(p["full"]).lower(), idle=idle, event=event)
        return 0
    if cmd == "record":
        steps = json.loads(os.environ.get("STEPS") or "{}")
        due = os.environ.get("DUE", "").split()
        full = os.environ.get("FULL") == "true"
        new = record(state, due, steps, full, today)
        if new != state:
            save_state(new)
            print(f"State updated: {json.dumps(new)}")
        else:
            print("State unchanged.")
        return 0
    if cmd == "toc":  # check by hand: when Eurostat last updated each dataset we use
        toc = fetch_toc()
        print(f"{len(toc)} datasets in Eurostat's table of contents")
        for s in SOURCES:
            for code in s.eurostat:
                print(f"{s.id:12} {code:16} {toc.get(code, 'NOT FOUND')}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
