import csv
import json
import math
from pathlib import Path

import pytest

from experiments import analysis
from experiments.analysis.__main__ import main as analysis_main
from experiments.analysis.__main__ import ms, report, write_csv
from experiments.orchestrate import SCENARIO_FOLDERS, append_ledger, stage_dir
from plb.config import config_hash
from plb.rows import DISPATCHER_LOG_COLUMNS

DEV_CONFIG = Path(__file__).resolve().parents[1] / "config" / "dev.toml"

RULES = ("rr", "wrr", "lur", "feedback")


def ledger(*rows):
    keys = ("stage", "round", "scenario", "rule", "rate", "attempt", "run_id", "status")
    return [dict(zip(keys, row)) for row in rows]


def test_the_ledger_gives_each_rounds_finished_run_and_leaves_out_thrown_out_and_other_stages():
    rows = ledger(
        ("main", "1", "2", "lur", "2.0", "1", "r1-s2-lur-2-a1", "started"),
        ("main", "1", "2", "lur", "2.0", "1", "r1-s2-lur-2-a1", "failed"),
        ("main", "1", "2", "lur", "2.0", "2", "r1-s2-lur-2-a2", "started"),
        ("main", "1", "2", "lur", "2.0", "2", "r1-s2-lur-2-a2", "finished"),
        ("main", "1", "2", "rr", "2.0", "1", "r1-s2-rr-2-a1", "finished"),
        ("main", "1", "2", "rr", "2.0", "1", "r1-s2-rr-2-a1", "thrown_out"),
        ("main", "2", "2", "lur", "2.0", "1", "r2-s2-lur-2-a1", "finished"),
        ("pilot", "1", "2", "lur", "2.0", "1", "r1-s2-lur-2-a1", "finished"),
    )

    assert analysis.select_runs(rows, "main") == [
        {"round": 1, "scenario": 2, "rule": "lur", "rate": 2.0, "run_id": "r1-s2-lur-2-a2"},
        {"round": 2, "scenario": 2, "rule": "lur", "rate": 2.0, "run_id": "r2-s2-lur-2-a1"},
    ]


def test_a_thrown_out_pilot_run_does_not_hide_the_main_run_with_the_same_id():
    rows = ledger(
        ("pilot", "1", "2", "rr", "2.0", "1", "r1-s2-rr-2-a1", "finished"),
        ("main", "1", "2", "rr", "2.0", "1", "r1-s2-rr-2-a1", "finished"),
        ("pilot", "1", "2", "rr", "2.0", "1", "r1-s2-rr-2-a1", "thrown_out"),
    )

    assert [run["run_id"] for run in analysis.select_runs(rows, "main")] == ["r1-s2-rr-2-a1"]
    assert analysis.select_runs(rows, "pilot") == []


def test_two_finished_runs_of_one_round_and_condition_are_an_error_not_a_silent_pick():
    rows = ledger(
        ("main", "1", "2", "lur", "2.0", "1", "r1-s2-lur-2-a1", "finished"),
        ("main", "1", "2", "lur", "2.0", "2", "r1-s2-lur-2-a2", "finished"),
    )

    with pytest.raises(ValueError, match="r1-s2-lur-2-a1 and r1-s2-lur-2-a2"):
        analysis.select_runs(rows, "main")
    # Throwing one out, with a reason, settles it.
    kept = analysis.select_runs(rows + ledger(("main", "1", "2", "lur", "2.0", "1", "r1-s2-lur-2-a1", "thrown_out")),
                                "main")
    assert [run["run_id"] for run in kept] == ["r1-s2-lur-2-a2"]


def test_the_first_attempts_check_uses_thrown_out_runs_and_skips_their_repeats_and_cut_off_attempts():
    rows = ledger(
        ("main", "1", "2", "lur", "2.0", "1", "r1-s2-lur-2-a1", "finished"),
        ("main", "1", "2", "lur", "2.0", "1", "r1-s2-lur-2-a1", "thrown_out"),
        ("main", "1", "2", "lur", "2.0", "2", "r1-s2-lur-2-a2", "finished"),
        ("main", "1", "2", "lur", "2.0", "2", "r1-s2-lur-2-a2", "thrown_out"),
        ("main", "1", "2", "lur", "2.0", "3", "r1-s2-lur-2-a3", "finished"),
        ("main", "1", "2", "rr", "2.0", "1", "r1-s2-rr-2-a1", "started"),
        ("main", "1", "2", "rr", "2.0", "2", "r1-s2-rr-2-a2", "finished"),
    )

    assert [run["run_id"] for run in analysis.select_runs(rows, "main", first_attempts=True)] == [
        "r1-s2-lur-2-a1", "r1-s2-rr-2-a2"]
    assert [run["run_id"] for run in analysis.select_runs(rows, "main")] == ["r1-s2-lur-2-a3", "r1-s2-rr-2-a2"]


def test_every_attempt_the_analysis_leaves_out_is_listed_with_why():
    rows = [dict(row, reason=reason) for row, reason in zip(ledger(
        ("main", "1", "2", "lur", "2.0", "1", "r1-s2-lur-2-a1", "started"),
        ("main", "1", "2", "lur", "2.0", "1", "r1-s2-lur-2-a1", "failed"),
        ("main", "1", "2", "lur", "2.0", "2", "r1-s2-lur-2-a2", "started"),  # cut off by Ctrl+C
        ("main", "1", "2", "lur", "2.0", "3", "r1-s2-lur-2-a3", "started"),
        ("main", "1", "2", "lur", "2.0", "3", "r1-s2-lur-2-a3", "finished"),
        ("main", "1", "2", "rr", "2.0", "1", "r1-s2-rr-2-a1", "started"),
        ("main", "1", "2", "rr", "2.0", "1", "r1-s2-rr-2-a1", "finished"),
        ("main", "1", "2", "rr", "2.0", "1", "r1-s2-rr-2-a1", "thrown_out"),
        ("pilot", "1", "2", "rr", "2.0", "1", "r1-s2-rr-2-a9", "started"),
    ), ["", "RuntimeError: w1 did not start", "", "", "", "", "", "host was busy", ""])]

    assert analysis.not_kept(rows, "main") == [
        "r1-s2-lur-2-a1: failed: RuntimeError: w1 did not start",
        "r1-s2-lur-2-a2: started, with no end row",
        "r1-s2-rr-2-a1: thrown out: host was busy",
    ]


def test_lag_flagged_runs_are_counted_per_condition_and_listed_in_the_report(tmp_path):
    runs = [{**dict.fromkeys(analysis.METRICS), "scenario": 1, "rate": 1.0, "rule": "rr", "run_id": f"r{i}-s1-rr-1-a1",
             "commit": "a" * 40, "rate_flag": False, "lag_flag": i == 2, "steal_flag": None} for i in (1, 2)]

    (row,) = [r for r in analysis.conditions(runs, {1: (1.0,), 2: (), 3: ()}) if r["rule"] == "rr"]
    text = report("pilot", tmp_path, runs, [], [], [], [], [], [], [])

    assert (row["flagged"], row["lag_flagged"]) == (0, 1)
    assert "- Runs flagged for a send lag above run.max_send_lag_ms (kept, as the plan says): 1 (r2-s1-rr-1-a1)." in text


def test_the_report_lists_the_attempts_it_did_not_keep(tmp_path):
    dropped = ["r1-s2-lur-2-a1: failed: RuntimeError: w1 did not start", "r1-s2-lur-2-a2: started, with no end row"]

    text = report("main", tmp_path, [], [], [], [], [], [], [], dropped)

    assert ("- Attempts not kept (failed, cut off with no end row, or thrown out): 2:\n"
            "  - r1-s2-lur-2-a1: failed: RuntimeError: w1 did not start\n"
            "  - r1-s2-lur-2-a2: started, with no end row\n") in text


@pytest.mark.parametrize("a, b, expected", [
    ([100, 120, 110, 105, 115], [130, 150, 140, 135, 145], ("clear", "a")),
    ([130, 150, 140, 135, 145], [100, 120, 110, 105, 115], ("clear", "b")),
    ([100, 135, 110, 105, 115], [130, 150, 140, 135, 145], ("no clear difference", None)),
    ([100, 120, 110, 105, 115], [], ("unknown", None)),
    # The rule is about five-run ranges; fewer runs would make a clear difference easier to claim.
    ([100], [200], ("unknown", None)),
    ([100, 120, 110, 105], [130, 150, 140, 135, 145], ("unknown", None)),
    # Infinity is a run where more than 5% of the requests failed.
    ([math.inf] * 5, [math.inf] * 5, ("no clear difference", None)),
    ([100, 120, 110, 105, 115], [math.inf] * 5, ("clear", "a")),
    ([100, 120, 110, 105, math.inf], [math.inf] * 5, ("no clear difference", None)),
])
def test_two_rules_differ_clearly_only_when_their_ranges_do_not_overlap(a, b, expected):
    assert analysis.compare(a, b) == expected


def p95s(spec):
    """{(scenario, rate, rule): [five per-run p95 values]} from a compact spec of (low, high) ranges."""
    return {key: [low, (low + high) / 2, high, low + 1, high - 1] for key, (low, high) in spec.items()}


def same_everywhere(scenarios=(1, 2, 3), rates=(1.0, 2.0, 3.0)):
    return {(s, r, rule): (100, 140) for s in scenarios for r in rates for rule in RULES}


# The planned rates come from the config, as in dev.toml.
PLANNED = {1: (1.0, 2.0, 3.0), 2: (1.0, 2.0, 3.0), 3: (1.0, 2.0, 3.0)}


def verdict(name, table):
    return next(v for v in analysis.hypotheses(table, PLANNED) if v["hypothesis"] == name)["verdict"]


def test_h1_is_held_when_feedback_and_least_unfinished_requests_overlap_in_scenarios_1_and_2():
    assert verdict("H1", p95s(same_everywhere())) == "held"


def test_h1_is_not_held_when_they_differ_clearly_at_any_rate():
    spec = same_everywhere()
    spec[(2, 3.0, "feedback")] = (60, 90)
    assert verdict("H1", p95s(spec)) == "not held"


def test_h1_is_unclear_when_a_condition_has_no_runs():
    table = p95s(same_everywhere())
    table[(1, 2.0, "lur")] = []
    assert verdict("H1", table) == "unclear"


def h2_spec(top_good, top_bad, low_good=(100, 140), low_bad=(100, 140)):
    spec = same_everywhere()
    for rate, good, bad in ((1.0, low_good, low_bad), (3.0, top_good, top_bad)):
        for rule in ("feedback", "wrr"):
            spec[(3, rate, rule)] = good
        for rule in ("rr", "lur"):
            spec[(3, rate, rule)] = bad
    return spec


def test_h2_is_held_when_feedback_and_wrr_are_clearly_lower_at_the_top_rate_and_the_gap_grows():
    assert verdict("H2", p95s(h2_spec(top_good=(100, 140), top_bad=(300, 400)))) == "held"


def test_h2_is_not_held_when_a_good_rule_is_clearly_higher_or_nothing_is_clear_at_the_top_rate():
    assert verdict("H2", p95s(h2_spec(top_good=(300, 400), top_bad=(100, 140)))) == "not held"
    assert verdict("H2", p95s(h2_spec(top_good=(100, 140), top_bad=(110, 150)))) == "not held"


def test_h2_is_unclear_when_only_some_pairs_are_clear_or_the_gap_does_not_grow():
    spec = h2_spec(top_good=(100, 140), top_bad=(300, 400))
    spec[(3, 3.0, "lur")] = (120, 160)  # overlaps the good rules
    assert verdict("H2", p95s(spec)) == "unclear"
    shrinking = h2_spec(top_good=(100, 140), top_bad=(300, 400), low_good=(100, 140), low_bad=(500, 600))
    assert verdict("H2", p95s(shrinking)) == "unclear"


def runs_with(p95_ms, p95_all_ms):
    """Five runs per condition; the two specs give each condition's p95_ms and p95_all_ms ranges."""
    successes, everything = p95s(p95_ms), p95s(p95_all_ms)
    return [{"scenario": s, "rate": r, "rule": rule, "p95_ms": a, "p95_all_ms": b}
            for (s, r, rule), values in successes.items() for a, b in zip(values, everything[(s, r, rule)])]


def test_h2_uses_the_p95_over_all_requests_so_round_robin_cannot_win_by_rejecting_requests():
    # At the top rate rr and lur look fastest over their successes, because they failed more than 5%.
    successes = h2_spec(top_good=(300, 400), top_bad=(100, 140))
    everything = h2_spec(top_good=(300, 400), top_bad=(math.inf, math.inf))

    assert verdict("H2", analysis.p95_table(runs_with(successes, everything))) == "held"
    assert verdict("H2", p95s(successes)) == "not held"  # what successes-only p95 would have said


def test_a_p95_with_over_5_percent_failed_is_shown_as_such_and_survives_a_csv_round_trip(tmp_path):
    write_csv(tmp_path / "runs.csv", [{"run_id": "r1", "p95_all_ms": math.inf}])

    with open(tmp_path / "runs.csv", newline="", encoding="utf-8") as f:
        assert float(next(csv.DictReader(f))["p95_all_ms"]) == math.inf
    assert ms(math.inf) == "over 5% failed"
    assert (ms(None), ms(12.345)) == ("none", "12.3")


def test_h3_is_held_when_no_pair_differs_clearly_at_the_lightest_rate_and_not_held_otherwise():
    assert verdict("H3", p95s(same_everywhere())) == "held"
    spec = same_everywhere()
    spec[(1, 1.0, "rr")] = (200, 250)
    assert verdict("H3", p95s(spec)) == "not held"
    table = p95s(same_everywhere())
    table[(3, 1.0, "wrr")] = []
    assert verdict("H3", table) == "unclear"


def test_h2_is_unclear_when_a_lowest_rate_condition_has_fewer_than_five_runs():
    # The gap at the lowest rate uses the medians there, so H2 needs five runs of every rule at it too.
    table = p95s(h2_spec(top_good=(100, 140), top_bad=(300, 400)))
    table[(3, 1.0, "rr")] = table[(3, 1.0, "rr")][:2]

    assert verdict("H2", table) == "unclear"


def without_rate(table, scenario, rate):
    return {key: values for key, values in table.items() if key[:2] != (scenario, rate)}


def test_a_planned_rate_with_no_runs_is_a_condition_with_0_runs_not_a_shift_of_the_highest_or_lightest_rate():
    # From the runs alone, the highest scenario 3 rate would become 2.0 and H2 "not held",
    # and the lightest scenario 2 rate would become 2.0 and H3 "held".
    held = p95s(h2_spec(top_good=(100, 140), top_bad=(300, 400)))

    assert verdict("H2", without_rate(held, 3, 3.0)) == "unclear"
    assert verdict("H3", without_rate(held, 2, 1.0)) == "unclear"
    assert verdict("H1", without_rate(held, 1, 2.0)) == "unclear"


def test_conditions_and_comparisons_include_every_planned_condition_even_with_no_runs():
    runs = [{**dict.fromkeys(analysis.METRICS), "scenario": 1, "rate": 1.0, "rule": "rr", "p95_all_ms": 100.0,
             "rate_flag": False, "lag_flag": False}]
    rates = {1: (1.0, 2.0), 2: (), 3: ()}

    rows = analysis.conditions(runs, rates)
    pairs = analysis.comparisons(analysis.p95_table(runs), rates)

    assert [(r["rate"], r["rule"], r["runs"]) for r in rows] == [
        (1.0, "rr", 1), (1.0, "wrr", 0), (1.0, "lur", 0), (1.0, "feedback", 0),
        (2.0, "rr", 0), (2.0, "wrr", 0), (2.0, "lur", 0), (2.0, "feedback", 0)]
    assert {(r["rate"], r["result"]) for r in pairs} == {(1.0, "unknown"), (2.0, "unknown")}


def test_condition_summary_gives_count_median_min_and_max_and_skips_missing_values():
    assert analysis.spread([3.0, None, 1.0, 2.0]) == {"n": 3, "median": 2.0, "min": 1.0, "max": 3.0}
    assert analysis.spread([None]) == {"n": 0, "median": None, "min": None, "max": None}


def test_h2_is_unclear_not_not_held_when_a_top_rate_condition_has_fewer_than_five_runs():
    table = p95s(h2_spec(top_good=(100, 140), top_bad=(300, 400)))
    for rule in RULES:  # every top-rate condition short, so no pair can be compared
        table[(3, 3.0, rule)] = table[(3, 3.0, rule)][:3]
    assert verdict("H2", table) == "unclear"


def write_run(results, stage, run_id, scenario=1, rule="rr", rate=1.0, round_=1, **metadata):
    """A finished run in the ledger and a run folder with three successes, as the orchestrator leaves them."""
    folder = stage_dir(results, stage) / SCENARIO_FOLDERS[scenario] / run_id
    folder.mkdir(parents=True)
    rows = [{"request_id": f"r{i}", "planned_offset_s": f"{i}.0", "actual_offset_s": f"{i}.0", "send_lag_ms": "0.0",
             "size_class": "medium", "outcome": "success", "response_ms": f"{100 + i}.0"} for i in (2, 3, 4)]
    write_csv(folder / "generator.csv", rows)
    (folder / "dispatcher.csv").write_text(",".join(DISPATCHER_LOG_COLUMNS) + "\n", encoding="utf-8")
    (folder / "loadgen.json").write_text(json.dumps({
        "run_id": run_id, "rule": rule, "scenario": scenario, "rate": rate, "round": round_, "length_s": 5.0,
        "dropped_window_s": 1.0, "achieved_rate_tolerance": 0.5}), encoding="utf-8")
    (folder / "metadata.json").write_text(json.dumps({
        "commit": "a" * 40, "config_hash": config_hash(DEV_CONFIG), "stage": stage, "backend": "ssh",
        "cpu_stat": "unsupported", "dispatcher_cpu_s": {"start": 0.0, "end": 1.0}, **metadata}), encoding="utf-8")
    row = {"stage": stage, "round": round_, "scenario": scenario, "rule": rule, "rate": str(rate), "attempt": 1,
           "run_id": run_id, "reason": ""}
    append_ledger(results, {**row, "status": "started"})
    append_ledger(results, {**row, "status": "finished"})


def test_paired_counts_the_rounds_in_which_each_rule_was_lower_and_counts_a_tie_for_neither():
    p95 = {"rr": (100.0, math.inf, math.inf), "lur": (90.0, 500.0, math.inf)}
    runs = [{"scenario": 3, "rate": 10.0, "round": i + 1, "rule": rule, "p95_all_ms": value}
            for rule, values in p95.items() for i, value in enumerate(values)]

    (row,) = [r for r in analysis.paired(runs) if (r["rule_a"], r["rule_b"]) == ("rr", "lur")]

    assert (row["rounds"], row["a_lower"], row["b_lower"]) == (3, 0, 2)


def test_worker_metrics_give_worker_2s_share_and_worker_1s_medium_time_without_probes_and_warm_ups():
    keys = ("chosen_worker", "size_class", "worker_processing_ms", "probe", "warmup")
    rows = [dict(zip(keys, row)) for row in (
        ("w1", "medium", "30.0", "0", "0"), ("w1", "medium", "40.0", "0", "0"), ("w1", "large", "150.0", "0", "0"),
        ("w2", "medium", "90.0", "0", "0"), ("w1", "medium", "", "0", "0"),  # rejected, so never processed
        ("w2", "small", "5.0", "1", "0"), ("w1", "medium", "99.0", "0", "1"))]

    assert analysis.worker_metrics(rows) == {"w2_share_percent": 20.0, "w1_medium_processing_ms": 35.0}
    assert analysis.worker_metrics([]) == {"w2_share_percent": None, "w1_medium_processing_ms": None}


def test_tie_repeat_percent_follows_send_order_and_counts_only_ties_between_busy_workers():
    generated = [{"request_id": f"r{i}", "actual_offset_s": str(i)} for i in range(6)]
    keys = ("request_id", "chosen_worker", "unfinished_w1", "unfinished_w2")
    dispatched = [dict(zip(keys, row)) for row in (  # the log is in completion order
        ("r3", "w2", "1", "1"),  # after r2 on w2: the same worker again
        ("r0", "w1", "0", "0"), ("r1", "w2", "1", "0"),
        ("r2", "w2", "1", "0"), ("r4", "w1", "2", "2"),  # after r3 on w2: the other worker
        ("warmup-w1-0", "w1", "1", "1"),  # not a planned request
        ("r5", "w1", "0", "0"))]  # both idle, so not a busy tie

    assert analysis.tie_repeat_percent(dispatched, generated) == 50.0
    assert analysis.tie_repeat_percent([], generated) is None


@pytest.mark.parametrize("second_run, problem", [
    ({"commit": "b" * 40}, "2 commits"),
    ({"config_hash": "0" * 64}, "2 config hashes"),
    ({"backend": "local"}, "r1-s1-wrr-1-a1 was not a main run on the ssh backend"),
])
def test_main_runs_from_mixed_code_or_configs_or_another_backend_are_refused(tmp_path, capsys, second_run, problem):
    write_run(tmp_path, "main", "r1-s1-rr-1-a1")
    write_run(tmp_path, "main", "r1-s1-wrr-1-a1", rule="wrr", **second_run)

    with pytest.raises(SystemExit) as stopped:
        analysis_main(["--results", str(tmp_path), "--stage", "main", "--config", str(DEV_CONFIG)])

    assert stopped.value.code != 0
    assert problem in capsys.readouterr().err
    assert not (tmp_path / "analysis").exists()


def test_main_runs_whose_config_hash_is_not_the_given_configs_are_refused(tmp_path, capsys):
    write_run(tmp_path, "main", "r1-s1-rr-1-a1", config_hash="0" * 64)

    with pytest.raises(SystemExit):
        analysis_main(["--results", str(tmp_path), "--stage", "main", "--config", str(DEV_CONFIG)])

    assert "not the hash of " in capsys.readouterr().err


def test_pilot_runs_from_mixed_configs_are_analysed_with_a_warning(tmp_path):
    write_run(tmp_path, "pilot", "r1-s1-rr-1-a1")
    write_run(tmp_path, "pilot", "r1-s1-wrr-1-a1", rule="wrr", config_hash="0" * 64, backend="local")

    analysis_main(["--results", str(tmp_path), "--stage", "pilot", "--config", str(DEV_CONFIG)])

    text = (tmp_path / "analysis" / "report.md").read_text(encoding="utf-8")
    assert "- Warning: the runs come from 2 config hashes" in text
    with open(tmp_path / "analysis" / "runs.csv", newline="", encoding="utf-8") as f:
        assert {row["config_hash"][:1] for row in csv.DictReader(f)} == {"0", config_hash(DEV_CONFIG)[:1]}


def test_the_first_attempts_check_writes_its_own_folder_and_says_it_is_not_the_result(tmp_path):
    write_run(tmp_path, "main", "r1-s1-rr-1-a1")
    append_ledger(tmp_path, {"stage": "main", "round": 1, "scenario": 1, "rule": "rr", "rate": "1.0", "attempt": 1,
                             "run_id": "r1-s1-rr-1-a1", "status": "thrown_out", "reason": "PC busy"})
    write_run(tmp_path, "main", "r1-s1-rr-1-a2")
    command = ["--results", str(tmp_path), "--stage", "main", "--config", str(DEV_CONFIG)]

    analysis_main(command)
    analysis_main([*command, "--first-attempts"])

    for folder, used in (("analysis", "r1-s1-rr-1-a2"), ("analysis-first-attempts", "r1-s1-rr-1-a1")):
        with open(tmp_path / folder / "runs.csv", newline="", encoding="utf-8") as f:
            assert [row["run_id"] for row in csv.DictReader(f)] == [used]
    text = (tmp_path / "analysis-first-attempts" / "report.md").read_text(encoding="utf-8")
    assert "- Warning: this is a check, not the result" in text
    assert "  - r1-s1-rr-1-a2: not the first finished attempt\n" in text


def test_steal_flagged_runs_carry_their_largest_machine_mean_and_are_listed_in_the_report(tmp_path):
    write_run(tmp_path, "pilot", "r1-s1-rr-1-a1", steal_flag_percent=5.0)
    write_run(tmp_path, "pilot", "r1-s1-wrr-1-a1", rule="wrr", steal_flag_percent=5.0)
    folder = stage_dir(tmp_path, "pilot") / SCENARIO_FOLDERS[1] / "r1-s1-wrr-1-a1"
    for name, steal in (("host", ["0.5", "1.5"]), ("w2", ["6.0", "10.0"])):
        write_csv(folder / f"sampler-{name}.csv", [{"timestamp_unix_s": "1.0", "cpu_total_percent": "50.0",
                                                    "cpu_process_percent": "", "ram_used_mb": "900.0",
                                                    "cpu_steal_percent": value} for value in steal])

    analysis_main(["--results", str(tmp_path), "--stage", "pilot", "--config", str(DEV_CONFIG)])

    with open(tmp_path / "analysis" / "runs.csv", newline="", encoding="utf-8") as f:
        rows = {row["run_id"]: row for row in csv.DictReader(f)}
    assert (rows["r1-s1-wrr-1-a1"]["max_mean_steal_percent"], rows["r1-s1-wrr-1-a1"]["steal_flag"]) == ("8.0", "True")
    assert (rows["r1-s1-rr-1-a1"]["max_mean_steal_percent"], rows["r1-s1-rr-1-a1"]["steal_flag"]) == ("", "")
    text = (tmp_path / "analysis" / "report.md").read_text(encoding="utf-8")
    assert "- Runs flagged for CPU steal above monitoring.steal_flag_percent (kept): 1 (r1-s1-wrr-1-a1)." in text
