import csv
import json
import math

import pytest

from experiments.sampler import COLUMNS as SAMPLER_COLUMNS
from plb.rows import DISPATCHER_LOG_COLUMNS, GENERATOR_LOG_COLUMNS
from plb.summary import main as summary_main
from plb.summary import nearest_rank, read_samplers, summarize

# A 30 s run whose first 5 s are dropped, so the measured window is 25 s.
RUN = {
    "run_id": "hand", "rule": "rr", "scenario": 2, "rate": 2.0, "round": 1,
    "target": "http://stub/process", "length_s": 30.0, "dropped_window_s": 5.0,
    "achieved_rate_tolerance": 0.05, "schedule_seed": "1:2:2.0:1",
}


def row(planned_s, response_ms=100.0, outcome="success", size_class="medium", actual_s=None, request_id=""):
    """One generator log row, with string values as read from the CSV."""
    actual_s = planned_s if actual_s is None else actual_s
    return {
        "request_id": request_id,
        "planned_offset_s": f"{planned_s:.6f}",
        "actual_offset_s": f"{actual_s:.6f}",
        "send_lag_ms": f"{(actual_s - planned_s) * 1000:.3f}",
        "size_class": size_class,
        "outcome": outcome,
        "response_ms": f"{response_ms:.3f}",
    }


def test_nearest_rank_p95_of_one_value_is_that_value():
    assert nearest_rank([42.0], 0.95) == 42.0


def test_nearest_rank_p95_of_20_values_is_the_19th_smallest():
    # 1..20 times ten, out of order. ceil(0.95 * 20) = 19, so p95 is 190.
    values = [70, 200, 10, 150, 30, 190, 120, 40, 180, 60, 90, 20, 170, 110, 50, 140, 80, 160, 100, 130]

    assert nearest_rank(values, 0.95) == 190


def test_nearest_rank_p95_of_30_values_rounds_the_rank_up():
    # 0.95 * 30 = 28.5, so p95 is the 29th smallest.
    assert nearest_rank(list(range(30, 0, -1)), 0.95) == 29


def test_nearest_rank_of_no_values_is_none():
    assert nearest_rank([], 0.95) is None


def test_requests_planned_in_the_first_w_seconds_are_left_out():
    rows = [row(1.0, 9000), row(4.999, 9000), row(5.0, 100), row(10.0, 200), row(20.0, 300)]

    summary = summarize(rows, RUN)

    assert summary["measured"] == 3
    assert summary["mean_ms"] == pytest.approx(200.0)
    assert summary["p95_ms"] == pytest.approx(300.0)


def test_mean_and_p95_count_only_successful_requests():
    rows = [row(6.0, 100), row(7.0, 300), row(8.0, 5000, "timeout"), row(9.0, 4000, "rejected")]

    summary = summarize(rows, RUN)

    assert summary["mean_ms"] == pytest.approx(200.0)
    assert summary["p95_ms"] == pytest.approx(300.0)


def two_runs_that_differ_only_in_20_requests():
    """The same 80 successes in both runs; run A rejects 20 more at once, run B serves them slowly."""
    same = [row(5.0 + 0.25 * i, 100 + i) for i in range(80)]
    a = same + [row(25.0 + 0.25 * i, 3, "rejected") for i in range(20)]
    b = same + [row(25.0 + 0.25 * i, 2000) for i in range(20)]
    return summarize(a, RUN), summarize(b, RUN)


def test_p95_over_all_requests_does_not_let_a_run_look_faster_by_rejecting_requests():
    a, b = two_runs_that_differ_only_in_20_requests()

    # Over successes only, A's p95 is the 76th of its 80 successes and B's the 95th of 100: A looks faster.
    assert (a["p95_ms"], b["p95_ms"]) == (175.0, 2000.0)
    # Over all 100 requests, A's 95th lands on a rejected request, which counts as slower than any success.
    assert a["p95_all_ms"] == math.inf
    assert b["p95_all_ms"] == 2000.0


def test_p95_over_all_requests_is_infinite_when_every_request_failed_and_none_when_nothing_was_measured():
    failed = [row(6.0 + i, 50, outcome) for i, outcome in enumerate(("rejected", "expired", "timeout", "error"))]

    assert summarize(failed, RUN)["p95_all_ms"] == math.inf
    assert summarize([row(1.0)], RUN)["p95_all_ms"] is None  # only a request in the dropped window


def test_p95_over_all_requests_is_finite_with_up_to_5_percent_failed():
    rows = [row(5.0 + 0.2 * i, 100 + i) for i in range(95)] + [row(25.0 + 0.2 * i, 9, "timeout") for i in range(5)]

    assert summarize(rows, RUN)["p95_all_ms"] == 194.0


def test_p95_per_size_class_in_scenario_2():
    rows = [
        row(6.0, 10, size_class="small"), row(7.0, 20, size_class="small"),
        row(8.0, 100, size_class="medium"),
        row(9.0, 1000, size_class="large"), row(10.0, 3000, size_class="large"),
        row(11.0, 2000, size_class="large"), row(12.0, 9000, "timeout", size_class="large"),
        row(1.0, 50, size_class="small"),  # in the dropped window
    ]

    summary = summarize(rows, RUN)

    # small: ceil(0.95 * 2) = 2nd of [10, 20]; large: ceil(0.95 * 3) = 3rd of [1000, 2000, 3000].
    assert summary["p95_by_class_ms"] == {"small": 20.0, "medium": 100.0, "large": 3000.0}


def test_a_class_with_no_successes_has_no_p95():
    rows = [row(6.0, 10, size_class="small"), row(7.0, 900, "rejected", size_class="large")]

    assert summarize(rows, RUN)["p95_by_class_ms"] == {"small": 10.0, "medium": None, "large": None}


def test_scenario_1_has_no_per_class_p95():
    rows = [row(6.0, 100), row(7.0, 200)]

    assert summarize(rows, {**RUN, "scenario": 1})["p95_by_class_ms"] is None


def test_throughput_is_successes_in_the_window_over_its_length():
    successes = [row(5.0 + 0.5 * i) for i in range(50)]  # 50 successes from 5.0 s to 29.5 s
    rejected = [row(6.25 + i, outcome="rejected") for i in range(10)]
    early = [row(1.0 + 0.5 * i) for i in range(5)]  # in the dropped window

    summary = summarize(successes + rejected + early, RUN)

    assert summary["successes"] == 50
    assert summary["throughput"] == pytest.approx(50 / 25)
    assert summary["offered_rate"] == 2.0


def test_failures_are_counted_by_type():
    rows = [
        row(6.0), row(7.0, outcome="rejected"), row(8.0, outcome="rejected"), row(9.0, outcome="rejected"),
        row(10.0, outcome="expired"), row(11.0, outcome="expired"), row(12.0, outcome="timeout"),
        row(2.0, outcome="error"),  # in the dropped window
    ]

    summary = summarize(rows, RUN)

    assert summary["failures"] == {"rejected": 3, "expired": 2, "timeout": 1, "error": 0}


def fifty_planned_with_late_sends(late):
    """50 requests planned from 5.0 s to 29.5 s; the last `late` ones are sent after the run ends."""
    rows = []
    for i in range(50):
        planned = 5.0 + 0.5 * i
        rows.append(row(planned, actual_s=30.2 if i >= 50 - late else planned))
    return rows


def test_rate_flag_is_set_when_the_achieved_rate_misses_the_plan_by_more_than_the_tolerance():
    summary = summarize(fifty_planned_with_late_sends(4), RUN)

    # 46 of 50 sent inside the window: 1.84/s against 2.0/s, an 8 % miss.
    assert summary["planned_rate"] == pytest.approx(2.0)
    assert summary["achieved_rate"] == pytest.approx(1.84)
    assert summary["rate_flag"] is True


def test_rate_flag_is_not_set_inside_the_tolerance():
    summary = summarize(fifty_planned_with_late_sends(2), RUN)

    # 48 of 50: 1.92/s against 2.0/s, a 4 % miss.
    assert summary["achieved_rate"] == pytest.approx(1.92)
    assert summary["rate_flag"] is False


def test_rate_flag_compares_with_the_schedule_not_the_offered_rate():
    # Only 40 requests planned in the window at an offered 2/s: 1.6/s, all sent on time.
    rows = [row(5.0 + 0.5 * i) for i in range(40)]

    summary = summarize(rows, RUN)

    assert summary["planned_rate"] == pytest.approx(1.6)
    assert summary["achieved_rate"] == pytest.approx(1.6)
    assert summary["rate_flag"] is False


def test_max_send_lag_covers_the_measured_window_only():
    rows = [row(6.0, actual_s=6.0), row(7.0, actual_s=7.0125), row(8.0, actual_s=8.003),
            row(1.0, actual_s=1.9)]  # 900 ms late, but in the dropped window

    assert summarize(rows, RUN)["max_send_lag_ms"] == pytest.approx(12.5)


def test_a_stall_in_the_middle_of_a_run_sets_the_lag_flag_though_the_achieved_rate_passes():
    # 50 requests, 10 of them sent 3 s late but still inside the window, so the rate flag can't see it.
    rows = [row(5.0 + 0.4 * i, actual_s=5.0 + 0.4 * i + (3.0 if 20 <= i < 30 else 0.0)) for i in range(50)]

    summary = summarize(rows, {**RUN, "max_send_lag_ms": 200.0})

    assert summary["rate_flag"] is False
    assert summary["max_send_lag_ms"] == pytest.approx(3000.0)
    assert summary["lag_flag"] is True


def test_the_lag_flag_is_off_within_the_limit_and_none_when_the_limit_is_unset():
    rows = [row(6.0, actual_s=6.15), row(7.0)]

    assert summarize(rows, {**RUN, "max_send_lag_ms": 200.0})["lag_flag"] is False
    assert summarize(rows, RUN)["lag_flag"] is None  # an older loadgen.json has no limit


def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, restval="")
        writer.writeheader()
        writer.writerows(rows)


def test_summary_command_writes_summary_json_in_the_run_folder(tmp_path, capsys):
    rows = [row(2.0, 9000), row(6.0, 100, size_class="small"), row(8.0, 300), row(9.0, 50, "rejected")]
    write_csv(tmp_path / "generator.csv", GENERATOR_LOG_COLUMNS, rows)
    (tmp_path / "loadgen.json").write_text(json.dumps(RUN), encoding="utf-8")

    summary_main(["--run-dir", str(tmp_path)])

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert str(tmp_path / "summary.json") in capsys.readouterr().out
    assert summary == {
        "run_id": "hand", "rule": "rr", "scenario": 2, "round": 1,
        "measured": 3, "successes": 2, "mean_ms": 200.0, "p95_ms": 300.0,
        # 3 requests and 1 failed, so the 95th percentile rank (3rd) lands on the failure.
        "p95_all_ms": math.inf,
        "p95_by_class_ms": {"small": 100.0, "medium": 300.0, "large": None},
        "throughput": 0.08, "offered_rate": 2.0,
        "failures": {"rejected": 1, "expired": 0, "timeout": 0, "error": 0},
        "planned_rate": 0.12, "achieved_rate": 0.12, "rate_flag": False, "max_send_lag_ms": 0.0, "lag_flag": None,
        # No dispatcher.csv or metadata.json in this run folder.
        "mean_select_ns": None, "probe_count": None, "dispatcher_cpu_s": None, "throttling": None,
        # No sampler files either.
        "steal": None, "steal_flag": None,
    }


def dispatcher_row(request_id, select_ns="", probe="0", warmup="0", worker="w1"):
    """One dispatcher log row, with the columns the summary reads."""
    return {"request_id": request_id, "select_ns": select_ns, "probe": probe, "warmup": warmup,
            "chosen_worker": worker}


# r0 is in the dropped window and r3 timed out at the generator.
GENERATOR_ROWS = [
    row(2.0, 100, request_id="r0"), row(6.0, 100, request_id="r1"),
    row(7.0, 300, request_id="r2"), row(8.0, 9000, "timeout", request_id="r3"),
]
DISPATCHER_ROWS = [
    dispatcher_row("warmup-w1-0", warmup="1"), dispatcher_row("warmup-w2-0", warmup="1", worker="w2"),
    dispatcher_row("r0", "100000"),
    dispatcher_row("r1", "2000"), dispatcher_row("probe-w2-0", probe="1", worker="w2"),
    dispatcher_row("r2", "4000", worker="w2"), dispatcher_row("r3", "9000"),
    dispatcher_row("probe-w1-0", probe="1"), dispatcher_row("probe-w2-1", probe="1", worker="w2"),
]


def test_mean_select_time_covers_the_measured_requests_only():
    summary = summarize(GENERATOR_ROWS, RUN, dispatcher_rows=DISPATCHER_ROWS)

    # r1, r2, and r3: (2000 + 4000 + 9000) / 3. r0 is in the dropped window.
    assert summary["mean_select_ns"] == pytest.approx(5000.0)


def test_probe_count_counts_every_probe_row():
    assert summarize(GENERATOR_ROWS, RUN, dispatcher_rows=DISPATCHER_ROWS)["probe_count"] == 3


def test_warm_up_and_probe_rows_stay_out_of_the_response_time_metrics():
    summary = summarize(GENERATOR_ROWS, RUN, dispatcher_rows=DISPATCHER_ROWS)

    # Only r1, r2, and r3 count: two successes at 100 and 300 ms and one timeout.
    assert (summary["measured"], summary["successes"]) == (3, 2)
    assert summary["mean_ms"] == pytest.approx(200.0)
    assert summary["p95_ms"] == pytest.approx(300.0)
    assert summary["throughput"] == pytest.approx(2 / 25)
    assert summary["failures"] == {"rejected": 0, "expired": 0, "timeout": 1, "error": 0}


METADATA = {
    "run_id": "hand", "stage": "pilot", "backend": "local", "quota": "unsupported",
    "cpu_stat": "unsupported", "dispatcher_cpu_s": {"start": 1.25, "end": 4.75},
}


def test_dispatcher_cpu_seconds_are_end_minus_start():
    summary = summarize(GENERATOR_ROWS, RUN, DISPATCHER_ROWS, METADATA)

    assert summary["dispatcher_cpu_s"] == pytest.approx(3.5)


def cpu_stat(nr_periods, nr_throttled, throttled_usec):
    return {"nr_periods": nr_periods, "nr_throttled": nr_throttled, "throttled_usec": throttled_usec}


def test_throttling_is_after_minus_before_for_each_worker_counter():
    metadata = {**METADATA, "cpu_stat": {
        "w1": {"before": cpu_stat(100, 0, 0), "after": cpu_stat(400, 0, 0)},
        "w2": {"before": cpu_stat(120, 5, 2000), "after": cpu_stat(420, 95, 1802000)},
    }}

    summary = summarize(GENERATOR_ROWS, RUN, DISPATCHER_ROWS, metadata)

    assert summary["throttling"] == {
        "w1": {"nr_periods": 300, "nr_throttled": 0, "throttled_usec": 0},
        "w2": {"nr_periods": 300, "nr_throttled": 90, "throttled_usec": 1800000},
    }


def test_throttling_is_none_when_cpu_stat_is_unsupported():
    assert summarize(GENERATOR_ROWS, RUN, DISPATCHER_ROWS, METADATA)["throttling"] is None


@pytest.mark.parametrize("dropped_window_s", [30.0, 31.0])
def test_a_dropped_window_as_long_as_the_run_is_refused(dropped_window_s):
    with pytest.raises(ValueError, match="dropped window"):
        summarize(GENERATOR_ROWS, {**RUN, "dropped_window_s": dropped_window_s})


def test_summary_command_reads_the_dispatcher_log_and_metadata_when_the_run_folder_has_them(tmp_path):
    write_csv(tmp_path / "generator.csv", GENERATOR_LOG_COLUMNS, GENERATOR_ROWS)
    write_csv(tmp_path / "dispatcher.csv", DISPATCHER_LOG_COLUMNS, DISPATCHER_ROWS)
    (tmp_path / "loadgen.json").write_text(json.dumps(RUN), encoding="utf-8")
    (tmp_path / "metadata.json").write_text(json.dumps(METADATA), encoding="utf-8")

    summary_main(["--run-dir", str(tmp_path)])

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert (summary["mean_select_ns"], summary["probe_count"]) == (5000.0, 3)
    assert summary["dispatcher_cpu_s"] == pytest.approx(3.5)
    assert summary["throttling"] is None
    assert (summary["mean_ms"], summary["p95_ms"]) == (200.0, 300.0)


def sampler_rows(*steal):
    return [{"timestamp_unix_s": f"{1000 + i}.000", "cpu_total_percent": "50.0", "cpu_process_percent": "",
             "ram_used_mb": "900.0", "cpu_steal_percent": value} for i, value in enumerate(steal)]


def test_steal_per_machine_comes_from_the_sampler_files_and_sets_the_flag_above_the_limit(tmp_path):
    write_csv(tmp_path / "sampler-host.csv", SAMPLER_COLUMNS, sampler_rows("0.0", "1.0", "2.0"))
    write_csv(tmp_path / "sampler-w2.csv", SAMPLER_COLUMNS, sampler_rows("4.0", "9.0", "11.0"))
    # Windows and the local backend leave the column empty.
    write_csv(tmp_path / "sampler-w1.csv", SAMPLER_COLUMNS, sampler_rows("", ""))
    samplers = read_samplers(tmp_path)

    summary = summarize(GENERATOR_ROWS, RUN, DISPATCHER_ROWS, {**METADATA, "steal_flag_percent": 5.0}, samplers)

    assert summary["steal"] == {"host": {"mean": 1.0, "max": 2.0}, "w1": None, "w2": {"mean": 8.0, "max": 11.0}}
    assert summary["steal_flag"] is True
    assert summarize(GENERATOR_ROWS, RUN, DISPATCHER_ROWS, {**METADATA, "steal_flag_percent": 10.0},
                     samplers)["steal_flag"] is False


def test_steal_flag_is_none_without_a_limit_or_without_any_steal_reading(tmp_path):
    empty = {"host": sampler_rows("", "")}
    some = {"host": sampler_rows("1.0")}

    assert summarize(GENERATOR_ROWS, RUN, DISPATCHER_ROWS, {**METADATA, "steal_flag_percent": 5.0}, empty)["steal_flag"] is None
    assert summarize(GENERATOR_ROWS, RUN, DISPATCHER_ROWS, METADATA, some)["steal_flag"] is None
    assert summarize(GENERATOR_ROWS, RUN)["steal"] is None


def test_the_summary_command_reads_the_sampler_files(tmp_path):
    write_csv(tmp_path / "generator.csv", GENERATOR_LOG_COLUMNS, GENERATOR_ROWS)
    (tmp_path / "loadgen.json").write_text(json.dumps(RUN), encoding="utf-8")
    (tmp_path / "metadata.json").write_text(json.dumps({**METADATA, "steal_flag_percent": 5.0}), encoding="utf-8")
    write_csv(tmp_path / "sampler-dispatcher.csv", SAMPLER_COLUMNS, sampler_rows("6.0", "8.0"))

    summary_main(["--run-dir", str(tmp_path)])

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert (summary["steal"], summary["steal_flag"]) == ({"dispatcher": {"mean": 7.0, "max": 8.0}}, True)
