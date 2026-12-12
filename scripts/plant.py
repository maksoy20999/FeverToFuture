"""Plant two known problems in a copy of the data: a positivity jump in Pandanus Flat (C039)
and untreated positives in Boab Hill (C001), both in the last 13 weeks."""
import sys, pathlib
import pandas as pd
D = pathlib.Path(sys.argv[1])
t = pd.read_csv(D / "gas_tests.csv", dtype=str, keep_default_na=False)
v = pd.read_csv(D / "gas_visits.csv", dtype=str, keep_default_na=False)
r = pd.read_csv(D / "gas_treatment.csv", dtype=str, keep_default_na=False)
start = (pd.Timestamp(v.visit_date.max()) - pd.Timedelta(days=90)).strftime("%Y-%m-%d")
recent = v[v.visit_date >= start].set_index("visit_id").community_id
a = t.visit_id.map(recent).eq("C039") & t.result_1.eq("Strep A not detected") & t.result_2_if_repeat.eq("")
flip = a[a].index[: int(a.sum() * 0.8)]
t.loc[flip, "result_1"] = "Strep A detected"
pos = t[t.visit_id.map(recent).eq("C001") & (t.result_2_if_repeat.where(t.result_2_if_repeat != "", t.result_1) == "Strep A detected")].visit_id
m = r.visit_id.isin(pos)
r.loc[m, ["treatment_date", "treatment_administered", "days_to_treatment", "other_treatment_detail"]] = ""
r.loc[m, "treated_for_gas_skin_infection"] = "No"
t.to_csv(D / "gas_tests.csv", index=False); r.to_csv(D / "gas_treatment.csv", index=False)
print(f"window from {start}: flipped {len(flip)} negatives to positive in C039; removed treatment for {int(m.sum())} positives in C001")
