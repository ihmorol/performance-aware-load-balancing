# 3. The code

Python 3.12, FastAPI (web services), HTTPX (HTTP client), Pillow (images), psutil (CPU and RAM). About 3,700 lines of code and 2,700 lines of tests. Paths start at `implementation/`.

## The files

| File | Lines | Job |
|---|---|---|
| `dispatcher/rules.py` | 76 | The four rules. Know this one by heart |
| `dispatcher/app.py` | 289 | Receives a request, asks the rule, forwards it, logs it |
| `worker/app.py`, `worker/imaging.py` | 170, 18 | A queue and the image work |
| `experiments/schedule.py`, `experiments/loadgen.py` | 75, 203 | Plans the requests and sends them |
| `plb/summary.py` | 138 | Turns one run's logs into its numbers |
| `experiments/orchestrate.py` | 325 | Runs one run, or a round of 36 |
| `experiments/local_backend.py`, `experiments/ssh_backend.py` | 171, 194 | Start and stop services on a laptop, or on the VMs |
| `plb/config.py`, `config/dev.toml` | 284, 69 | One config file and its checks |
| `plb/protocol.py`, `plb/rows.py`, `plb/images.py` | 35, 53, 125 | Shared names, log columns, the image set |
| `experiments/sampler.py`, `experiments/versions.py` | 69, 104 | CPU and RAM every second; machine details |
| `experiments/pilot.py` | 575 | Tools that measure the open values before the main runs |
| `experiments/analysis/` | 506 | From all runs to tables, H1 to H3, and plots |
| `setup/` | | systemd units, sudo rule, deploy script for the VMs |

## One request, from start to end

1. The orchestrator writes "started" in the ledger (`orchestrate.py:119`).
2. Scenario 3: it puts the CPU quota on worker 2. Otherwise it removes it (`orchestrate.py:134`).
3. It restarts both workers, then the dispatcher with the run's rule (`orchestrate.py:149`). The restart is the reset: nothing carries over from the last run.
4. The dispatcher sends 3 warm-up images to each worker. Their times give each worker a first speed estimate (`app.py:171`).
5. The load generator builds the schedule from a seed and sends each request at its planned time (`loadgen.py:43`).
6. The dispatcher reads the image, takes a snapshot of both workers, and asks the rule (`app.py:140`).
7. It adds 1 to that worker's unfinished count and forwards the image (`app.py:104`).
8. The worker puts it in its queue, or answers 503 if the queue is full (`worker/app.py:90`).
9. The worker resizes the image and times only that work (`worker/app.py:127`).
10. The dispatcher takes 1 off the count, updates the speed estimate, and writes a log row (`app.py:117`, `131`, `148`).
11. The load generator records the response time: reply time minus planned send time (`loadgen.py:74`).
12. After the last request, the orchestrator collects all logs, writes `metadata.json` and `summary.json`, and writes "finished" (`orchestrate.py:168` to `209`).

## dispatcher/rules.py: the four rules

Every rule gives each worker a score, and the lower score wins. Shortened from lines 29 to 39:

```python
def select(rule, workers, state):
    if rule == "rr":
        return _lower((0, 0), state)                     # always a tie, so they take turns
    if rule == "wrr":
        return _smooth_weighted(state)                   # fixed weights
    if rule == "lur":
        return _lower((workers[0].unfinished, workers[1].unfinished), state)
    if rule == "feedback":
        return _lower((_feedback_score(workers[0]), _feedback_score(workers[1])), state)
```

- Lines 29 to 39, `select()`: the one entry point. It uses no network and no clock, so tests call it directly and its time can be measured alone.
- Lines 50 to 54, feedback score: `(unfinished + 1) * estimate_ms`. The + 1 is the new request. The result is roughly "how long until this worker finishes", in ms.
- Lines 57 to 62, the estimate: the first time sets it; after that, `new = 0.8 × old + 0.2 × newest` (with the development value 0.2). Starting from 0 would make it far too low after warm-up.
- Lines 65 to 76, ties: equal scores go to the worker not picked last time, and the first tie goes to w1. Without this, two idle workers under least unfinished requests would always send to w1.
- Lines 42 to 47, weighted round-robin: each pick, every worker adds its weight to a running total; the larger total wins and pays back the sum of the weights. With 3:1 the order is w1, w2, w1, w1, repeating. This is the method Nginx uses.

## dispatcher/app.py: the forwarding path

All four rules share this file. Only the `select()` call on line 144 depends on the rule, so the comparison is fair. Shortened from lines 104 to 118:

```python
        worker.unfinished += 1
        try:
            reply = await asyncio.wait_for(client.post(...), timeout=D)
        except TimeoutError:
            return Result(TIMEOUT, None)
        except Exception:
            return Result(ERROR, None)
        finally:
            worker.unfinished -= 1
```

- Lines 104 to 118: the count goes up before sending and always comes back down, whatever happens: success, full queue, expired, error or timeout. D is the time limit (10 s in development).
- Lines 120 to 129: 503 means "rejected" (worker queue full). 504 with "expired" means the worker skipped it. A reply without a processing time is an error. Nothing is ever retried, so no rule gets a second chance.
- Line 131: only a successful reply updates the speed estimate, using the worker's own measured image time. Queue and network time are left out.
- Lines 140 to 145: the snapshot of both workers is taken before the choice, and `select()` is timed in nanoseconds. That time is the "cost of choosing".
- Lines 148 to 168: one log row per request, with what the rule saw. So any choice can be checked by hand later.
- Lines 171 to 179, warm-up: the same medium image, 3 times to each worker, for every rule. The dispatcher only reports healthy after this.
- Lines 181 to 196, probes (feedback rule only): if a worker has had no reply for T seconds (5 s in development) and nothing unfinished, send it one small image. Otherwise a worker the rule stopped using would never get a fresh estimate. Probes are counted as a cost.
- Lines 233 to 239: the probe clock starts at the first real request, not at warm-up.
- Lines 259 to 262: `/admin/cpu` returns the dispatcher's CPU time, read at the start and end of each run.

Two requests can't both see an old count: Python's asyncio runs one piece of code at a time, and nothing waits between the choice (line 144) and the count going up (line 104).

## worker/app.py and worker/imaging.py

- `imaging.py`: open the JPEG, resize to half width and height (LANCZOS), save at quality 80. Same work for every request; only the image size changes the cost.
- Line 60: a queue that holds C waiting requests (4 in development).
- Line 61: one consumer, so one image at a time. That matches a 1 vCPU machine.
- Lines 90 to 93: queue full means 503 at once. Overload shows up as rejections, not endless waiting.
- Lines 121 to 125: if a request waited longer than its time budget, skip it and answer "expired". The dispatcher has already given up on it.
- Line 127: the image work runs in a thread, so the worker keeps accepting requests meanwhile.
- Lines 167 to 170: only the image work is timed. That time goes back in the `X-Processing-Ms` header.
- `/health` does no image work, so checks never slow a run.

## Load generator: schedule.py and loadgen.py

- `schedule.py:31` to `36`: the seed is base seed + scenario + rate + round. The rule is not in it, so all four rules get the same requests at the same times.
- `schedule.py:48`: the gap to the next request is random (exponential), which gives Poisson arrivals: random moments at a set average rate.
- `schedule.py:61` to `65`: scenario 1 uses only medium images; scenarios 2 and 3 use 40% small, 40% medium, 20% large.
- `loadgen.py:85`: one task per request, all started at once. Each sleeps until its own time and sends, whether or not earlier replies came back. That is open loop.
- `loadgen.py:74`: response time = reply time − planned send time. If the generator sends late, the delay counts against the system.
- `loadgen.py:89` to `95`: never send early. Windows timers are coarse, so it sleeps again if it woke too soon.
- All times come from the generator's clock. Other logs join by request id, so the VMs' clocks never need to agree.

## plb/summary.py: one run's numbers

- Lines 24 to 28, p95 by nearest rank: sort the times, take position ceil(0.95 × n). With 44 values that is the 42nd. Easy to check by hand.
- Line 44: requests planned in the first W seconds (5 s in development) are left out, while queues settle.
- Lines 45 to 46: response times use successful requests only; failures are counted by type.
- Lines 59 to 62: the run is flagged if the requests actually sent differ from the planned ones by more than 5%. A flagged run is kept and reported, never deleted.
- Lines 65 to 84: probe count, mean choice time, dispatcher CPU seconds, and the throttling counters for each worker.

## experiments/orchestrate.py: running the experiment

- Lines 105 to 210: the eight steps of a run (shown above). Any error writes "failed" with the reason, and all services are stopped.
- Line 131: a run folder can't be reused. Raw files are never overwritten.
- Lines 213 to 229: the 36 conditions, shuffled with a seed per round (Abedi and Brecht). The order is saved to a file.
- Lines 232 to 262: a stopped round can be restarted with the same command; finished runs are skipped. A failed run is tried once more at the end of the round. Both attempts stay in the ledger.
- Line 297: the config is checked before anything starts.

## The two backends

- `local_backend.py`: runs everything as processes on one machine. It can't set a CPU quota, so laptop runs say nothing about scenario 3.
- `ssh_backend.py`: runs the services on the VMs with `ssh` and `scp` only, so any cloud works. Before each run it checks that both workers have the same CPU model and that every VM runs the same commit (lines 166 to 180).
- `ssh_backend.py:182` to `188`: the quota is `systemctl set-property --runtime plb-worker.service CPUQuota=X% CPUQuotaPeriodSec=Yms`. It disappears at reboot.
- `ssh_backend.py:37` to `40`: reads `nr_throttled` (how often the worker was paused) before and after each run. It should rise only in scenario 3.

## Config: plb/config.py and config/dev.toml

- One TOML file holds every value that can be tuned. Unknown keys are refused (line 230).
- `stage = "pilot"` allows unset values. `stage = "main"` refuses to start if any value is unset, if the config isn't committed, or if any code has uncommitted changes (lines 179 to 213).
- Every run records the git commit and the config's SHA-256 hash. So every number can be traced to exact code and settings, and nobody can change settings after seeing results without it showing.
- `dev.toml` values are for development only. The pilot sets the real ones.

## Small helpers

- `plb/protocol.py`: header names (`X-Request-Id`, `X-Budget-Ms`, `X-Processing-Ms` and so on) and outcome words (success, rejected, expired, timeout, error).
- `plb/rows.py`: the column names of the three logs, in one place.
- `plb/images.py`: draws each image from a seed (gradient, shapes, noise). The same seed gives the same bytes on every machine. 5 images per size in development.
- `experiments/sampler.py`: CPU, process CPU, RAM and CPU steal (time the cloud gave to other customers), once a second.
- `experiments/versions.py`: records provider, machine type, CPU, OS, kernel and package versions of each VM, for the paper.
- `setup/`: the systemd units, a sudo rule that allows only the few commands needed, and `deploy.sh`, which copies the exact commit to each VM.

## experiments/pilot.py: measuring the open values

| Step | Decides |
|---|---|
| `images` | The three size classes, by measured time. With `--quota`: the time limit D = (C + 1) × large-image p95 on the slowed worker |
| `estimates` | The EWMA weight (0.1, 0.2 or 0.3), the warm-up count, the dropped window W |
| `calibrate` | Weighted round-robin weights: each worker's share of measured throughput, as a small ratio such as 3:1 (Aslanpour). Also total capacity |
| `sweep` | Checks capacity through the dispatcher; helps pick the three rates |
| `quota-check` | That the quota really pauses worker 2 |
| `bottleneck` | That the generator and dispatcher are not overloaded at the top rate |
| `send-accuracy` | Whether busy-waiting before each send is needed |
| `spread` | How far apart five runs of one condition are |
| `dry-run` | All 36 conditions once with the final config: PASS or FAIL |

None of these has run on the cloud yet.

## experiments/analysis/: from runs to answers

- Takes every finished run from the ledger and recomputes it from its raw files.
- For each condition: number of runs, median, min and max of each metric.
- `compare()` (lines 113 to 125): fewer than 5 runs on either side gives "unknown". Otherwise "clear" only if the ranges don't overlap.
- `hypotheses()` (lines 154 to 241): turns the comparisons into held, not held, or unclear for H1 to H3, by rules fixed on 24 Nov.
- Writes `conditions.csv`, `comparisons.csv`, `overhead.csv`, two kinds of plots, and `report.md`.

## The tests

193 tests in `tests/`. The most important:

- `test_rules.py` (14): each rule on the defense guide examples A, B and C, turn-taking, weights 3:1, ties, the EWMA math.
- `test_dispatcher.py` (17): the real dispatcher with fake workers: count back to 0 after every outcome, one log row per request, no retries, warm-up the same for all rules, probes only when they should.
- `test_worker.py` (10): real image work, 503 when full, expired requests skipped, no caching.
- `test_loadgen.py` (15) and `test_schedule.py` (5): open loop, response time from the planned time, same schedule for every rule.
- `test_summary.py` (24) and `test_analysis.py` (11): p95, the window, the rate flag, the clear-difference rule, H1 to H3.

বাংলায়: সব rule একই পথে request পাঠায়, শুধু `select()` আলাদা। Worker শুধু ছবির কাজের সময় মাপে, dispatcher সেটা দিয়ে speed estimate রাখে। Generator উত্তরের জন্য অপেক্ষা করে না। Orchestrator প্রতিটা run একই ধাপে চালায় আর সব log জমা রাখে।
