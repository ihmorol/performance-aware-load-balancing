"""python -m experiments.analysis --results ../results --config <config the runs used> [--stage main] [--out <dir>] [--first-attempts] [--compare-with <results>]

Writes runs.csv, conditions.csv, comparisons.csv, paired.csv, overhead.csv, the figures,
and report.md into --out (default: <results>/analysis). Reads only the ledger
and each run's raw files.
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
import time
from pathlib import Path

from experiments.analysis import (CLEAR, RULE_NAMES, RUNS_PER_CONDITION, comparisons, conditions, hypotheses,
                                  load_runs, not_kept, overhead, p95_table, paired, provenance_problems)
from experiments.analysis import plots
from experiments.orchestrate import IMPLEMENTATION, read_ledger
from plb.config import ConfigError, config_hash, git_commit, load_config


def write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def ms(value) -> str:
    if value is None:
        return "none"
    # p95 over all requests is infinite when more than 5% of them failed.
    return "over 5% failed" if value == math.inf else f"{value:.1f}"


def report(stage: str, results: Path, runs: list[dict], missing: list[str], condition_rows: list[dict],
           comparison_rows: list[dict], verdicts: list[dict], overhead_rows: list[dict], figures: list[str],
           dropped: list[str], warnings: list[str] = ()) -> str:
    commits = sorted({run["commit"] for run in runs})
    flagged = [run["run_id"] for run in runs if run["rate_flag"]]
    lagged = [run["run_id"] for run in runs if run["lag_flag"]]
    stolen = [run["run_id"] for run in runs if run["steal_flag"]]
    short = [row for row in condition_rows if row["runs"] < RUNS_PER_CONDITION]
    lines = [f"# Analysis of the {stage} runs", "",
             f"Generated {time.strftime('%Y-%m-%d %H:%M')} from `{results}` by commit "
             f"{git_commit(IMPLEMENTATION)[:7]}. {len(runs)} runs in {len(condition_rows)} conditions."]
    if stage != "main":
        lines.append("These are not main runs, so nothing here is a result for the paper.")
    lines += ["", "## Runs", "",
              f"- Runs came from {len(commits)} commit(s): {', '.join(c[:7] for c in commits)}."
              + (" More than one commit means the code changed between runs; check before using them." if len(commits) > 1 else ""),
              *(f"- Warning: {warning}." for warning in warnings),
              f"- Conditions with fewer than {RUNS_PER_CONDITION} runs: {len(short)}"
              + (" (" + "; ".join(f"scenario {r['scenario']}, {r['rate']:g} per s, {r['rule']}: {r['runs']}" for r in short) + ")" if short else "") + ".",
              f"- Runs flagged for missing their planned rate (kept, as the plan says): {len(flagged)}"
              + (" (" + ", ".join(flagged) + ")" if flagged else "") + ".",
              f"- Runs flagged for a send lag above run.max_send_lag_ms (kept, as the plan says): {len(lagged)}"
              + (" (" + ", ".join(lagged) + ")" if lagged else "") + ".",
              f"- Runs flagged for CPU steal above monitoring.steal_flag_percent (kept): {len(stolen)}"
              + (" (" + ", ".join(stolen) + ")" if stolen else "") + ".",
              f"- Runs left out because files are missing: {len(missing)}" + (" (" + "; ".join(missing) + ")" if missing else "") + ".",
              f"- Attempts not kept (failed, cut off with no end row, or thrown out): {len(dropped)}"
              + ("." if not dropped else ":"),
              *(f"  - {line}" for line in dropped),
              "", "## Expected pattern", "",
              "Rules for each verdict are in `experiments/analysis/__init__.py` (`hypotheses`) and `notes/decisions.md`.", "",
              "| Hypothesis | Verdict | Numbers |", "|---|---|---|"]
    lines += [f"| {v['hypothesis']} | {v['verdict']} | {v['detail']} |" for v in verdicts]
    lines += ["", "## p95 response time per condition", "",
              "Median of the runs, with min and max, in ms. \"All requests\" is the p95 the comparisons and "
              "verdicts use; \"successes\" covers successful requests only.", "",
              "| Scenario | Rate per s | Rule | Runs | p95 all requests | p95 successes |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['scenario']} | {r['rate']:g} | {RULE_NAMES[r['rule']]} | {r['runs']} | "
              + " | ".join(f"{ms(r[f'{m}_median'])} ({ms(r[f'{m}_min'])} to {ms(r[f'{m}_max'])})"
                           for m in ("p95_all_ms", "p95_ms")) + " |" for r in condition_rows]
    clear = [r for r in comparison_rows if r["result"] == CLEAR]
    lines += ["", "## Clear differences", "",
              "A difference is clear only when the two rules' p95 ranges don't overlap. Every pair not listed here "
              "shows no clear difference under these conditions; `comparisons.csv` has all of them.", ""]
    lines += [f"- Scenario {r['scenario']}, {r['rate']:g} per s: {RULE_NAMES[r['lower']]} below "
              f"{RULE_NAMES[r['rule_b'] if r['lower'] == r['rule_a'] else r['rule_a']]}" for r in clear] or ["- None."]
    lines += ["", "## Overhead", "",
              "Median over all runs of each scenario and rule, with min and max.", "",
              "| Scenario | Rule | Runs | Dispatcher CPU s | Mean select time ns | Probes |", "|---|---|---|---|---|---|"]
    for r in overhead_rows:
        cells = [f"{ms(r[f'{m}_median'])} ({ms(r[f'{m}_min'])} to {ms(r[f'{m}_max'])})"
                 for m in ("dispatcher_cpu_s", "mean_select_ns", "probe_count")]
        lines.append(f"| {r['scenario']} | {RULE_NAMES[r['rule']]} | {r['runs']} | " + " | ".join(cells) + " |")
    lines += ["", "## Figures", "", "p95-every-run.png, when it is here, shows the p95 the verdicts use. The others show p95 over successful requests only.",
              ""] + [f"![{name}]({name})" for name in figures]
    lines += ["", "## Method", "",
              "Each metric is computed per run from the generator, dispatcher, and metadata files, over requests "
              "planned after the dropped window. p95 is the nearest rank. The comparisons and H1 to H3 use the p95 "
              "over all measured requests, where every rejected, expired, timed-out, or failed request counts as "
              "slower than any success, so a rule can't look faster by failing requests; it reads \"over 5% failed\" "
              "when more than 5% of a run's requests failed. The successes-only p95 and the p95 per size class are "
              "shown next to it. Requests are never pooled across runs, and no statistical test is claimed."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Analyse the runs of one stage.")
    parser.add_argument("--results", default="../results", help="results folder, relative to implementation/")
    parser.add_argument("--stage", default="main", choices=("main", "pilot"))
    parser.add_argument("--config", required=True, help="the config TOML file the runs used")
    parser.add_argument("--out", help="output folder; <results>/analysis by default")
    parser.add_argument("--first-attempts", action="store_true",
                        help="a check, not the result: use each run's first finished attempt, even if it was thrown out")
    parser.add_argument("--compare-with", help="results folder of the planned analysis, relative to implementation/; "
                                               "adds a figure of every run of both")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config, check_git=False)
    except ConfigError as exc:
        parser.error(str(exc))
    # The planned rates, so a rate with no runs counts as conditions with 0 runs.
    rates = {s: getattr(config.rates, f"scenario{s}") for s in (1, 2, 3)}
    unset = [f"rates.scenario{s}" for s, planned in rates.items() if planned is None]
    if unset:
        parser.error(f"the analysis takes the planned rates from the config; unset: {', '.join(unset)}")
    results = (IMPLEMENTATION / args.results).resolve()
    out = Path(args.out).resolve() if args.out else results / ("analysis-first-attempts" if args.first_attempts else "analysis")
    if not (results / "ledger.csv").exists():
        parser.error(f"no ledger.csv in {results}")

    try:
        runs, missing = load_runs(results, args.stage, args.first_attempts)
    except ValueError as exc:
        parser.error(str(exc))
    if not runs:
        print(f"no finished {args.stage} runs in {results / 'ledger.csv'}", file=sys.stderr)
        sys.exit(1)
    problems = provenance_problems(runs, args.stage, config_hash(args.config))
    # Pilot runs can come from several configs; main runs must be one set.
    if args.stage == "main" and problems:
        parser.error("these main runs are not one comparable set:\n" + "\n".join(f"- {p}" for p in problems))
    out.mkdir(parents=True, exist_ok=True)
    condition_rows = conditions(runs, rates)
    table = p95_table(runs)
    comparison_rows = comparisons(table, rates)
    verdicts = hypotheses(table, rates)
    overhead_rows = overhead(runs)
    write_csv(out / "runs.csv", runs)
    write_csv(out / "conditions.csv", condition_rows)
    write_csv(out / "comparisons.csv", comparison_rows)
    write_csv(out / "overhead.csv", overhead_rows)
    write_csv(out / "paired.csv", paired(runs))

    figures = ["p95-against-rate.png"]
    plots.p95_against_rate(runs, out / figures[0])
    for scenario in (2, 3):
        if any(run["scenario"] == scenario for run in runs):
            figures.append(f"p95-per-size-class-scenario-{scenario}.png")
            plots.p95_per_size_class(runs, scenario, out / figures[-1])
    dropped = not_kept(read_ledger(results), args.stage)
    if args.first_attempts:
        problems = [*problems, "this is a check, not the result: it uses each run's first finished attempt, even if it was thrown out"]
        used = {run["run_id"] for run in runs}
        ids = dict.fromkeys(row["run_id"] for row in read_ledger(results) if row["stage"] == args.stage)
        dropped = [f"{run_id}: not the first finished attempt" for run_id in ids if run_id not in used]
    if args.compare_with:
        planned, _ = load_runs((IMPLEMENTATION / args.compare_with).resolve(), args.stage)
        figures.append("p95-every-run.png")
        plots.p95_every_run(planned, runs, out / figures[-1])
    (out / "report.md").write_text(report(args.stage, results, runs, missing, condition_rows, comparison_rows,
                                          verdicts, overhead_rows, figures, dropped,
                                          problems), encoding="utf-8")
    for v in verdicts:
        print(f"{v['hypothesis']}: {v['verdict']} ({v['detail']})")
    print(f"wrote {len(runs)} runs, {len(figures)} figures, and report.md to {out}")


if __name__ == "__main__":
    main()
