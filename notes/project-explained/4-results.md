# 4. What has run so far

## Main runs (23 and 24 December)

180 runs on the team PC testbed, then 62 of them again because other programs had slowed the PC. The full story is in `paper/draft.md`, the numbers in `results/main/analysis/report.md` and `results/main-quiet/analysis/report.md`.

- One slowed worker: round-robin is the worst rule. At 16.6 requests per second its p95 is 825 ms, the other three are at 306 to 329 ms. At 29.9 it loses about 14% of the requests.
- Feedback against least unfinished requests: no clear difference in the first analysis. In the second (quiet PC), feedback is about 30 ms faster once (slowed worker, light load) and about 3 ms slower once (equal workers, light load).
- Cost of feedback: about half a microsecond per request and a few probes.
- Why counting unfinished requests works: the slowed worker finishes later, so it holds more unfinished requests and gets fewer new ones.

বাংলায়: একটা worker ধীর হলে round-robin সবচেয়ে খারাপ। Feedback rule-এর খরচ খুব কম, কিন্তু শুধু unfinished request গুনলেই প্রায় একই ফল পাওয়া যায়।

Everything below ran earlier on a Windows laptop. These numbers show the code works. They say nothing about which rule is better.

## Tests

193 passed in 49.97 s (16 Dec, commit `d125620`, Python 3.12.12).

## One demo run, followed request by request

Folder: `implementation/local/demo-check/pilot/scenario-2-mixed/r0-s2-feedback-2-a1/`. Scenario 2, feedback rule, 2 requests per second, 30 s.

Warm-up gave each worker a first estimate (3 medium images each):

| Worker | Image times (ms) | Estimate after each (ms) |
|---|---|---|
| w1 | 74.9, 32.4, 31.3 | 74.9, 66.4, 59.4 |
| w2 | 72.5, 32.2, 32.3 | 72.5, 64.4, 58.0 |

Then the first request, `r00000`, a large image:

- Both workers had 0 unfinished. Scores: w1 = 1 × 59.4 = 59.4, w2 = 1 × 58.0 = 58.0. So w2.
- Choosing took 20,500 ns.
- w2 worked on it for 120.4 ms. The generator saw 248.1 ms in total. The rest is sending the image there and back.
- w2's estimate moved to 0.8 × 58.0 + 0.2 × 120.4 = 70.5 ms.

The whole run:

| Measure | Value |
|---|---|
| Requests sent / succeeded | 60 / 60 |
| Measured (after the first 5 s) | 44 |
| p95 | 160.7 ms (small 32.4, medium 63.1, large 177.0) |
| Throughput | 1.76 per s, the same as planned for that window |
| Probes | 3 |
| Largest send delay | 17.8 ms |

Image times in this run: small about 5 ms, medium about 31 ms, large about 119 ms.

What the log shows: at this light load both queues were almost always empty (57 of 60 requests). Then the score is just the estimate, so the rule follows whichever worker's last images were smaller. One large image made w2 look slow, and the next 9 requests went to w1. The (unfinished + 1) part only mattered once (`r00026`: w2 had 1 waiting, so (1 + 1) × 51.15 = 102.3 lost to w1's 65.7). The workers are equal here, so no harm, but the paper must say the estimate mixes image size with worker speed.

## Laptop rounds (12 Dec)

Folder: `implementation/local/results-rounds/`. Short 5-second runs of all 36 conditions, made only to test the analysis code.

- 138 runs started, 78 finished, 60 failed.
- Rounds 1 and 2 finished all 36. Round 3 finished 6.
- All 60 failures are in round 3, with Windows error 0xC0000142: the laptop could no longer start new programs (even `git` failed). Not a bug in our code.
- Each failed condition was retried once at the end of the round, as designed.
- Result: no clear difference anywhere, and H1 to H3 "unclear". Expected, because a comparison needs 5 runs per condition and these had 2 or 3.
- Dispatcher CPU time reads 0 or 1/64 s steps: the Windows clock is too coarse for such short runs.

## What this means

- The pipeline works end to end: run, logs, summary, analysis, plots.
- The real numbers came later, from the main runs at the top of this page.

বাংলায়: Laptop-এ test আর একটা demo run চলেছে, সব ঠিকমতো কাজ করছে। Round 3-এর failure laptop-এর সমস্যা, code-এর না। কোন rule ভালো, সেটা উপরের main runs থেকে জানা যায়।
