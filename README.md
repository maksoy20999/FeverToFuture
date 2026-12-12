# FeverToFuture: Strep A testing dashboard (Bronze)

One-page dashboard of Strep A tests, positive results and time to treatment, by community and region, built from the SToPPING ARF Hackathon synthetic dataset. All data is synthetic.

- `out/strep_a_bronze_dashboard.html`: the dashboard. Open it in any browser; it works offline.
- `scripts/build_dashboard.py` + `scripts/dashboard_template.html`: build the dashboard from the raw files.
- `scripts/verify.py`: independent recount of every headline number from the raw files.
- `CLAUDE.md`: data profile, metric definitions, urgency method and layout decisions.

## Rebuild

Copy the challenge CSVs and `gas_poct_hl7_messages.txt` into `data/` (they are not stored in this repository), then:

```
python3 -I scripts/build_dashboard.py data scripts/dashboard_template.html out/strep_a_bronze_dashboard.html
python3 -I scripts/verify.py data out/strep_a_bronze_dashboard.html    # must print RESULT: PASS
```

Needs Python 3 with pandas, numpy and scipy, and Node.js for `verify.py`.
