# CLAUDE.md

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.

---

# Project: Strep A early-warning dashboard (SToPPING ARF Hackathon)

## Problem
- Strep A (group A streptococcus) causes sore throats and skin sores. Untreated, repeated infections can lead to acute rheumatic fever (ARF) and then rheumatic heart disease (RHD), a lifelong heart condition.
- In Australia, RHD falls hardest on Aboriginal and Torres Strait Islander people, especially in remote communities.
- Point-of-care (POC) tests give a Strep A result in minutes instead of days. That creates new data: who is tested, where, how often, and what is found. Used well, it is an early warning, long before ARF shows up in notifications.
- Task: take a synthetic dataset from a fictional Strep A trial, linked to an ARF/RHD register, and make it easier for a health service to **see, trust and act on**.

## Data
- Source: CSV files from the challenge GitHub repo, downloaded locally. Repo URL: TBD. Column meanings: `data_dictionary.csv`; HL7 layout: `README_POCT_HL7.md`.
- Trial data, 2023–2025: clinic visits, tests, treatment, and the POC analyser's own result messages. Rolled out community by community (staggered start dates).
- Linked ARF/RHD register, 2010–2025.
- All data is synthetic and fictional. Still treat data-quality problems as real: they are part of "trust".

### Bronze tables (verified by script, 2026-12-12)
| File | Rows | Grain / key |
|---|---|---|
| `gas_visits.csv` | 12,567 | one clinic presentation; `visit_id`; `community_id` = where tested |
| `gas_tests.csv` | 11,509 | one test per eligible visit (1:1 on `visit_id`); `test_type` PoCT 5,922 / Laboratory culture 5,587 |
| `gas_treatment.csv` | 11,509 | one row per tested visit; `days_to_treatment` blank = no treatment |
| `gas_poct_runs.csv` | 6,200 | one analyser run; 5,922 first runs + 278 repeats |
| `gas_poct_hl7_messages.txt` | 6,239 messages | same runs as HL7; 39 messages duplicated (see below) |
| `communities.csv` | 59 | 43 in trial; 38 with `poct_start_date`, 5 trial communities lab-only (C003, C011, C012, C013, C034) |
| `regions.csv` | 20 | `health_region`, `jurisdiction`; tests occur in 12 regions |
- Register tables (`patients`, `arf_episodes`, `rhd_diagnoses`, `echocardiograms`, `prophylaxis_doses`, `adherence_summary`, `surgery`, `monthly_counts`, `population`, `initiatives`): not used for Bronze.

### Verified facts
- Every eligible visit has exactly one test; ineligible visits (1,058) have none. Every test has one treatment row.
- PoCT results in `gas_tests` match the analyser runs exactly (5,922/5,922 first runs, 278/278 repeats). Every failed first run (Invalid 129, Indeterminate 84, Aborted 65) was repeated; 30 repeats were Invalid again → 30 unresolved tests.
- HL7 file reconciles with `gas_poct_runs.csv` on every field checked (result, sample, device, MAC, Ct to 2 dp, analysis time) once duplicates are removed: 39 message IDs appear twice, back to back, byte-identical (retransmissions). De-duplicate on MSH-10.
- One analyser per clinic (device ↔ clinic 1:1). No PoCT test before a community's start date.
- `sample_collection_date` = `visit_date` for all tests. `treatment_date − visit_date` = `days_to_treatment` for all 5,356 treated. Treatment has a date only, no time.
- CSV dates are clinic local; 691 PoCT runs fall on a different UTC date. Group by local date.
- Turnaround: PoCT median 0.7 h (0.4–1.5); lab culture median 84 h (48–120).
- PoCT recorded `result_turnaround_hours` disagrees with analyser timestamps (collection→message) by −0.5 to +0.8 h; correlation 0.27. Both agree PoCT is under ~1.5 h.
- Bluebush Ridge (PoCT since 2023-09): 4 visits Mar–Apr 2025 marked `poct_available = No` (3 sent to lab), inside a 64-day gap with no analyser runs — likely analyser downtime.
- Last month is partial: visits end 2025-12-15.
- Volume is seasonal (peaks Jan–Apr, low Jun–Sep). Positivity is not clearly seasonal (monthly 36–49%).
- Overall positivity 4,885 / 11,479 resolved = 42.6% (PoCT 42.8%, lab 42.3%).
- Positives treated same day: PoCT ~65–70% per quarter, lab ~25–40% (lab same-day = treated before result). No treatment recorded: PoCT 187 / 2,524 (7.4%), lab 316 / 2,361 (13.4%).
- Positives with no treatment recorded: 503. Negatives that were treated: 962 (adjacent finding, not Bronze scope).
- Tests per community-month: median 6 (10th pct 2). Region-month: median 21. Community-quarter: median 18.

## Tiers
- **Bronze (current):** a clear chart or one-page dashboard of Strep A tests, positivity and time to treatment over time, by community or region, with a plain-English read-out a clinic manager could use.
- Silver / Gold: not yet provided. Do not build ahead of them.

## Bronze acceptance criteria
1. Shows, over time and by community or region: test volume, positivity, time from result to treatment.
2. Plain-English read-out for a clinic manager: what changed, where, and what to look at. Read-out text is generated from the computed values, never hand-typed figures.
3. Every number on the dashboard is reproducible by one script from the raw CSVs. No hardcoded values, lookup tables or per-community special cases.
4. Metric definitions (numerator, denominator, inclusions, exclusions) are written down and shown on the dashboard.
5. Data-quality counts are shown, not hidden: rows excluded and why, unparsed analyser messages, positives with no recorded treatment, linkage failures.
6. Verified by an independent recount of the headline figures from the raw CSVs before delivery.

## Metric definitions (as built, 2026-12-12)
- **Test:** one row in `gas_tests` (= one tested visit). Repeat runs are not extra tests. Both PoCT and lab culture count, split by type.
- **Final result:** `result_2_if_repeat` if present, else `result_1`. Detected / Not detected / Unresolved.
- **Positivity:** Detected ÷ (Detected + Not detected). Unresolved shown as its own count. Wilson 95% interval.
- **Treated same day:** positives with `days_to_treatment` = 0 ÷ positives (date resolution only). **No treatment recorded:** positives with blank `days_to_treatment`; never dropped or imputed.
- **Time to result:** median recorded `result_turnaround_hours` by test type. Analyser-clock mismatch reported in data quality.
- **Rollout:** PoCT go-live marked when one community is selected. Lab testing before go-live is real data.
- **Time step:** month or quarter, user's choice; last period marked partial (data ends 2025-12-15).
- **Geography:** `gas_visits.community_id` (where tested) → `communities.region_id` → `regions.health_region`. Only the 43 trial communities / 12 regions.
- **Dates:** clinic local dates from the CSVs; HL7/run UTC times converted per jurisdiction.
- **Age:** age at visit from `gas_participants.date_of_birth`, bands from `age_bands.csv`.

## Urgency (as built)
- Window: last 91 days to the data end ("last 13 weeks"). Compared with the 365 days before it; test volume compared with the same 91 days a year earlier (volume is seasonal).
- Five checks per community: volume down, positivity up, same-day treatment down, untreated share up (Beta posteriors, Jeffreys prior), analyser silence (Poisson tail at the clinic's own run rate over the last 365 days or since go-live).
- **Watch:** per-check p ≤ 0.05 (p = 1 − posterior, or the Poisson tail). **Act now:** Benjamini–Hochberg q ≤ 0.05 across all checks on all 43 communities at once. ALPHA = 0.05 is the only threshold.
- Why: without correction, the first version flagged 30/43 communities (9 "Act now") when ~10 of 208 checks cross 5% by chance alone.
- Result on real data: 0 Act now, 9 Watch, 34 On track. No community-level change is distinguishable from chance after correction.
- Sensitivity limit: at the median community (19 resolved tests in 13 weeks), positivity must rise from ~43% to ~63% for Watch and ~89% for Act now. Community view catches treatment/follow-up failures; use region/all view for positivity early warning.
- Planted test: 22 untreated positives at Boab Hill → Act now (caught). 6 flipped negatives at small Pandanus Flat → Watch only (below the limit above).

## Age baselines (verified)
- Positivity flat across age bands (41–44%, all 95% intervals overlap).
- Tests per 1,000 Indigenous people a year, trial regions, 2023-01-01 to 2025-12-15: 0–4 22.2, 5–14 26.1, 15–24 10.8, 25–34 6.1, 35–44 7.0, 45+ 3.0. Valid denominator: every community in the 12 trial regions is in the trial, and community populations sum to the region's Indigenous population (±3).
- ARF per 100,000 Indigenous person-years, 2010–2022, trial regions: 0–4 24, 5–14 290, 15–24 212, 25–34 167, 35–44 117, 45+ 35. Gap: 15–24 has high ARF but ~11 tests/1,000 vs 26 at 5–14.
- Symptoms: skin sores 48% vs 31% without; impetigo 49% vs pharyngitis 30%; sore throat 34%; fever, swelling, lethargy no different from average.

## Dashboard layout (v3, 2026-12-12)
- Goal: non-technical readers see one topic at a time. v1 (long scrolling page) and v2 (panel grid with show/hide buttons) were both rejected as showing too much at once.
- Left menu, one page per topic: Overview | Testing, Positive results, Treatment, Follow-up | Communities, Symptoms, Age groups | Data table, About the numbers. Pages are `#hash` routes. On narrow screens the menu becomes a scrolling row at the top.
- Always visible: place name, Region / Community filters ("More filters" hides test type, age group, presentation, time step), and one status line that sums up everything.
- Each topic page: one big number, a plain-English summary, one chart sized to fit the screen. Overview: five cards (same number + summary), each linking to its page.
- Page summaries use general words only ("no real change", "this may be a real rise"), generated from the same checks as before. Percent-sure figures appear only in the Communities list; ranges only in hover text, the Data table and About.
- Colour: blue for the main series; orange only where point-of-care and lab culture are compared; red/amber/green only on status chips.
- The calc script block (`CALC_START`…`CALC_END`) is unchanged from v1; `verify.py` still checks it.

## Build and verify
```
python3 -I scripts/build_dashboard.py data scripts/dashboard_template.html out/strep_a_bronze_dashboard.html
python3 -I scripts/verify.py data out/strep_a_bronze_dashboard.html      # must print RESULT: PASS
python3 -I scripts/plant.py <copy_of_data>                               # planted-change test (edits the copy in place)
node scripts/urgency_audit.js out/strep_a_bronze_dashboard.html          # urgency per community
node scripts/sensitivity.js out/strep_a_bronze_dashboard.html            # detectable positivity jump
```
- `build_dashboard.py` stops with "DATA CHECK FAILED" if any assumption above breaks.
- `verify.py` recomputes everything from the CSVs with pandas/scipy (exact integrals) and compares with the page's own calc code run in Node: all counts exact; probabilities within 0.005 (grid integration in the page).
- The page is self-contained and works offline (Google Fonts optional, falls back to system fonts).

## Working rules for this project
- Profile the data before designing anything; record findings in this file.
- One step at a time; verify each step against the raw CSVs before the next.
- Report failures, gaps and null results first and plainly.
