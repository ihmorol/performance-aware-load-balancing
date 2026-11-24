import pytest

from experiments import analysis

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


@pytest.mark.parametrize("a, b, expected", [
    ([100, 120, 110, 105, 115], [130, 150, 140, 135, 145], ("clear", "a")),
    ([130, 150, 140, 135, 145], [100, 120, 110, 105, 115], ("clear", "b")),
    ([100, 135, 110, 105, 115], [130, 150, 140, 135, 145], ("no clear difference", None)),
    ([100, 120, 110, 105, 115], [], ("unknown", None)),
    # The rule is about five-run ranges; fewer runs would make a clear difference easier to claim.
    ([100], [200], ("unknown", None)),
    ([100, 120, 110, 105], [130, 150, 140, 135, 145], ("unknown", None)),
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
