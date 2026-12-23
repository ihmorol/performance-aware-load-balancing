# Live demo on the team PC testbed

Copy each block in order. Every block says which window it goes in and which shell it is. PowerShell blocks run on Windows. Bash blocks run only after you have entered the VM or the generator, and the prompt tells you where you are:

| Prompt | Where you are |
|---|---|
| `PS E:\...>` | Windows PowerShell |
| `ubuntu@plb-host:~$` | Inside the Multipass VM |
| `plb@plb-gen:~/plb/implementation$` | Inside the generator container, where the runs start |

If you get "sudo is not recognized", you pasted a bash block into PowerShell. Go back one step.

Every command below was tested on 2026-12-17. The expected output shown is from those test runs. These are short demo runs, not experiment results.

## 0. Before the meeting (2 minutes)

### Window A (PowerShell): check the VM is running

```powershell
multipass list
```

`plb-host` should say `Running`. If it says `Stopped`:

```powershell
multipass start plb-host
```

### Windows B, C and D (PowerShell): live service logs

Open three more PowerShell windows (or Windows Terminal panes, Alt+Shift+D). Paste one line in each. They keep running and print every service start and stop during the demo.

Window B, dispatcher:

```powershell
multipass exec plb-host -- sudo lxc exec plb-disp -- journalctl -u plb-dispatcher -f -n 3
```

Window C, worker 1:

```powershell
multipass exec plb-host -- sudo lxc exec plb-w1 -- journalctl -u plb-worker -f -n 3
```

Window D, worker 2:

```powershell
multipass exec plb-host -- sudo lxc exec plb-w2 -- journalctl -u plb-worker -f -n 3
```

### Window E (PowerShell, then bash): live CPU of every machine

```powershell
multipass shell plb-host
```

```bash
htop
```

htop shows the VM's 8 CPUs. Each container owns one: `plb-gen` CPU 0, `plb-disp` CPU 2, `plb-w1` CPU 4, `plb-w2` CPU 6 (htop may count from 1, so 1, 3, 5, 7). During a run you can watch those bars rise. In scenario 3, worker 2's bar stays capped near 50% because of the CPU quota. Press `q` to quit.

The services write no line per request (that would add work to every measurement), and they save their CSV logs when they stop. So the per-request log is printed right after each run, in part 3.

## 1. Show the testbed (window A, PowerShell)

The four machines:

```powershell
multipass exec plb-host -- sudo lxc list
```

Expected: `plb-disp` 10.128.0.20, `plb-gen` 10.128.0.10, `plb-w1` 10.128.0.21, `plb-w2` 10.128.0.22, all `RUNNING`.

Each one pinned to its own core:

```powershell
foreach ($c in "plb-gen","plb-disp","plb-w1","plb-w2") { "$c pinned to CPU " + (multipass exec plb-host -- sudo lxc config get $c limits.cpu) }
```

The test network has no internet, so nothing from outside can land in a run. This should fail with a timeout or "could not resolve":

```powershell
multipass exec plb-host -- sudo lxc exec plb-gen -- curl -sS -m 5 https://github.com
```

## 2. Enter the generator (window A)

PowerShell:

```powershell
multipass shell plb-host
```

Now the prompt is `ubuntu@plb-host`. Bash:

```bash
sudo lxc exec plb-gen -- sudo -u plb -H bash
```

Now the prompt is `plb@plb-gen`. Paste this setup block once. It goes to the code folder, makes an empty demo folder, and defines `table`, which prints one line per run:

```bash
cd ~/plb/implementation
R=/tmp/demo-live; rm -rf $R
table() {
  printf '%-24s %6s %6s %10s %7s\n' run to_w1 to_w2 p95_ms failed
  for d in $R/pilot/scenario-*/*/; do
    w1=$(awk -F, 'NR>1 && $8==0 && $9==0 && $10=="w1"' $d/dispatcher.csv | wc -l)
    w2=$(awk -F, 'NR>1 && $8==0 && $9==0 && $10=="w2"' $d/dispatcher.csv | wc -l)
    printf '%-24s %6s %6s %10s %7s\n' $(basename $d) $w1 $w2 $(python3 -c "import json,sys; s=json.load(open(sys.argv[1])); print(s['p95_all_ms'], sum(s['failures'].values()))" $d/summary.json)
  done
}
```

The code and config the demo uses:

```bash
git log --oneline -1
cat config/cloud.toml
```

## 2b. End-to-end check: one request through every log (window A, bash in plb-gen, about 25 s)

This is the clearest proof that the whole chain works. One run, then follow one request, `r00010`, through the log of every machine.

```bash
.venv/bin/python -m experiments.orchestrate run --backend ssh --config config/cloud.toml --scenario 3 --rule feedback --rate 4 --round 0 --run-length 10 --results $R
```

Watch windows B, C and D during the run: the orchestrator restarts both workers, then the dispatcher with the feedback rule, then sends the requests.

```bash
cd $R/pilot/scenario-3-degraded-worker/r0-s3-feedback-4-a1 && ls
for f in schedule.csv generator.csv dispatcher.csv worker-w1.csv worker-w2.csv; do echo; echo "== $f"; head -1 $f; grep -h r00010, $f; done
cat $R/ledger.csv
cd ~/plb/implementation
```

The output of the test on 2026-12-17, and how to read it:

```
== schedule.csv        (planned by the generator before sending)
r00010,3.042426,medium-00,medium
== generator.csv       (plb-gen: sent 1.36 ms late, success, 50.807 ms response, went to w1)
r0-s3-feedback-4-a1,r00010,medium-00,medium,3.042426,3.043786,1.360,200,success,50.807,w1,42.935,63671
== dispatcher.csv      (plb-disp: both queues empty, estimate w1 63.2 ms vs w2 104.5 ms, so w1; choosing took 11,372 ns)
r0-s3-feedback-4-a1,feedback,3,4.0,r00010,medium-00,medium,0,0,w1,0,0,63.223,104.505,11372,42.935,200,success,46.247
== worker-w1.csv       (plb-w1: waited 0.844 ms in the queue, image work 42.935 ms)
r00010,1797505915.328356,0.844,42.935,done
== worker-w2.csv       (empty for this request: it never went to w2)
```

The times nest: the worker spent 42.9 ms on the image, the dispatcher saw 46.2 ms, and the generator saw 50.8 ms. Each hop adds a little network and queue time. The ledger shows the run `started`, then `finished`.

The formal end-to-end check is the pilot's `dry-run` step. It runs all 36 conditions once and prints PASS only if every run finished and every generator row joins a dispatcher row. With 10 s runs it takes about 15 minutes, so it isn't part of this demo:

```bash
.venv/bin/python -m experiments.pilot dry-run --backend ssh --config config/cloud.toml --run-length 10 --results $R
```

## 3. The pilot steps, live (window A, bash in plb-gen)

The pilot measures the values the main runs need before they start. Each step prints its own table at the end. The demo writes to `/tmp/demo-live`, so it never mixes with the real pilot data.

### Image classes (about 6 s)

Times every image alone on worker 1, to check that small, medium and large are really different sizes of work.

```bash
.venv/bin/python -m experiments.pilot images --backend ssh --config config/cloud.toml --repeats 3 --results $R
```

Expected, close to: small 5.5 ms, medium 31.4 ms, large 127.1 ms (median of medians).

### Quota check (about 45 s)

One scenario 3 run. Worker 2 gets a CPU quota of 50% per 100 ms, which makes it the slow worker. Watch window D (worker 2 restarts) and htop (CPU 6 capped).

```bash
.venv/bin/python -m experiments.pilot quota-check --backend ssh --config config/cloud.toml --results $R
```

Expected: `nr_throttled` change 0 on w1 and about 13 on w2, then "the quota is active".

### Rate sweep (about 75 s)

Three short runs at rising load, to find where the system starts to struggle.

```bash
.venv/bin/python -m experiments.pilot sweep --backend ssh --config config/cloud.toml --scenario 2 --rates 2 6 10 --step-length 10 --results $R
```

Expected: all requests succeed, achieved rate close to offered, p95 roughly 180 to 280 ms.

## 4. The rules side by side (window A, bash in plb-gen, about 80 s)

Scenario 3 (mixed images, worker 2 slowed), 12 requests per second, 10 s per run, the same request schedule for every rule. Weighted round-robin is left out here because its weights are still the 1:1 placeholder, so it would behave exactly like round-robin.

```bash
for rule in rr lur feedback; do .venv/bin/python -m experiments.orchestrate run --backend ssh --config config/cloud.toml --scenario 3 --rule $rule --rate 12 --round 0 --run-length 10 --results $R; done
```

Windows B, C and D show all three services restart before each run. That restart is the reset between runs.

Then compare where the requests went:

```bash
table
```

If you ran part 2b, its run shows up as an extra row, `r0-s3-feedback-4-a1`, at 4 requests per second. From the test run on 2026-12-17 (one 10 s run each, so not a result):

```
run                       to_w1  to_w2     p95_ms  failed
r0-s3-feedback-12-a1         78     37     337.42       0
r0-s3-lur-12-a1              61     54    444.286       0
r0-s3-rr-12-a1               58     57        inf       8
```

What to say: round-robin splits evenly and the slow worker's queue fills up, so 8 requests were rejected (p95 counts them as slower than any success, so it shows `inf`). Least unfinished requests sends a bit less to w2. The feedback rule sees w2's processing time and sends it about a third of the requests. Whether this holds up is what the main runs, with 5 rounds per condition, will show.

The per-request log of the dispatcher, with what the rule saw at each choice:

```bash
cut -d, -f5,7,10-14,16,18 $R/pilot/scenario-3-degraded-worker/r0-s3-feedback-12-a1/dispatcher.csv | column -s, -t | head -40
```

The columns are request, image size, chosen worker, unfinished requests on w1 and w2, speed estimate of w1 and w2 in ms, the worker's processing time, and outcome. The first 6 rows are the warm-up (3 images to each worker).

The full numbers of one run:

```bash
cat $R/pilot/scenario-3-degraded-worker/r0-s3-feedback-12-a1/summary.json
```

Point at `p95_all_ms`, `throughput`, `failures`, `mean_select_ns` (time to choose, in ns), `probe_count`, and `throttling` (w2's `nr_throttled` rises).

All files of one run:

```bash
ls $R/pilot/scenario-3-degraded-worker/r0-s3-feedback-12-a1/
```

To repeat part 4, paste the setup block of part 2 again first. A run folder can't be reused.

## 5. The real pilot results from last night

The pilot ran on this testbed on 2026-12-17 between 01:41 and 02:41 UTC. The data are in `results/pilot/`, and the write-up is `notes/pilot-2026-12-17.md`. The folders are also inside plb-gen:

```bash
ls ~/plb/results/pilot
```

Main findings, from `notes/pilot-2026-12-17.md`:

- The first attempt found the two workers sharing one physical core, which made each about 2.2 times slower (a medium image took 71 to 74 ms instead of 31.5 ms). The VM was rebuilt with a core for each container, and the data from before the fix are not used.
- Image classes: small 4.9 ms, medium 31.1 ms, large 124.0 ms (medians), clearly apart.
- Quota check: `nr_throttled` rose by 12 on w2 and 0 on w1, so the slowdown hits the right worker.
- Capacity (provisional): about 61 requests per second in scenario 1, 45 in scenario 2, 33 in scenario 3. Calibrated weights 1:1, 1:1 and 2:1.
- With queue capacity C = 4, rejections start near 70% of capacity, so the team still has to choose C and the three rates.
- Spread: five 60 s runs of one condition gave a p95 from 244.2 to 302.7 ms, so one run per condition is not enough. That is why each condition runs 5 times.

## 6. What runs next (do not run now)

After the team freezes the pilot values in `config/cloud.toml` and `notes/decisions.md`, set `stage = "main"`, then the dry run, then 5 rounds of all 36 conditions (3 scenarios × 4 rules × 3 rates), each about 30 s:

```bash
.venv/bin/python -m experiments.pilot dry-run --backend ssh --config config/cloud.toml --run-length 10
.venv/bin/python -m experiments.orchestrate round --backend ssh --config config/cloud.toml --round 1
.venv/bin/python -m experiments.analysis --help
```

## 7. Leave

In window A, type `exit` twice (plb-gen, then plb-host). In window E, press `q`, then type `exit`. In windows B, C and D, press Ctrl+C. The containers keep running, which is fine.

## If something goes wrong

- "sudo is not recognized" or "cd: cannot find path": a bash block went into PowerShell. Run `multipass shell plb-host` first.
- A run fails because the run folder exists: paste the setup block of part 2 again.
- Ctrl+C during a run is safe. The next run restarts every service anyway.
- If the live demo fails, walk through the request in `notes/project-explained/4-results.md` and the tables in `notes/pilot-2026-12-17.md`.
