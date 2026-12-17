# Results

Measurements from the three scenarios land here, one folder per scenario:

- `scenario-1-uniform/`
- `scenario-2-mixed/`
- `scenario-3-degraded-worker/`

Each folder holds the raw output (CSV or logs, exactly as produced) and a short summary (mean, p95, throughput, failures, resource use). The summary states how each number was computed. If a run is thrown out, say why in that folder's notes. Keep failed runs; they are data too.

Per `implementation/spec.md`, main runs go one folder per run inside these scenario folders. Pilot, calibration, and dry-run data get their own folders next to them, and the run ledger is one CSV in this folder.

The pilot ran on the team PC testbed on 2026-12-17. Its data are in `pilot/`, the step logs in `pilot/step-logs-2026-12-17/`, and the report, with the folders that were thrown out and why, in `notes/pilot-2026-12-17.md`. `ledger.csv` also holds the hardware check runs of 2026-12-16. No main runs exist yet. Laptop runs go to `implementation/local/results`, never here.
