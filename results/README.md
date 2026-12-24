# Results

Measurements from the three scenarios land here, one folder per scenario:

- `scenario-1-uniform/`
- `scenario-2-mixed/`
- `scenario-3-degraded-worker/`

Each folder holds the raw output (CSV or logs, exactly as produced) and a short summary (mean, p95, throughput, failures, resource use). The summary states how each number was computed. If a run is thrown out, say why in that folder's notes. Keep failed runs; they are data too.

Per `implementation/spec.md`, main runs go one folder per run inside these scenario folders. Pilot, calibration, and dry-run data get their own folders next to them, and the run ledger is one CSV in this folder.

The pilot ran on the team PC testbed on 2026-12-17. Its data are in `pilot/`, the step logs in `pilot/step-logs-2026-12-17/`, and the report, with the folders that were thrown out and why, in `notes/pilot-2026-12-17.md`. `ledger.csv` also holds the hardware check runs of 2026-12-16. Laptop runs go to `implementation/local/results`, never here.

## Main runs

Both folders were measured on 2026-12-23 and 2026-12-24 with commit `cfd331c` and `implementation/config/main.toml`. Each has its own `ledger.csv`, one folder per run inside the scenario folders, and `analysis/` with the tables, the figures, and `report.md`.

- `main/` holds the planned 180 runs and is the main result. It also keeps 18 thrown-out runs and 3 that were cut off. `analysis-first-attempts/` is the check with the first attempts of thrown-out runs.
- `main-quiet/` is a copy of `main/` in which 62 runs are marked as thrown out and replaced by repeats made on a quiet PC (attempt numbers one higher). The other 118 runs are the same files as in `main/`.

Verdicts, from the two `analysis/report.md` files:

| Expectation | `main/` | `main-quiet/` |
|---|---|---|
| H1, feedback and least unfinished requests alike with equal workers | held | not held |
| H2, feedback and weighted round-robin ahead with one slowed worker | unclear | unclear |
| H3, all rules alike at the lightest rate | not held | not held |

Why runs were thrown out or repeated is in `notes/freeze-2026-12-23.md`. The repeat was decided after the results of `main/` had been seen. Time stamps in the data are probably local time (UTC+6), although they are marked as UTC.
