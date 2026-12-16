"""Per-run summary: response times from the generator log, plus dispatcher fields.

The rules follow "Per-run summary" in implementation/spec.md. The summary
reads generator.csv and loadgen.json from the run folder, and dispatcher.csv
and metadata.json when they are there, and writes summary.json next to them.

    python -m plb.summary --run-dir local/run-manual
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

from plb import protocol
from plb.images import SIZE_CLASSES

FAILURES = (protocol.REJECTED, protocol.EXPIRED, protocol.TIMEOUT, protocol.ERROR)


def nearest_rank(values: list[float], q: float) -> float | None:
    """The value at position ceil(q * n) after sorting, counting from 1."""
    if not values:
        return None
    return sorted(values)[math.ceil(q * len(values)) - 1]


def summarize(rows: list[dict], run: dict, dispatcher_rows: list[dict] | None = None,
              metadata: dict | None = None, samplers: dict[str, list[dict]] | None = None) -> dict:
    """Summarize one run's generator log rows. run holds the loadgen.json values.

    Response times come only from the generator rows. The dispatcher rows and
    the run metadata add the dispatcher fields. Both are None for a run sent
    straight to a worker, and those fields are then None too. samplers holds
    the rows of each machine's sampler file (see read_samplers), for CPU steal.
    """
    window_start = run["dropped_window_s"]
    length_s = run["length_s"]
    window_s = length_s - window_start
    if window_s <= 0:
        raise ValueError(f"dropped window {window_start} s leaves nothing of the {length_s} s run to measure")
    measured = [r for r in rows if float(r["planned_offset_s"]) >= window_start]
    successes = [r for r in measured if r["outcome"] == protocol.SUCCESS]
    times = [float(r["response_ms"]) for r in successes]

    by_class = None
    # Scenario 1 uses only the medium class, so a per-class p95 says nothing new.
    if run["scenario"] != 1:
        by_class = {
            size_class: nearest_rank([float(r["response_ms"]) for r in successes
                                      if r["size_class"] == size_class], 0.95)
            for size_class in SIZE_CLASSES
        }

    # The flag compares with what the schedule planned for the window, not with the
    # offered rate, so Poisson noise never sets it. An empty window is flagged too.
    planned_rate = len(measured) / window_s
    achieved_rate = sum(window_start <= float(r["actual_offset_s"]) < length_s for r in rows) / window_s
    rate_flag = (planned_rate == 0
                 or abs(achieved_rate - planned_rate) / planned_rate > run["achieved_rate_tolerance"])
    lags = [float(r["send_lag_ms"]) for r in measured]
    max_lag = max(lags) if lags else None
    # The rate flag can't see a stall in the middle of a run that still sends
    # everything inside the window; the largest send lag can.
    lag_limit = run.get("max_send_lag_ms")
    lag_flag = None if lag_limit is None or max_lag is None else max_lag > lag_limit

    mean_select_ns = probe_count = None
    if dispatcher_rows is not None:
        probe_count = sum(d["probe"] == "1" for d in dispatcher_rows)
        # Warm-up requests and probes have no select time and no generator row.
        measured_ids = {r["request_id"] for r in measured}
        select_ns = [int(d["select_ns"]) for d in dispatcher_rows
                     if d["warmup"] == "0" and d["probe"] == "0" and d["request_id"] in measured_ids]
        mean_select_ns = sum(select_ns) / len(select_ns) if select_ns else None

    dispatcher_cpu_s = throttling = None
    if metadata is not None:
        cpu = metadata["dispatcher_cpu_s"]
        dispatcher_cpu_s = cpu["end"] - cpu["start"]
        # cpu_stat is "unsupported" on the local backend, which reads no cgroups.
        cpu_stat = metadata.get("cpu_stat")
        if isinstance(cpu_stat, dict):
            throttling = {
                worker: {name: counts["after"][name] - counts["before"][name] for name in counts["before"]}
                for worker, counts in cpu_stat.items()
            }

    # Steal is CPU time the cloud host gave to other tenants. Linux reports it;
    # elsewhere the column is empty and the machine's steal is None.
    steal = None
    if samplers:
        steal = {}
        for name, sample_rows in samplers.items():
            values = [float(r["cpu_steal_percent"]) for r in sample_rows if r["cpu_steal_percent"] != ""]
            steal[name] = {"mean": sum(values) / len(values), "max": max(values)} if values else None
    means = [s["mean"] for s in (steal or {}).values() if s is not None]
    steal_limit = (metadata or {}).get("steal_flag_percent")
    steal_flag = None if steal_limit is None or not means else max(means) > steal_limit

    return {
        "run_id": run["run_id"],
        "rule": run["rule"],
        "scenario": run["scenario"],
        "round": run["round"],
        "measured": len(measured),
        "successes": len(successes),
        "mean_ms": sum(times) / len(times) if times else None,
        "p95_ms": nearest_rank(times, 0.95),
        # Every failed request counts as slower than any success, so a rule can't lower
        # this p95 by failing requests. It is infinite when more than 5% failed.
        "p95_all_ms": nearest_rank([float(r["response_ms"]) if r["outcome"] == protocol.SUCCESS else math.inf
                                    for r in measured], 0.95),
        "p95_by_class_ms": by_class,
        "throughput": len(successes) / window_s,
        "offered_rate": run["rate"],
        "failures": {outcome: sum(r["outcome"] == outcome for r in measured) for outcome in FAILURES},
        "planned_rate": planned_rate,
        "achieved_rate": achieved_rate,
        "rate_flag": rate_flag,
        "max_send_lag_ms": max_lag,
        "lag_flag": lag_flag,
        "mean_select_ns": mean_select_ns,
        "probe_count": probe_count,
        "dispatcher_cpu_s": dispatcher_cpu_s,
        "throttling": throttling,
        "steal": steal,
        "steal_flag": steal_flag,
    }


def summarize_run_dir(run_dir: str | Path) -> Path:
    """Write summary.json in run_dir and return its path."""
    run_dir = Path(run_dir)
    rows = _read_csv(run_dir / "generator.csv")
    run = json.loads((run_dir / "loadgen.json").read_text(encoding="utf-8"))
    # A run sent straight to a worker has no dispatcher log and no metadata.
    dispatcher_path, metadata_path = run_dir / "dispatcher.csv", run_dir / "metadata.json"
    dispatcher_rows = _read_csv(dispatcher_path) if dispatcher_path.exists() else None
    metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else None
    path = run_dir / "summary.json"
    path.write_text(json.dumps(summarize(rows, run, dispatcher_rows, metadata, read_samplers(run_dir)), indent=2) + "\n",
                    encoding="utf-8")
    return path


def read_samplers(run_dir: str | Path) -> dict[str, list[dict]]:
    """The rows of every sampler-<name>.csv in a run folder, by machine name."""
    return {path.stem.removeprefix("sampler-"): _read_csv(path) for path in sorted(Path(run_dir).glob("sampler-*.csv"))}


def _read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Summarize one run's logs.")
    parser.add_argument("--run-dir", required=True, help="run folder with generator.csv and loadgen.json")
    args = parser.parse_args(argv)
    print(summarize_run_dir(args.run_dir))


if __name__ == "__main__":
    main()
