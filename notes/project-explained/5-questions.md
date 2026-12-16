# 5. Questions and answers

## About the idea

| Question | Answer |
|---|---|
| Is your rule new? | No. It is shortest expected delay (SED), with the speed measured during the run (Selen 2016, Gardner 2021). L3 (2024) is the closest real system |
| Then what is new? | The comparison: all four rules in every scenario, p95 per run and per image size, five shuffled rounds, and the cost of monitoring measured |
| Why not use a simulator? | Most studies do (Devi 2024). A simulator leaves out real costs: dispatcher CPU and how a CPU quota pauses a worker |
| Why expect no difference in scenarios 1 and 2? | With equal workers SED picks like least unfinished requests (H1) |
| Why a CPU quota and not a slower machine? | Both workers must be the same machine type for a fair test. We call worker 2 "quota-limited", not "slower", because a quota pauses it in bursts |

## About the method

| Question | Answer |
|---|---|
| Why five runs? | Papadopoulos 2021 asks to fix the number of repeats in advance and report the spread. We fixed five before any run |
| Why shuffle the order? | Cloud speed changes over time. Running one rule's runs back to back made a system look up to 37.8% different from itself (Abedi 2017) |
| Why doesn't the generator wait for replies? | A waiting client sends less when the system is slow, and hides the slow requests (Lancet 2019) |
| Why no t-test? | We chose a simpler, stricter rule before any run: clear only if the five-run ranges don't overlap. The paper will say this differs from Papadopoulos |
| Isn't the rule too strict? | It can miss a small real difference. We prefer that to claiming one that isn't there |
| Why drop the first seconds? | Queues and estimates are still settling |
| Where do the weights come from? | Each worker's measured throughput, as in Aslanpour 2024. In scenario 3 this gives weighted round-robin advance knowledge of the slow worker; the paper says so |

## About the code

| Question | Answer |
|---|---|
| Where is the algorithm? | `dispatcher/rules.py`, `select()` on line 29. Each rule is one to six lines |
| Are all rules treated the same? | Yes. One forwarding path; only the `select()` call differs |
| How does the dispatcher know speed? | The worker times only the image work and sends it back; the dispatcher keeps an EWMA |
| What if a worker is never chosen? | Under the feedback rule it gets a small probe after T seconds idle |
| Do you retry failed requests? | No. A retry would hide failures and favour some rules |
| Can settings change after seeing results? | In the main stage the code and config must be committed, and every run records the commit and config hash |
| Has it run on the cloud? | No. Only on a laptop. The cloud account is the blocker |

## Weak points to be ready for

- At light load in scenario 3, round-robin sends half the images to the slow worker. A speed-aware rule may win even there, which would go against H3. Abdul Jaleel 2022 (p. 41) says at light load you would like to use only the fast servers. It depends on how the quota treats short jobs; the pilot will show it.
- The speed estimate mixes image size with worker speed (see `4-results.md`). A small probe image can make a worker look fast for a while.
- The worker stamps a request's arrival before its upload finishes, so queue wait includes upload time.
- On `main`, the quota is read back while worker 2 is stopped, which would fail on the VMs. Open pull request #27 fixes it, along with a few other things found in review.

## Fix on the slides before presenting

The deck and the video (`video/src/content.ts`) were made before the list went from 30 papers to 16.

- Slide 4: "30 papers read, 27 PDFs, 18 summaries" should say the searches found 30 and we kept 16.
- Slide 5: drop Tahir, Horus, Faridah, Lohumi and Ugedal from the groups. The footer should name The Tail at Scale and Join-Idle-Queue, not Sparrow and Maglev.
- Slide 6: "51% of 63 reviewed studies used CloudSim" is better as "in a review of 63 studies, CloudSim was 51% of the tools used" (Devi 2024, p. 52).
- Slide 7, gap table: remove the Faridah row. L3 repeats should be 3, not 2 (L3 paper, p. 11).
- Slide 8: the Ugedal line goes. The throttling counters stay; they are our own check.

বাংলায়: সম্ভাব্য প্রশ্ন আর ছোট উত্তর। দুর্বল দিকগুলো আগে থেকে জেনে রাখো, আর slide 6 ও 7-এর দুইটা ভুল ঠিক করে নাও।
