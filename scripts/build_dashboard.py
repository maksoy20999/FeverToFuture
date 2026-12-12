"""Build the Strep A Bronze dashboard from the raw challenge CSVs.

Usage:  python3 build_dashboard.py <data_dir> <template.html> <out.html>

Every number on the dashboard is computed either here (data preparation and
data-quality counts) or in the page's calc script from the records embedded
here. Nothing is typed in by hand. The script stops if the data breaks any
assumption the dashboard relies on.
"""
import json
import pathlib
import sys
from zoneinfo import ZoneInfo

import pandas as pd

DATA, TEMPLATE, OUT = (pathlib.Path(a) for a in sys.argv[1:4])
BASELINE_LAST_YEAR = 2022  # register baseline = years before the trial's first visit year (checked below)

rd = lambda n: pd.read_csv(DATA / n, dtype=str, keep_default_na=False)
vis, tst, trt, par = rd("gas_visits.csv"), rd("gas_tests.csv"), rd("gas_treatment.csv"), rd("gas_participants.csv")
runs, com, reg, pop, bands = rd("gas_poct_runs.csv"), rd("communities.csv"), rd("regions.csv"), rd("population.csv"), rd("age_bands.csv")
arf, pat = rd("arf_episodes.csv"), rd("patients.csv")


def require(cond, msg):
    if not cond:
        raise SystemExit(f"DATA CHECK FAILED: {msg}")


# ---------- assumptions the dashboard depends on
require(tst.visit_id.is_unique and tst.visit_id.isin(vis.visit_id).all(), "one test per visit")
require(set(trt.visit_id) == set(tst.visit_id) and trt.visit_id.is_unique, "one treatment row per test")
require((tst.sample_collection_date == tst.merge(vis, on="visit_id").visit_date).all(), "sample date == visit date")
require(int(vis.visit_date.min()[:4]) == BASELINE_LAST_YEAR + 1, "trial starts the year after the register baseline")
DETECTED, NOT_DETECTED = "Strep A detected", "Strep A not detected"
known = {DETECTED, NOT_DETECTED, "Assay Invalid. Repeat Assay.", "Error Assay Aborted.",
         "Strep A Indeterminate. Repeat Assay.", ""}
require(set(tst.result_1) | set(tst.result_2_if_repeat) <= known, "result values are the documented ones")

# ---------- reference tables
band_labels = list(bands.age_band)
band_edges = [int(x) for x in bands.age_min] + [10**6]
trial_regions = sorted(com[com.in_gas_trial == "Yes"].region_id.unique())
reg = reg[reg.region_id.isin(trial_regions)].sort_values("region_id").reset_index(drop=True)
r_idx = {r: i for i, r in enumerate(reg.region_id)}
com = com[com.in_gas_trial == "Yes"].sort_values("community_id").reset_index(drop=True)
c_idx = {c: i for i, c in enumerate(com.community_id)}
tz_of = {"WA": "Australia/Perth", "NT": "Australia/Darwin", "QLD": "Australia/Brisbane",
         "SA": "Australia/Adelaide", "NSW": "Australia/Sydney"}
c_tz = com.merge(reg[["region_id", "jurisdiction"]], on="region_id").set_index("community_id").jurisdiction.map(tz_of)
require(c_tz.notna().all(), "every trial community has a known time zone")

# ---------- test-level records
t = tst.merge(vis, on="visit_id").merge(trt, on="visit_id").merge(par, on="participant_id")
require(t.community_id.isin(c_idx).all(), "every test is in a trial community")
dob, vd = pd.to_datetime(t.date_of_birth), pd.to_datetime(t.visit_date)
age = vd.dt.year - dob.dt.year - ((vd.dt.month < dob.dt.month) | ((vd.dt.month == dob.dt.month) & (vd.dt.day < dob.dt.day)))
require((age >= 0).all(), "no negative ages")
t["band"] = pd.cut(age, bins=band_edges, right=False, labels=False).astype(int)

final = t.result_2_if_repeat.where(t.result_2_if_repeat != "", t.result_1)
t["fr"] = final.map({DETECTED: 1, NOT_DETECTED: 0}).fillna(2).astype(int)  # 2 = unresolved
dx_vals = sorted(t.diagnosis.unique())
symptoms = ["Fever", "Sore throat", "Swelling", "Lethargy"]
sym_sets = t.other_symptoms.str.split(";").apply(lambda xs: {x.strip() for x in xs})
require(sym_sets.apply(lambda s: s <= set(symptoms) | {"None of the above"}).all(), "symptom values are the known ones")
t["sy"] = sym_sets.apply(lambda s: sum(1 << i for i, n in enumerate(symptoms) if n in s))
require((t.days_to_treatment == "").eq(t.treated_for_gas_skin_infection == "No").all(), "blank days == not treated")
t["dt"] = pd.to_numeric(t.days_to_treatment, errors="coerce").fillna(-1).astype(int)
types = ["PoCT", "Laboratory culture"]
require(set(t.test_type) <= set(types), "test types")
t = t.sort_values(["visit_date", "visit_id"])
tests = {
    "d": t.visit_date.tolist(),
    "c": t.community_id.map(c_idx).tolist(),
    "ty": t.test_type.map(types.index).tolist(),
    "ag": t.band.tolist(),
    "dx": t.diagnosis.map(dx_vals.index).tolist(),
    "sy": t.sy.tolist(),
    "ss": (t.skin_sores_present == "Yes").astype(int).tolist(),
    "fr": t.fr.tolist(),
    "dt": t.dt.tolist(),
    "tat": t.result_turnaround_hours.astype(float).tolist(),
    "rp": (t.result_2_if_repeat != "").astype(int).tolist(),
}

# ---------- analyser runs: local date per run, per community
clinic_to_c = com.set_index("clinic_name").community_id
require(runs.clinic_name.isin(clinic_to_c.index).all(), "every run maps to a trial clinic")
runs["community_id"] = runs.clinic_name.map(clinic_to_c)
utc = pd.to_datetime(runs.analysis_datetime_utc, utc=True)
runs["local"] = [u.tz_convert(ZoneInfo(c_tz[c])).strftime("%Y-%m-%d") for u, c in zip(utc, runs.community_id)]
run_dates = {c_idx[c]: sorted(g.local) for c, g in runs.groupby("community_id")}

# ---------- population (Indigenous, by trial region x year x age band)
pop = pop[(pop.indigenous_status == "Indigenous") & pop.region_id.isin(trial_regions)]
require(sorted(pop.age_band.unique()) == sorted(band_labels), "population bands match age_bands.csv")
pop_tbl = {}
for (r, y, b), v in pop.groupby(["region_id", "year", "age_band"]).population.sum().items():
    pop_tbl.setdefault(r_idx[r], {}).setdefault(y, [0] * len(band_labels))[band_labels.index(b)] = int(v)

# ---------- ARF register baseline (Indigenous, pre-trial years, trial regions)
a = arf.merge(pat, on="patient_id")
a = a[(a.indigenous_status == "Indigenous") & (a.onset_date.str[:4].astype(int) <= BASELINE_LAST_YEAR) & a.region_id.isin(trial_regions)]
a["band"] = pd.cut(a.age_at_onset.astype(int), bins=band_edges, right=False, labels=False).astype(int)
arf_tbl = {r_idx[r]: [int((g.band == i).sum()) for i in range(len(band_labels))] for r, g in a.groupby("region_id")}
arf_years = [str(y) for y in range(int(arf.onset_date.min()[:4]), BASELINE_LAST_YEAR + 1)]

# ---------- data-quality facts (global)
text = (DATA / "gas_poct_hl7_messages.txt").read_text(encoding="utf-8")
msg_ids = [b.strip().splitlines()[0].split("|")[9] for b in text.split("\n\n")
           if b.strip() and not b.strip().startswith("#")]
hl7_dupes = len(msg_ids) - len(set(msg_ids))
require(set(msg_ids) == set(runs.message_control_id), "HL7 message IDs == runs CSV IDs")
last_run = runs.sort_values("run_sequence").groupby("test_id").tail(1).merge(tst, on=["test_id", "visit_id"])
coll =[pd.Timestamp(f"{d} {tm}").tz_localize(ZoneInfo(c_tz[c])).tz_convert("UTC") for d, tm, c in
        zip(last_run.sample_collection_date,
            pd.to_datetime(last_run.sample_collection_time, format="%I:%M %p").dt.strftime("%H:%M"),
            last_run.community_id)]
gap_h = (pd.to_datetime(last_run.message_datetime_utc, utc=True) - pd.Series(coll, index=last_run.index)).dt.total_seconds() / 3600
tat_mismatch = int(((last_run.result_turnaround_hours.astype(float) - gap_h).abs() > 0.25).sum())
v2 = vis.merge(com[["community_id", "community_name", "poct_start_date"]], on="community_id")
unavail = v2[(v2.poct_start_date != "") & (v2.visit_date >= v2.poct_start_date) & (v2.poct_available == "No")]
arf_all = arf.merge(pat, on="patient_id")
dob_a, on_a = pd.to_datetime(arf_all.date_of_birth), pd.to_datetime(arf_all.onset_date)
calc_age = on_a.dt.year - dob_a.dt.year - ((on_a.dt.month < dob_a.dt.month) | ((on_a.dt.month == dob_a.dt.month) & (on_a.dt.day < dob_a.dt.day)))
age_off = calc_age != arf_all.age_at_onset.astype(int)
on_bday = bool(age_off.any() and ((dob_a.dt.strftime("%m-%d") == on_a.dt.strftime("%m-%d"))[age_off].all()
                                  and ((calc_age - arf_all.age_at_onset.astype(int)).abs()[age_off] == 1).all()))
quality = [
    {"n": hl7_dupes, "what": "HL7 result messages sent twice (identical copies)",
     "effect": "Removed before counting. Counting raw messages would add that many phantom runs."},
    {"n": int((t.fr == 2).sum()), "what": "tests with no usable result after a repeat run",
     "effect": "Left out of positivity, shown as their own count."},
    {"n": int(sum(tests["rp"])), "what": "PoCT tests whose first run failed and had to be repeated",
     "effect": f"Out of {int((t.test_type == 'PoCT').sum()):,} PoCT tests. The repeat result is used."},
    {"n": tat_mismatch, "what": "PoCT tests where the recorded turnaround differs from the analyser clock by more than 15 minutes",
     "effect": f"Longest PoCT turnaround: {last_run.result_turnaround_hours.astype(float).max():.1f} h recorded, "
               f"{gap_h.max():.1f} h by the analyser clock. Treat turnaround to the decimal with caution."},
    {"n": len(unavail), "what": "visits after PoCT go-live marked 'PoCT not available'",
     "effect": "; ".join(sorted({f"{r.community_name} {r.visit_date[:7]}" for r in unavail.itertuples()})) + ". Possible analyser downtime."},
    {"n": int((vis.eligible_for_poct_trial == "No").sum()), "what": "visits not eligible for a test (no test row)",
     "effect": "Not counted as tests."},
    {"n": int(((t.fr == 0) & (t.dt >= 0)).sum()), "what": "people treated after a negative result",
     "effect": "Outside Bronze scope; shown for awareness."},
    {"n": int(age_off.sum()), "what": "ARF episodes where the register's age at onset disagrees with the date of birth",
     "effect": ("All are one year out and fall on the person's birthday. " if on_bday else "") + "Register age used as given."},
]

payload = {
    "asOf": t.visit_date.max(),
    "bands": band_labels, "types": types, "dx": dx_vals, "symptoms": symptoms,
    "regions": [{"id": r.region_id, "name": r.health_region, "jur": r.jurisdiction} for r in reg.itertuples()],
    "communities": [{"id": c.community_id, "name": c.community_name, "r": r_idx[c.region_id],
                     "start": c.poct_start_date or None} for c in com.itertuples()],
    "tests": tests, "runs": run_dates, "pop": pop_tbl,
    "arf": {"years": [arf_years[0], arf_years[-1]], "episodes": arf_tbl}, "quality": quality,
}
blob = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
html = TEMPLATE.read_text(encoding="utf-8")
require(html.count("/*__DATA__*/null") == 1, "template has one data placeholder")
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(html.replace("/*__DATA__*/null", blob), encoding="utf-8")
print(f"wrote {OUT} ({OUT.stat().st_size/1024:.0f} KB): {len(t):,} tests, {len(com)} communities, "
      f"{len(reg)} regions, data to {payload['asOf']}")
