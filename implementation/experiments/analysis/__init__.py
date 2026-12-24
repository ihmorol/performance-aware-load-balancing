"""Week 6 analysis: from the main runs' raw files to per-condition ranges, H1 to H3, and the overhead table.

    python -m experiments.analysis --results ../results --config <file> [--stage main] [--out <dir>]

It follows "Analysis" in paper/revised-proposal.md: each metric per run, then
the median with min and max over the five runs of a condition. Two rules
differ clearly only when their five-run ranges don't overlap. Requests are
never pooled across runs, and nothing here claims significance.

The rules that turn the ranges into held, not held, or unclear for H1 to H3
are in hypotheses() and in notes/decisions.md. They were fixed before any
main run.
"""

from __future__ import annotations

import csv
import itertools
import json
import math
import statistics
from pathlib import Path

from experiments.orchestrate import SCENARIO_FOLDERS, stage_dir
from plb.summary import FAILURES, SIZE_CLASSES, read_samplers, summarize

RULES = ("rr", "wrr", "lur", "feedback")
RULE_NAMES = {"rr": "round-robin", "wrr": "weighted round-robin", "lur": "least unfinished requests",
              "feedback": "feedback"}
CLEAR, NO_CLEAR, UNKNOWN = "clear", "no clear difference", "unknown"
# The comparison rule is about five-run ranges. With fewer runs a range is narrower and a
# clear difference easier to claim, so such a pair is "unknown" instead.
RUNS_PER_CONDITION = 5


def select_runs(ledger_rows: list[dict], stage: str, first_attempts: bool = False) -> list[dict]:
    """The run that finished for each round and condition of a stage, leaving out thrown-out runs.

    Two finished runs of one round and condition raise ValueError: picking one
    would hide the other, so a person throws one out, with the reason.

    first_attempts is the check promised in notes/freeze-2026-12-23.md: it takes
    the first finished attempt instead, whether or not it was thrown out.
    """
    # By stage too: pilot and main runs share the ledger and the run id pattern.
    thrown_out = {(row["stage"], row["run_id"]) for row in ledger_rows if row["status"] == "thrown_out" and not first_attempts}
    chosen = {}
    for row in ledger_rows:
        if row["stage"] == stage and row["status"] == "finished" and (stage, row["run_id"]) not in thrown_out:
            key = (int(row["round"]), int(row["scenario"]), float(row["rate"]), row["rule"])
            if key in chosen and first_attempts:
                continue
            if key in chosen:
                raise ValueError(f"round {key[0]}, scenario {key[1]}, {key[2]:g} per s, {key[3]} has two finished "
                                 f"runs, {chosen[key]} and {row['run_id']}; throw one out with "
                                 "'orchestrate throw-out' and the reason")
            chosen[key] = row["run_id"]
    return [{"round": r, "scenario": s, "rule": rule, "rate": rate, "run_id": run_id}
            for (r, s, rate, rule), run_id in sorted(chosen.items())]


def not_kept(ledger_rows: list[dict], stage: str) -> list[str]:
    """Every attempt of a stage that the analysis leaves out, with why: failed, no end row, or thrown out."""
    attempts: dict[str, list[dict]] = {}
    for row in ledger_rows:
        if row["stage"] == stage:
            attempts.setdefault(row["run_id"], []).append(row)
    lines = []
    for run_id, rows in attempts.items():
        statuses = {row["status"] for row in rows}
        lines += [f"{run_id}: failed: {row['reason']}" for row in rows if row["status"] == "failed"]
        if not statuses & {"finished", "failed"}:
            lines.append(f"{run_id}: started, with no end row")
        lines += [f"{run_id}: thrown out: {row['reason']}" for row in rows if row["status"] == "thrown_out"]
    return lines


def _read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def worker_metrics(dispatched: list[dict]) -> dict:
    """How the rule split the work, and how fast worker 1 ran, from a run's dispatcher log without probes and warm-ups.

    Worker 1 never has a quota, so its median time for medium images shows whether the PC slowed the run.
    """
    sent = [row for row in dispatched if row["probe"] == "0" and row["warmup"] == "0" and row["chosen_worker"]]
    medium = [float(row["worker_processing_ms"]) for row in sent
              if row["chosen_worker"] == "w1" and row["size_class"] == "medium" and row["worker_processing_ms"]]
    return {"w2_share_percent": 100 * sum(row["chosen_worker"] == "w2" for row in sent) / len(sent) if sent else None,
            "w1_medium_processing_ms": statistics.median(medium) if medium else None}


def tie_repeat_percent(dispatched: list[dict], generated: list[dict]) -> float | None:
    """How often a request went to the same worker as the one before it, when both workers were equally busy.

    Round-robin and least unfinished requests alternate there, while the feedback rule follows its estimates.
    The dispatcher logs in completion order, so the generator's send times give the order.
    """
    sent_at = {row["request_id"]: float(row["actual_offset_s"]) for row in generated if row["actual_offset_s"]}
    sent = sorted((row for row in dispatched if row["request_id"] in sent_at and row["chosen_worker"]),
                  key=lambda row: sent_at[row["request_id"]])
    ties = [row["chosen_worker"] == before["chosen_worker"] for before, row in itertools.pairwise(sent)
            if row["unfinished_w1"] == row["unfinished_w2"] != "0"]
    return 100 * sum(ties) / len(ties) if ties else None


def run_metrics(folder: Path) -> dict:
    """One run's metrics, recomputed from its raw files with the same code that wrote summary.json."""
    run = json.loads((folder / "loadgen.json").read_text(encoding="utf-8"))
    metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    dispatched = _read_csv(folder / "dispatcher.csv")
    generated = _read_csv(folder / "generator.csv")
    s = summarize(generated, run, dispatched, metadata,
                  read_samplers(folder))
    steal_means = [machine["mean"] for machine in (s["steal"] or {}).values() if machine is not None]
    by_class = s["p95_by_class_ms"] or {}
    throttling = s["throttling"] or {}
    return {
        "mean_ms": s["mean_ms"], "p95_ms": s["p95_ms"], "p95_all_ms": s["p95_all_ms"],
        **{f"p95_{name}_ms": by_class.get(name) for name in SIZE_CLASSES},
        "throughput": s["throughput"], "offered_rate": s["offered_rate"],
        "achieved_rate": s["achieved_rate"], "rate_flag": s["rate_flag"],
        "max_send_lag_ms": s["max_send_lag_ms"], "lag_flag": s["lag_flag"],
        "max_mean_steal_percent": max(steal_means, default=None), "steal_flag": s["steal_flag"],
        **{f"failed_{name}": s["failures"][name] for name in FAILURES},
        "dispatcher_cpu_s": s["dispatcher_cpu_s"], "mean_select_ns": s["mean_select_ns"],
        "probe_count": s["probe_count"], **worker_metrics(dispatched),
        "tie_repeat_percent": tie_repeat_percent(dispatched, generated),
        "w2_nr_throttled": throttling.get("w2", {}).get("nr_throttled"),
        "commit": metadata["commit"], "config_hash": metadata["config_hash"],
        "stage": metadata["stage"], "backend": metadata["backend"],
    }


def load_runs(results: Path, stage: str, first_attempts: bool = False) -> tuple[list[dict], list[str]]:
    """Every chosen run with its metrics, and a note for each run whose files are missing."""
    runs, missing = [], []
    for run in select_runs(_read_csv(results / "ledger.csv"), stage, first_attempts):
        folder = stage_dir(results, stage) / SCENARIO_FOLDERS[run["scenario"]] / run["run_id"]
        try:
            runs.append({**run, **run_metrics(folder)})
        except FileNotFoundError as exc:
            missing.append(f"{run['run_id']}: {Path(exc.filename).name} is missing")
    return runs, missing


def provenance_problems(runs: list[dict], stage: str, config_hash: str) -> list[str]:
    """Why the runs may not be one comparable set: more than one commit or config hash, a
    config hash that isn't the given config's, or (main stage) a run made in another stage
    or not on the ssh backend. The main stage refuses to go on with any of these."""
    problems = []
    commits = sorted({run["commit"] for run in runs})
    if len(commits) > 1:
        problems.append(f"the runs come from {len(commits)} commits: {', '.join(c[:7] for c in commits)}")
    hashes = sorted({run["config_hash"] for run in runs})
    if len(hashes) > 1:
        problems.append(f"the runs come from {len(hashes)} config hashes: {', '.join(h[:12] for h in hashes)}")
    other = [h[:12] for h in hashes if h != config_hash]
    if other:
        problems.append(f"config hash {', '.join(other)} is not the hash of the given config, {config_hash[:12]}")
    if stage == "main":
        problems += [f"{run['run_id']} was not a main run on the ssh backend "
                     f"(stage {run['stage']}, backend {run['backend']})"
                     for run in runs if (run["stage"], run["backend"]) != ("main", "ssh")]
    return problems


def spread(values) -> dict:
    """Count, median, min, and max of the values that are known."""
    known = [v for v in values if v is not None]
    if not known:
        return {"n": 0, "median": None, "min": None, "max": None}
    return {"n": len(known), "median": statistics.median(known), "min": min(known), "max": max(known)}


METRICS = ("p95_all_ms", "p95_ms", "mean_ms", "p95_small_ms", "p95_medium_ms", "p95_large_ms", "throughput", "achieved_rate",
           "failed_rejected", "failed_expired", "failed_timeout", "failed_error", "dispatcher_cpu_s",
           "mean_select_ns", "probe_count", "w2_nr_throttled")


def _groups(runs: list[dict], rates: dict) -> dict:
    """{(scenario, rate, rule): runs} for every planned condition, with no runs too, and any other run's."""
    groups = {(s, rate, rule): [] for s, planned in rates.items() for rate in planned for rule in RULES}
    for run in runs:
        groups.setdefault((run["scenario"], run["rate"], run["rule"]), []).append(run)
    return dict(sorted(groups.items(), key=lambda item: (*item[0][:2], RULES.index(item[0][2]))))


def conditions(runs: list[dict], rates: dict) -> list[dict]:
    """One row per scenario, rate, and rule: the number of runs, then median, min, and max of each metric.

    rates holds the planned rates of each scenario, so a planned condition with no runs gets a row too.
    """
    rows = []
    for (scenario, rate, rule), group in _groups(runs, rates).items():
        row = {"scenario": scenario, "rate": rate, "rule": rule, "runs": len(group),
               "flagged": sum(bool(run["rate_flag"]) for run in group),
               "lag_flagged": sum(bool(run["lag_flag"]) for run in group)}
        for metric in METRICS:
            stats = spread(run[metric] for run in group)
            row.update({f"{metric}_median": stats["median"], f"{metric}_min": stats["min"],
                        f"{metric}_max": stats["max"]})
        rows.append(row)
    return rows


def compare(a, b) -> tuple[str, str | None]:
    """("clear", "a" or "b" for the lower one) when the ranges don't overlap, else no clear difference.

    "unknown" when either side has fewer than RUNS_PER_CONDITION runs with a value.
    """
    a, b = [v for v in a if v is not None], [v for v in b if v is not None]
    if len(a) < RUNS_PER_CONDITION or len(b) < RUNS_PER_CONDITION:
        return UNKNOWN, None
    if max(a) < min(b):
        return CLEAR, "a"
    if max(b) < min(a):
        return CLEAR, "b"
    return NO_CLEAR, None


def p95_table(runs: list[dict]) -> dict:
    """{(scenario, rate, rule): [p95 of each run]}, the p95 over all measured requests.

    A failed request counts as slower than any success there, so a rule that
    rejects requests quickly can't look faster than one that serves them slowly.
    """
    table: dict = {}
    for run in runs:
        table.setdefault((run["scenario"], run["rate"], run["rule"]), []).append(run["p95_all_ms"])
    return table


def comparisons(table: dict, rates: dict) -> list[dict]:
    """Every pair of rules at every planned scenario and rate, and at any other that has runs."""
    rows = []
    for scenario, rate in sorted({(s, r) for s, r, _ in table} | {(s, r) for s, planned in rates.items() for r in planned}):
        for a, b in itertools.combinations(RULES, 2):
            result, lower = compare(table.get((scenario, rate, a), []), table.get((scenario, rate, b), []))
            rows.append({"scenario": scenario, "rate": rate, "rule_a": a, "rule_b": b, "result": result,
                         "lower": {"a": a, "b": b}.get(lower, "")})
    return rows


def _gap(gap: float) -> str:
    # Infinite (or not a number) when a median p95 has over 5% failed.
    return f"{gap:.1f} ms" if math.isfinite(gap) else "not finite, as a median p95 has over 5% failed"


def _median(values) -> float | None:
    return spread(values)["median"]


def hypotheses(table: dict, rates: dict) -> list[dict]:
    """H1 to H3 from paper/revised-proposal.md, each held, not held, or unclear, with the reason.

    rates holds the planned rates of each scenario, from the config the runs
    used, so a planned rate with no runs is a condition with 0 runs and never
    moves the highest or lightest rate. In order: a hypothesis is not held when
    a pair in which both rules have RUNS_PER_CONDITION runs contradicts it;
    otherwise unclear when any condition it needs has fewer; otherwise:

    H1: in scenarios 1 and 2, feedback and least unfinished requests show no clear
        difference. Not held when they differ clearly at any rate; held otherwise.
    H2: in scenario 3, feedback and weighted round-robin have lower p95 than
        round-robin and least unfinished requests, with a larger gap at the highest
        rate. Not held when a pair at the highest rate differs clearly the other
        way. It needs all four rules at the highest and the lowest rate, because
        the gap (lower of the rr and lur medians minus the higher of the feedback
        and wrr medians) uses both. Then not held when no pair differs clearly at
        the highest rate; held when all four pairs differ clearly in its direction
        and the gap is larger than at the lowest rate; unclear otherwise.
    H3: at the lightest rate of each scenario, no pair of rules differs clearly.
        Not held when a pair does; held otherwise.
    """
    get = lambda s, r, rule: table.get((s, r, rule), [])
    short_of = lambda s, r, rule: sum(v is not None for v in get(s, r, rule)) < RUNS_PER_CONDITION
    n = RUNS_PER_CONDITION
    verdicts = []

    results = [(s, r, compare(get(s, r, "feedback"), get(s, r, "lur"))) for s in (1, 2) for r in sorted(rates[s])]
    clear = [f"scenario {s} at {r:g} per s" for s, r, (result, _) in results if result == CLEAR]
    unknown = [f"scenario {s} at {r:g} per s" for s, r, (result, _) in results if result == UNKNOWN]
    if clear:
        verdicts.append({"hypothesis": "H1", "verdict": "not held", "detail": "clear difference in " + ", ".join(clear)})
    elif unknown or not results:
        verdicts.append({"hypothesis": "H1", "verdict": "unclear", "detail": f"fewer than {n} runs for " + (", ".join(unknown) or "scenarios 1 and 2")})
    else:
        verdicts.append({"hypothesis": "H1", "verdict": "held",
                         "detail": f"no clear difference in all {len(results)} conditions of scenarios 1 and 2"})

    if not rates[3]:
        verdicts.append({"hypothesis": "H2", "verdict": "unclear", "detail": "no planned scenario 3 rates"})
    else:
        top, low = max(rates[3]), min(rates[3])
        pairs = [(good, bad, compare(get(3, top, good), get(3, top, bad)))
                 for good in ("feedback", "wrr") for bad in ("rr", "lur")]
        right = [f"{g} < {b}" for g, b, (result, lower) in pairs if result == CLEAR and lower == "a"]
        wrong = [f"{g} > {b}" for g, b, (result, lower) in pairs if result == CLEAR and lower == "b"]

        def gap(rate):
            medians = {rule: _median(get(3, rate, rule)) for rule in RULES}
            if None in medians.values():
                return None
            return min(medians["rr"], medians["lur"]) - max(medians["feedback"], medians["wrr"])

        gap_top, gap_low = gap(top), gap(low)
        numbers = f"at {top:g} per s: clear {', '.join(right) or 'none'}" + (
            f"; gap {_gap(gap_top)} at {top:g} per s, {_gap(gap_low)} at {low:g} per s"
            if gap_top is not None and gap_low is not None else "")
        short = [f"{rule} at {rate:g} per s" for rate in sorted({top, low}, reverse=True) for rule in RULES
                 if short_of(3, rate, rule)]
        if wrong:
            verdict = "not held"
            numbers += f"; clearly the other way: {', '.join(wrong)}"
        elif short:
            verdict = "unclear"
            numbers += f"; fewer than {n} runs for {', '.join(short)}"
        elif not right:
            verdict = "not held"
            numbers += "; no pair differs clearly"
        elif len(right) == 4 and gap_top is not None and gap_low is not None and gap_top > gap_low:
            verdict = "held"
        else:
            verdict = "unclear"
        verdicts.append({"hypothesis": "H2", "verdict": verdict, "detail": numbers})

    clear, unknown = [], []
    for s in (1, 2, 3):
        if not rates[s]:
            unknown.append(f"scenario {s}")
            continue
        lightest = min(rates[s])
        where = f"scenario {s} at {lightest:g} per s"
        unknown += [f"{rule} in {where}" for rule in RULES if short_of(s, lightest, rule)]
        for a, b in itertools.combinations(RULES, 2):
            result, lower = compare(get(s, lightest, a), get(s, lightest, b))
            if result == CLEAR:
                clear.append(f"{a if lower == 'a' else b} below {b if lower == 'a' else a} in {where}")
    if clear:
        verdicts.append({"hypothesis": "H3", "verdict": "not held", "detail": "; ".join(clear)})
    elif unknown:
        verdicts.append({"hypothesis": "H3", "verdict": "unclear", "detail": f"fewer than {n} runs for " + ", ".join(unknown)})
    else:
        verdicts.append({"hypothesis": "H3", "verdict": "held",
                         "detail": "no pair of rules differs clearly at the lightest rate of any scenario"})
    return verdicts


def paired(runs: list[dict]) -> list[dict]:
    """In how many rounds each rule had the lower p95 over all requests, for every pair of rules.

    All rules of a round get the same requests at the same times, so this
    compares like with like. It was added after the main runs were seen, so it
    is a reading aid next to the planned range rule and decides no verdict.
    """
    p95 = {(run["scenario"], run["rate"], run["round"], run["rule"]): run["p95_all_ms"] for run in runs}
    rows = []
    for scenario, rate in sorted({key[:2] for key in p95}):
        for a, b in itertools.combinations(RULES, 2):
            both = [(p95[scenario, rate, r, a], p95[scenario, rate, r, b]) for r in sorted({key[2] for key in p95})
                    if None not in (p95.get((scenario, rate, r, a)), p95.get((scenario, rate, r, b)))]
            rows.append({"scenario": scenario, "rate": rate, "rule_a": a, "rule_b": b, "rounds": len(both),
                         "a_lower": sum(x < y for x, y in both), "b_lower": sum(y < x for x, y in both)})
    return rows


def overhead(runs: list[dict]) -> list[dict]:
    """Per scenario and rule: dispatcher CPU seconds, mean select time, and probe count over all its runs."""
    rows = []
    key = lambda run: (run["scenario"], RULES.index(run["rule"]))
    for (scenario, _), group in itertools.groupby(sorted(runs, key=key), key=key):
        group = list(group)
        row = {"scenario": scenario, "rule": group[0]["rule"], "runs": len(group)}
        for metric in ("dispatcher_cpu_s", "mean_select_ns", "probe_count"):
            stats = spread(run[metric] for run in group)
            row.update({f"{metric}_median": stats["median"], f"{metric}_min": stats["min"], f"{metric}_max": stats["max"]})
        rows.append(row)
    return rows
