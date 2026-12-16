import csv
import json
import subprocess
from pathlib import Path

import httpx
import pytest

from experiments.backends import BACKENDS
from experiments.orchestrate import Condition, run_condition
from experiments import ssh_backend
from experiments.ssh_backend import SshBackend, parse_cpu_max, parse_cpu_stat, run_command
from plb.config import AddressesConfig, Config, MonitoringConfig, QuotaConfig, SshConfig, git_commit

KEY = str(Path("~/.ssh/plb").expanduser())
# -n: no stdin. ConnectTimeout: an unreachable VM fails in 10 s instead of hanging the run.
SSH = ["ssh", "-n", "-i", KEY, "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
W2 = SSH + ["plb@10.128.0.22"]
CGROUP = "/sys/fs/cgroup/system.slice/plb-worker.service"


def make_config():
    return Config(
        stage="pilot",
        addresses=AddressesConfig(dispatcher="http://10.128.0.20:8100",
                                  workers=("http://10.128.0.21:8101", "http://10.128.0.22:8102")),
        quota=QuotaConfig(cpu_percent=50.0, period_ms=100),
        monitoring=MonitoringConfig(sampler_interval_s=1.0),
        ssh=SshConfig(user="plb", key_path="~/.ssh/plb"),
    )


class FakeRunner:
    """Records every argv. Replies with the first scripted text whose key is in the command."""

    def __init__(self, replies=None):
        self.calls = []
        self.replies = replies or {}

    def __call__(self, argv):
        self.calls.append(argv)
        command = " ".join(argv)
        return next((text for key, text in self.replies.items() if key in command), "")


def make_backend(replies=None, config_path="config/cloud.toml"):
    runner = FakeRunner(replies)
    return SshBackend(make_config(), Path(config_path), run=runner), runner


def test_a_command_that_hangs_is_stopped_after_two_minutes(monkeypatch):
    seen = {}

    def hang(argv, **kwargs):
        seen.update(kwargs)
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

    monkeypatch.setattr(ssh_backend.subprocess, "run", hang)

    with pytest.raises(RuntimeError, match="ssh plb@10.128.0.21 true did not finish within 120 s"):
        run_command(["ssh", "plb@10.128.0.21", "true"])
    assert seen["timeout"] == 120


def test_ssh_is_registered_next_to_local():
    assert BACKENDS["ssh"] is SshBackend


def test_cpu_stat_text_gives_the_three_counters():
    text = ("usage_usec 81234\nuser_usec 70000\nsystem_usec 11234\n"
            "nr_periods 120\nnr_throttled 37\nthrottled_usec 2500000\n")

    assert parse_cpu_stat(text) == {"nr_periods": 120, "nr_throttled": 37, "throttled_usec": 2500000}


def test_cpu_stat_without_the_throttling_counters_names_the_cpu_controller():
    # cgroup v2 writes nr_throttled only when the cpu controller is on for the unit.
    with pytest.raises(RuntimeError, match="cpu.stat has no nr_throttled; the cpu controller is off for plb-worker.service"):
        parse_cpu_stat("usage_usec 81234\nuser_usec 70000\nsystem_usec 11234\n")


def test_cpu_max_without_a_quota_reads_as_cleared_and_with_one_as_percent_and_period():
    assert parse_cpu_max("max 100000\n") == "cleared"
    assert parse_cpu_max("50000 100000\n") == {"cpu_percent": 50.0, "period_ms": 100}
    assert parse_cpu_max("33300 100000\n") == {"cpu_percent": 33.3, "period_ms": 100}


def test_quota_apply_clear_and_read_back_send_the_exact_commands():
    backend, runner = make_backend({"cpu.max": "50000 100000\n", "cpu.stat": "nr_periods 1\nnr_throttled 0\nthrottled_usec 0\n"})

    backend.apply_quota("w2", 50.0, 100)
    backend.clear_quota("w2")
    quota = backend.verify_quota("w2")
    stat = backend.read_cpu_stat("w2")

    assert runner.calls == [
        W2 + ["sudo -n systemctl set-property --runtime plb-worker.service CPUQuota=50% CPUQuotaPeriodSec=100ms"],
        W2 + ["sudo -n systemctl set-property --runtime plb-worker.service CPUQuota= CPUQuotaPeriodSec="],
        W2 + [f"cat {CGROUP}/cpu.max"],
        W2 + [f"cat {CGROUP}/cpu.stat"],
    ]
    assert quota == {"cpu_percent": 50.0, "period_ms": 100}
    assert stat == {"nr_periods": 1, "nr_throttled": 0, "throttled_usec": 0}


IMPLEMENTATION = Path(__file__).resolve().parents[1]
CONFIG = IMPLEMENTATION / "config" / "cloud.toml"
DISP = SSH + ["plb@10.128.0.20"]
W1 = SSH + ["plb@10.128.0.21"]
SCP = ["scp", "-i", KEY, "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]


def http_backend(replies=None):
    """An SshBackend whose HTTP requests go to a recording fake."""
    requests = []

    def handler(request):
        requests.append(request)
        if request.url.path == "/admin/cpu":
            return httpx.Response(200, json={"cpu_s": 1.5})
        return httpx.Response(200, json={"status": "ok"})

    runner = FakeRunner(replies)
    backend = SshBackend(make_config(), CONFIG, run=runner, transport=httpx.MockTransport(handler))
    return backend, runner, requests


def test_restart_copies_the_config_and_writes_the_run_parameters_before_systemctl_restart():
    backend, runner, _ = http_backend()

    backend.restart("dispatcher", rule="feedback", scenario=2, rate=2.5, run_id="r1-s2-feedback-2.5-a1")
    backend.restart("w1")

    assert runner.calls == [
        SCP + [str(CONFIG), "plb@10.128.0.20:plb/implementation/config/cloud.toml"],
        DISP + ["printf '%s\\n' PLB_CONFIG=config/cloud.toml PLB_PORT=8100 PLB_RULE=feedback PLB_SCENARIO=2 "
                "PLB_RATE=2.5 PLB_RUN_ID=r1-s2-feedback-2.5-a1 > plb-run/plb-dispatcher.env"
                " && sudo -n systemctl restart plb-dispatcher.service"],
        SCP + [str(CONFIG), "plb@10.128.0.21:plb/implementation/config/cloud.toml"],
        W1 + ["printf '%s\\n' PLB_CONFIG=config/cloud.toml PLB_PORT=8101 > plb-run/plb-worker.env"
              " && sudo -n systemctl restart plb-worker.service"],
    ]


def test_flush_writes_the_log_on_the_vm_and_copies_it_to_the_run_folder(tmp_path):
    backend, runner, requests = http_backend()

    backend.flush("w1", tmp_path / "worker-w1.csv")

    assert [(r.url.path, json.loads(r.content)) for r in requests] == [
        ("/admin/flush", {"path": "/home/plb/plb-run/w1.csv"})]
    assert runner.calls == [SCP + ["plb@10.128.0.21:/home/plb/plb-run/w1.csv", str(tmp_path / "worker-w1.csv")]]


def test_a_service_sampler_runs_on_its_vm_and_its_csv_is_copied_when_it_stops(tmp_path):
    backend, runner, _ = http_backend({"nohup": "4321\n"})
    path = tmp_path / "r1-s2-rr-1-a1" / "sampler-w1.csv"  # the run folder is named by run id

    backend.start_sampler("w1", path)
    backend.stop_sampler("w1")

    assert runner.calls == [
        # A sampler left by a crashed run is stopped first. [e] keeps the pattern from
        # matching the shell that runs pkill, whose command line holds the pattern too.
        W1 + ["pkill -u plb -f '[e]xperiments[.]sampler --out [^ ]*/sampler-w1-' || true"],
        # The run id in the file name keeps an old sampler from writing into this run's file.
        # The braces put only the sampler in the background. Without them "cd && nohup ... &"
        # backgrounds a subshell that holds ssh's output open, so ssh never returns, and $!
        # is that subshell, so the kill below would miss the sampler.
        W1 + ["cd plb/implementation && { nohup .venv/bin/python -m experiments.sampler"
              " --out /home/plb/plb-run/sampler-w1-r1-s2-rr-1-a1.csv --interval 1.0"
              " --pid $(systemctl show -p MainPID --value plb-worker.service) > /dev/null 2>&1 & echo $!; }"],
        W1 + ["kill 4321"],
        SCP + ["plb@10.128.0.21:/home/plb/plb-run/sampler-w1-r1-s2-rr-1-a1.csv", str(path)],
    ]


def test_close_stops_the_services_this_backend_started():
    backend, runner, _ = http_backend()
    backend.restart("w1")
    runner.calls.clear()

    backend.close()

    assert runner.calls == [W1 + ["sudo -n systemctl stop plb-worker.service"]]


def test_a_quota_whose_read_back_does_not_match_fails_the_run(tmp_path):
    backend, _, _ = http_backend({**SAME_CPUS, "cpu.max": "max 100000\n"})
    config = make_config()

    assert not run_condition(config, CONFIG, tmp_path, 1, Condition(3, "rr", 1.0), 1, backend)

    rows = list(csv.DictReader(open(tmp_path / "ledger.csv", newline="", encoding="utf-8")))
    assert [row["status"] for row in rows] == ["started", "failed"]
    assert "w2 quota reads cleared" in rows[1]["reason"]


def lscpu(model, cpus=1):
    return f"Architecture:            x86_64\nCPU(s):                  {cpus}\nModel name:              {model}\n"


COMMIT = git_commit(IMPLEMENTATION)
SAME_CPUS = {"10.128.0.21 lscpu": lscpu("AMD EPYC 7B13"), "10.128.0.22 lscpu": lscpu("AMD EPYC 7B13"),
             "rev-parse HEAD": COMMIT + "\n"}


def test_the_pre_flight_check_passes_when_both_workers_have_the_same_cpu_and_every_vm_this_commit():
    backend, runner, _ = http_backend(SAME_CPUS)

    workers = backend.check_workers()

    assert workers == {"w1": {"cpu_model": "AMD EPYC 7B13", "vcpus": 1},
                       "w2": {"cpu_model": "AMD EPYC 7B13", "vcpus": 1}}
    assert runner.calls == [W1 + ["lscpu"], W2 + ["lscpu"], W1 + ["git -C plb rev-parse HEAD"],
                            W2 + ["git -C plb rev-parse HEAD"], DISP + ["git -C plb rev-parse HEAD"]]


def test_the_pre_flight_check_fails_when_a_vm_runs_another_commit():
    # The fake answers with the first key it finds, so the dispatcher's reply comes first.
    backend, _, _ = http_backend({"10.128.0.20 git": "0" * 40 + "\n", **SAME_CPUS})

    with pytest.raises(RuntimeError, match="dispatcher runs commit 0000000"):
        backend.check_workers()


HOSTS = {"10.128.0.20": "dispatcher", "10.128.0.21": "w1", "10.128.0.22": "w2"}
CPU_MAX = "cat /sys/fs/cgroup/system.slice/plb-worker.service/cpu.max"
STAT = "nr_periods 1\nnr_throttled 0\nthrottled_usec 0\n"


def fake_load(config_path, target, folder, condition, round_, run_id, run_length):
    """Stands in for the load generator: an empty generator log and the run parameters."""
    (folder / "generator.csv").write_text("request_id,planned_offset_s,actual_offset_s,send_lag_ms,outcome\n",
                                          encoding="utf-8")
    run = {"run_id": run_id, "rule": condition.rule, "scenario": condition.scenario, "rate": condition.rate,
           "round": round_, "length_s": 30.0, "dropped_window_s": 1.0, "achieved_rate_tolerance": 0.05}
    (folder / "loadgen.json").write_text(json.dumps(run), encoding="utf-8")


def ssh_run(tmp_path, scenario, replies):
    """One run_condition over fake VMs. Returns the run's metadata (None if it failed) and its steps in order.

    Each step is (what, service): set-property, restart, and cpu.max over ssh, health over HTTP.
    """
    runner = FakeRunner({**SAME_CPUS, "cpu.stat": STAT, "nohup": "4321\n", **replies})

    def handler(request):
        runner.calls.append(["GET", request.url.host, request.url.path])
        if request.url.path == "/admin/cpu":
            return httpx.Response(200, json={"cpu_s": 1.5})
        return httpx.Response(200, json={"status": "ok"})

    backend = SshBackend(make_config(), CONFIG, run=runner, transport=httpx.MockTransport(handler))
    finished = run_condition(make_config(), CONFIG, tmp_path, 1, Condition(scenario, "rr", 1.0), 1, backend,
                             load=fake_load)
    steps = []
    for call in runner.calls:
        if call[0] == "GET" and call[2] == "/health":
            steps.append(("health", HOSTS[call[1]]))
        elif call[0] == "ssh":
            service = HOSTS[call[-2].split("@")[1]]
            for what in ("set-property", "systemctl restart", "cpu.max"):
                if what in call[-1]:
                    steps.append((what.removeprefix("systemctl "), service))
    folder = next((tmp_path / "pilot").glob("*/r1-*"))
    metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8")) if finished else None
    return metadata, steps


@pytest.mark.parametrize("scenario, w2_quota", [
    (3, {"cpu_percent": 50.0, "period_ms": 100}),
    (1, "cleared"),
])
def test_the_quota_is_set_before_the_workers_restart_and_read_on_both_once_they_are_healthy(
        tmp_path, scenario, w2_quota):
    # A stopped unit has no cgroup, so cpu.max can only be read once the worker runs again.
    metadata, steps = ssh_run(tmp_path, scenario, {
        f"10.128.0.22 {CPU_MAX}": "50000 100000\n" if scenario == 3 else "max 100000\n",
        f"10.128.0.21 {CPU_MAX}": "max 100000\n"})

    assert steps[:8] == [("set-property", "w2"), ("restart", "w1"), ("restart", "w2"), ("health", "w1"),
                         ("health", "w2"), ("cpu.max", "w1"), ("cpu.max", "w2"), ("restart", "dispatcher")]
    assert metadata["quota"] == {"w1": "cleared", "w2": w2_quota}


def test_a_quota_left_on_worker_1_fails_the_run(tmp_path):
    metadata, _ = ssh_run(tmp_path, 1, {CPU_MAX: "50000 100000\n"})

    rows = list(csv.DictReader(open(tmp_path / "ledger.csv", newline="", encoding="utf-8")))
    assert metadata is None
    assert "w1 quota reads {'cpu_percent': 50.0, 'period_ms': 100}, expected cleared" in rows[-1]["reason"]


@pytest.mark.parametrize("w2_lscpu", [lscpu("Intel Xeon Platinum 8273CL"), lscpu("AMD EPYC 7B13", cpus=2)])
def test_the_pre_flight_check_fails_when_the_workers_cpu_model_or_count_differ(w2_lscpu):
    backend, _, _ = http_backend({"10.128.0.21 lscpu": lscpu("AMD EPYC 7B13"), "10.128.0.22 lscpu": w2_lscpu})

    with pytest.raises(RuntimeError, match="workers differ"):
        backend.check_workers()
