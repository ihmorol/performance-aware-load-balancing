import csv
import math

import pytest

from experiments import analysis
from experiments.analysis.__main__ import ms, report, write_csv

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


def verdict(name, table):
    return next(v for v in analysis.hypotheses(table) if v["hypothesis"] == name)["verdict"]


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


def test_condition_summary_gives_count_median_min_and_max_and_skips_missing_values():
    assert analysis.spread([3.0, None, 1.0, 2.0]) == {"n": 3, "median": 2.0, "min": 1.0, "max": 3.0}
    assert analysis.spread([None]) == {"n": 0, "median": None, "min": None, "max": None}


def test_h2_is_unclear_not_not_held_when_a_top_rate_condition_has_fewer_than_five_runs():
    table = p95s(h2_spec(top_good=(100, 140), top_bad=(300, 400)))
    for rule in RULES:  # every top-rate condition short, so no pair can be compared
        table[(3, 3.0, rule)] = table[(3, 3.0, rule)][:3]
    assert verdict("H2", table) == "unclear"
