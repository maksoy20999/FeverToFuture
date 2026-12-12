"""Independent check of the dashboard's numbers.

Usage: python3 verify.py <data_dir> <dashboard.html>

Recomputes headline figures straight from the CSVs with pandas + scipy (exact
integrals) and compares them with the page's own calc code run in Node on the
data embedded in the page. Exits non-zero on any mismatch.
"""
import json, pathlib, re, subprocess, sys, tempfile
import numpy as np
import pandas as pd
from scipy import integrate, stats

DATA, HTML = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
page = HTML.read_text(encoding="utf-8")
blob = re.search(r"<script>const DATA=(.*?);</script>", page, re.S).group(1)
calc = re.search(r"/\*CALC_START\*/(.*?)/\*CALC_END\*/", page, re.S).group(1)
emb = json.loads(blob.replace("<\\/", "</"))

rd = lambda n: pd.read_csv(DATA / n, dtype=str, keep_default_na=False)
t = rd("gas_tests.csv").merge(rd("gas_visits.csv"), on="visit_id").merge(rd("gas_treatment.csv"), on="visit_id").merge(rd("gas_participants.csv"), on="participant_id")
com, reg, pop = rd("communities.csv"), rd("regions.csv"), rd("population.csv")
t = t.merge(com[["community_id", "region_id"]], on="community_id")
fin = t.result_2_if_repeat.where(t.result_2_if_repeat != "", t.result_1)
t["res"] = fin.isin(["Strep A detected", "Strep A not detected"]); t["pos"] = fin.eq("Strep A detected")
t["dtn"] = pd.to_numeric(t.days_to_treatment, errors="coerce")
dob, vd = pd.to_datetime(t.date_of_birth), pd.to_datetime(t.visit_date)
age = vd.dt.year - dob.dt.year - ((vd.dt.month < dob.dt.month) | ((vd.dt.month == dob.dt.month) & (vd.dt.day < dob.dt.day)))
t["band"] = pd.cut(age, [0, 5, 15, 25, 35, 45, 10**6], right=False, labels=False)
as_of = t.visit_date.max()
ts = lambda s: pd.Timestamp(s)
rS = (ts(as_of) - pd.Timedelta(days=90)).strftime("%Y-%m-%d")
pS, pE = (ts(rS) - pd.Timedelta(days=365)).strftime("%Y-%m-%d"), (ts(rS) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
lS, lE = (ts(rS) - pd.DateOffset(years=1)).strftime("%Y-%m-%d"), (ts(as_of) - pd.DateOffset(years=1)).strftime("%Y-%m-%d")

def summ(x):
    p = x[x.pos]
    return dict(n=len(x), res=int(x.res.sum()), pos=int(x.pos.sum()), same=int((p.dtn == 0).sum()), untr=int(p.dtn.isna().sum()),
                nP=int((x.test_type == "PoCT").sum()), sameP=int(((p.dtn == 0) & (p.test_type == "PoCT")).sum()), posP=int((p.test_type == "PoCT").sum()))

def p_greater(a1, b1, a2, b2):
    f = lambda x: stats.beta.pdf(x, a1, b1) * stats.beta.cdf(x, a2, b2)
    lo, hi = min(stats.beta.ppf(1e-12, a1, b1), 0.5), max(stats.beta.ppf(1 - 1e-12, a1, b1), 0.5)
    return integrate.quad(f, lo, hi, limit=400, points=[stats.beta.mean(a1, b1)])[0]

def ref(mask):
    x = t[mask]
    R = summ(x[(x.visit_date >= rS) & (x.visit_date <= as_of)])
    P = summ(x[(x.visit_date >= pS) & (x.visit_date <= pE)])
    L = summ(x[(x.visit_date >= lS) & (x.visit_date <= lE)])
    sig = {}
    e1, e2 = (ts(as_of) - ts(rS)).days + 1, (ts(lE) - ts(lS)).days + 1
    if R["n"] + L["n"]: sig["vol"] = stats.beta.cdf(e1 / (e1 + e2), R["n"] + .5, L["n"] + .5)
    if R["res"] and P["res"]: sig["pos"] = p_greater(R["pos"] + .5, R["res"] - R["pos"] + .5, P["pos"] + .5, P["res"] - P["pos"] + .5)
    if R["pos"] and P["pos"]:
        sig["same"] = p_greater(P["same"] + .5, P["pos"] - P["same"] + .5, R["same"] + .5, R["pos"] - R["same"] + .5)
        sig["untr"] = p_greater(R["untr"] + .5, R["pos"] - R["untr"] + .5, P["untr"] + .5, P["pos"] - P["untr"] + .5)
    return dict(all=summ(x), recent=R, prev=P, last=L, sig=sig)

cidx = {c["id"]: i for i, c in enumerate(emb["communities"])}
ridx = {r["id"]: i for i, r in enumerate(emb["regions"])}
cases = {
    "all": ({}, pd.Series(True, index=t.index)),
    "region R01": ({"r": ridx["R01"]}, t.region_id == "R01"),
    "community C036": ({"c": cidx["C036"]}, t.community_id == "C036"),
    "lab-only C003": ({"c": cidx["C003"]}, t.community_id == "C003"),
    "PoCT only": ({"ty": 0}, t.test_type == "PoCT"),
    "age 5-14": ({"ag": 1}, t.band == 1),
    "impetigo, R12": ({"dx": emb["dx"].index("GAS impetigo"), "r": ridx["R12"]}, (t.diagnosis == "GAS impetigo") & (t.region_id == "R12")),
}

js = "const DATA=" + blob + ";\n" + calc + """
const cases = %s, out = {};
for (const k in cases) {
  const s = Object.assign({r:null,c:null,ty:null,ag:null,dx:null}, cases[k]);
  const idx = C.select(s), w = C.windows(idx), a = C.agg(); idx.forEach(i => C.add(a, i));
  const pick = z => ({n:z.n,res:z.res,pos:z.pos,same:z.same,untr:z.untr,nP:z.nP,sameP:z.sameP,posP:z.posP});
  const sig = {}; C.signals(w, null).forEach(x => sig[x.key] = x.p);
  const ser = C.series(idx, "M"), serQ = C.series(idx, "Q");
  out[k] = {all: pick(a), recent: pick(w.recent), prev: pick(w.prev), last: pick(w.last), sig,
            serN: ser.reduce((s,r)=>s+r.n,0), serQN: serQ.reduce((s,r)=>s+r.n,0), serPos: ser.reduce((s,r)=>s+r.pos,0)};
}
out._cov = C.coverage(DATA.regions.map((_,i)=>i), C.select({r:null,c:null,ty:null,ag:null,dx:null})).map(r => r.rate);
out._arf = C.arfRates(DATA.regions.map((_,i)=>i)).map(r => r.rate);
out._sil = DATA.communities.map((c,i) => C.silence(i));
console.log(JSON.stringify(out));
""" % json.dumps({k: v[0] for k, v in cases.items()})
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
    f.write(js)
got = json.loads(subprocess.run(["node", f.name], capture_output=True, text=True, check=True).stdout)

bad = 0
def check(label, a, b, tol=0):
    global bad
    ok = (a == b) if tol == 0 else abs(a - b) <= tol
    if not ok:
        bad += 1
        print(f"  MISMATCH {label}: reference={a} page={b}")
    return ok

maxdp = 0
for k, (_, mask) in cases.items():
    r = ref(mask); g = got[k]
    for part in ["all", "recent", "prev", "last"]:
        for f_ in r[part]:
            check(f"{k}.{part}.{f_}", r[part][f_], g[part][f_])
    check(f"{k}.series total", r["all"]["n"], g["serN"]); check(f"{k}.quarter total", r["all"]["n"], g["serQN"])
    check(f"{k}.series positives", r["all"]["pos"], g["serPos"])
    for s_ in r["sig"]:
        maxdp = max(maxdp, abs(r["sig"][s_] - g["sig"][s_]))
        check(f"{k}.P({s_})", round(r["sig"][s_], 4), round(g["sig"][s_], 4), tol=0.005)
    print(f"{k:16s} tests={g['all']['n']:6d} recent={g['recent']['n']:5d} "
          + " ".join(f"P({s})={g['sig'][s]:.3f}/{r['sig'][s]:.3f}" for s in r["sig"]))
print(f"largest probability difference page vs scipy: {maxdp:.5f}")

# coverage and ARF rates, recomputed independently
pi = pop[pop.indigenous_status == "Indigenous"].assign(population=lambda d: d.population.astype(int))
trial_regions = sorted(com[com.in_gas_trial == "Yes"].region_id.unique())
first, last = ts(t.visit_date.min()), ts(as_of)
py = np.zeros(6)
for y in range(first.year, last.year + 1):
    a, b = max(first, ts(f"{y}-01-01")), min(last, ts(f"{y}-12-31"))
    frac = ((b - a).days + 1) / ((ts(f"{y}-12-31") - ts(f"{y}-01-01")).days + 1)
    p = pi[(pi.year == str(y)) & pi.region_id.isin(trial_regions)].groupby("age_band").population.sum().reindex(["0-4", "5-14", "15-24", "25-34", "35-44", "45+"])
    py += p.values * frac
cov = t.groupby("band").size().reindex(range(6)).values / py * 1000
arf, pat = rd("arf_episodes.csv"), rd("patients.csv")
a_ = arf.merge(pat, on="patient_id"); a_ = a_[(a_.indigenous_status == "Indigenous") & (a_.onset_date <= "2022-12-31") & a_.region_id.isin(trial_regions)]
ep = pd.cut(a_.age_at_onset.astype(int), [0, 5, 15, 25, 35, 45, 10**6], right=False, labels=False).value_counts().reindex(range(6)).values
pya = pi[(pi.year <= "2022") & pi.region_id.isin(trial_regions)].groupby("age_band").population.sum().reindex(["0-4", "5-14", "15-24", "25-34", "35-44", "45+"]).values
arf_rate = ep / pya * 1e5
for j in range(6):
    check(f"coverage band {j}", round(cov[j], 3), round(got["_cov"][j], 3), tol=0.001)
    check(f"ARF rate band {j}", round(arf_rate[j], 3), round(got["_arf"][j], 3), tol=0.001)
print("coverage per 1,000/yr:", np.round(cov, 1).tolist())
print("ARF per 100k/yr:", np.round(arf_rate, 1).tolist())
sil = [(emb["communities"][i]["name"], s["gap"], round(s["perWeek"], 2), round(s["pChance"], 4)) for i, s in enumerate(got["_sil"]) if s and s["pChance"] is not None]
print("analyser silence, lowest chance first:", sorted(sil, key=lambda z: z[3])[:5])
# urgency levels: signals, analyser silence and Benjamini-Hochberg recomputed independently
from zoneinfo import ZoneInfo
runs = rd("gas_poct_runs.csv")
tzs = {"WA": "Australia/Perth", "NT": "Australia/Darwin", "QLD": "Australia/Brisbane", "SA": "Australia/Adelaide", "NSW": "Australia/Sydney"}
cj = com.merge(reg[["region_id", "jurisdiction"]], on="region_id").set_index("clinic_name")
runs["local"] = [pd.Timestamp(u).tz_convert(ZoneInfo(tzs[cj.jurisdiction[c]])).strftime("%Y-%m-%d") for u, c in zip(runs.analysis_datetime_utc, runs.clinic_name)]
runs["community_id"] = runs.clinic_name.map(cj.community_id)
fam = []  # (community, key, pv)
for c in [x["id"] for x in emb["communities"]]:
    for key, pv in ((k, 1 - v) for k, v in ref(t.community_id == c)["sig"].items()):
        fam.append((c, key, pv))
    start = com.set_index("community_id").poct_start_date[c]
    rr = sorted(runs[runs.community_id == c].local)
    if start and start <= as_of and rr:
        frm = max(start, (ts(as_of) - pd.Timedelta(days=364)).strftime("%Y-%m-%d"))
        n = sum(frm <= d <= as_of for d in rr)
        if n:
            lam = n / ((ts(as_of) - ts(frm)).days + 1)
            fam.append((c, "sil", float(np.exp(-lam * (ts(as_of) - ts(rr[-1])).days))))
pv = np.array([f[2] for f in fam]); order = np.argsort(pv); m = len(pv)
q = np.empty(m); run_ = 1.0
for rank in range(m - 1, -1, -1):
    run_ = min(run_, pv[order[rank]] * m / (rank + 1)); q[order[rank]] = run_
lv = {}
for (c, k, p_), qq in zip(fam, q):
    l = "act" if qq <= 0.05 else "watch" if p_ <= 0.05 else "ok"
    lv[c] = max(lv.get(c, "ok"), l, key=["ok", "watch", "act"].index)
js2 = "const DATA=" + blob + ";\n" + calc + "\nconsole.log(JSON.stringify(C.network({ty:null,ag:null,dx:null}).rows.map(r=>r.lv)));"
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f2:
    f2.write(js2)
page_lv = json.loads(subprocess.run(["node", f2.name], capture_output=True, text=True, check=True).stdout)
for i, c in enumerate(emb["communities"]):
    check(f"urgency {c['name']}", lv[c["id"]], page_lv[i])
print(f"urgency (independent): {m} checks, act={list(lv.values()).count('act')} watch={list(lv.values()).count('watch')} ok={list(lv.values()).count('ok')}")
print("RESULT:", "PASS" if not bad else f"FAIL ({bad} mismatches)")
sys.exit(1 if bad else 0)
