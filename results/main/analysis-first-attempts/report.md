# Analysis of the main runs

Generated 2026-12-24 06:42 from `E:\University\12th_trimester\cloud\project\results\main` by commit bd3dedd. 180 runs in 36 conditions.

## Runs

- Runs came from 1 commit(s): cfd331c.
- Warning: this is a check, not the result: it uses each run's first finished attempt, even if it was thrown out.
- Conditions with fewer than 5 runs: 0.
- Runs flagged for missing their planned rate (kept, as the plan says): 0.
- Runs flagged for a send lag above run.max_send_lag_ms (kept, as the plan says): 10 (r1-s1-rr-55.2-a1, r2-s1-lur-30.7-a1, r2-s1-lur-55.2-a1, r2-s2-feedback-22.3-a1, r2-s2-lur-40.1-a1, r2-s3-feedback-16.6-a1, r2-s3-wrr-16.6-a1, r2-s3-lur-29.9-a1, r2-s3-rr-29.9-a1, r3-s2-lur-13.4-a1).
- Runs flagged for CPU steal above monitoring.steal_flag_percent (kept): 0.
- Runs left out because files are missing: 0.
- Attempts not kept (failed, cut off with no end row, or thrown out): 21:
  - r3-s3-feedback-16.6-a1: not the first finished attempt
  - r2-s3-feedback-16.6-a2: not the first finished attempt
  - r2-s1-wrr-18.4-a2: not the first finished attempt
  - r2-s2-feedback-22.3-a2: not the first finished attempt
  - r2-s3-rr-29.9-a2: not the first finished attempt
  - r2-s3-rr-10-a2: not the first finished attempt
  - r2-s3-wrr-16.6-a2: not the first finished attempt
  - r2-s3-lur-29.9-a2: not the first finished attempt
  - r2-s3-feedback-16.6-a3: not the first finished attempt
  - r2-s1-wrr-18.4-a3: not the first finished attempt
  - r2-s2-feedback-22.3-a3: not the first finished attempt
  - r2-s3-rr-29.9-a3: not the first finished attempt
  - r2-s3-rr-10-a3: not the first finished attempt
  - r2-s3-wrr-16.6-a3: not the first finished attempt
  - r2-s3-lur-29.9-a3: not the first finished attempt
  - r2-s1-lur-55.2-a2: not the first finished attempt
  - r2-s2-lur-40.1-a2: not the first finished attempt
  - r2-s1-lur-30.7-a2: not the first finished attempt
  - r3-s1-lur-30.7-a1: not the first finished attempt
  - r3-s1-feedback-18.4-a2: not the first finished attempt
  - r3-s2-lur-13.4-a2: not the first finished attempt

## Expected pattern

Rules for each verdict are in `experiments/analysis/__init__.py` (`hypotheses`) and `notes/decisions.md`.

| Hypothesis | Verdict | Numbers |
|---|---|---|
| H1 | held | no clear difference in all 6 conditions of scenarios 1 and 2 |
| H2 | unclear | at 29.9 per s: clear feedback < rr, wrr < rr; gap -358.0 ms at 29.9 per s, 1.9 ms at 10 per s |
| H3 | not held | wrr below rr in scenario 3 at 10 per s |

## p95 response time per condition

Median of the runs, with min and max, in ms. "All requests" is the p95 the comparisons and verdicts use; "successes" covers successful requests only.

| Scenario | Rate per s | Rule | Runs | p95 all requests | p95 successes |
|---|---|---|---|---|---|
| 1 | 18.4 | round-robin | 5 | 57.1 (54.5 to 88.5) | 57.1 (54.5 to 88.5) |
| 1 | 18.4 | weighted round-robin | 5 | 57.3 (54.2 to 214.8) | 57.3 (54.2 to 214.8) |
| 1 | 18.4 | least unfinished requests | 5 | 56.8 (54.1 to 117.5) | 56.8 (54.1 to 117.5) |
| 1 | 18.4 | feedback | 5 | 84.3 (58.6 to 86.9) | 84.3 (58.6 to 86.9) |
| 1 | 30.7 | round-robin | 5 | 80.2 (69.2 to 101.3) | 80.2 (69.2 to 101.3) |
| 1 | 30.7 | weighted round-robin | 5 | 77.7 (69.5 to 98.8) | 77.7 (69.5 to 98.8) |
| 1 | 30.7 | least unfinished requests | 5 | 83.5 (68.9 to 1833.2) | 83.5 (68.9 to 1817.2) |
| 1 | 30.7 | feedback | 5 | 83.0 (71.8 to 86.1) | 83.0 (71.8 to 86.1) |
| 1 | 55.2 | round-robin | 5 | 685.0 (403.6 to over 5% failed) | 685.0 (403.6 to 1971.4) |
| 1 | 55.2 | weighted round-robin | 5 | 633.0 (359.9 to over 5% failed) | 633.0 (359.9 to 1504.1) |
| 1 | 55.2 | least unfinished requests | 5 | 636.0 (372.3 to over 5% failed) | 636.0 (372.3 to 9989.7) |
| 1 | 55.2 | feedback | 5 | 702.0 (343.8 to 1375.9) | 702.0 (343.8 to 1263.2) |
| 2 | 13.4 | round-robin | 5 | 186.2 (171.5 to 243.1) | 186.2 (171.5 to 243.1) |
| 2 | 13.4 | weighted round-robin | 5 | 188.3 (174.8 to 292.5) | 188.3 (174.8 to 292.5) |
| 2 | 13.4 | least unfinished requests | 5 | 175.6 (169.8 to 4580.5) | 175.6 (169.8 to 4444.4) |
| 2 | 13.4 | feedback | 5 | 174.0 (167.9 to 381.3) | 174.0 (167.9 to 381.3) |
| 2 | 22.3 | round-robin | 5 | 265.7 (246.6 to 627.8) | 265.7 (246.6 to 627.8) |
| 2 | 22.3 | weighted round-robin | 5 | 263.9 (239.7 to 397.3) | 263.9 (239.7 to 397.3) |
| 2 | 22.3 | least unfinished requests | 5 | 218.2 (200.5 to 373.7) | 218.2 (200.5 to 373.7) |
| 2 | 22.3 | feedback | 5 | 223.3 (209.5 to over 5% failed) | 223.3 (209.5 to 5439.9) |
| 2 | 40.1 | round-robin | 5 | 1542.2 (1414.8 to 2451.5) | 1494.1 (1388.5 to 2102.8) |
| 2 | 40.1 | weighted round-robin | 5 | 1621.8 (1046.7 to 1880.7) | 1523.2 (1020.4 to 1698.6) |
| 2 | 40.1 | least unfinished requests | 5 | 1620.3 (510.6 to over 5% failed) | 1561.0 (510.6 to 10297.5) |
| 2 | 40.1 | feedback | 5 | 1133.8 (504.6 to 1703.7) | 1133.8 (504.6 to 1583.8) |
| 3 | 10 | round-robin | 5 | 330.6 (312.5 to over 5% failed) | 330.6 (312.5 to 9708.5) |
| 3 | 10 | weighted round-robin | 5 | 272.9 (263.7 to 283.4) | 272.9 (263.7 to 283.4) |
| 3 | 10 | least unfinished requests | 5 | 274.8 (263.1 to 315.7) | 274.8 (263.1 to 315.7) |
| 3 | 10 | feedback | 5 | 243.6 (233.8 to 321.9) | 243.6 (233.8 to 321.9) |
| 3 | 16.6 | round-robin | 5 | 825.2 (501.0 to 1085.3) | 825.2 (501.0 to 1085.3) |
| 3 | 16.6 | weighted round-robin | 5 | 343.3 (262.1 to 4511.9) | 343.3 (262.1 to 4277.8) |
| 3 | 16.6 | least unfinished requests | 5 | 329.1 (306.1 to 392.5) | 329.1 (306.1 to 392.5) |
| 3 | 16.6 | feedback | 5 | 306.2 (278.4 to over 5% failed) | 306.2 (278.4 to 4815.7) |
| 3 | 29.9 | round-robin | 5 | over 5% failed (over 5% failed to over 5% failed) | 3734.7 (3476.7 to 12595.0) |
| 3 | 29.9 | weighted round-robin | 5 | 1556.6 (1073.1 to 3698.0) | 1556.6 (1073.1 to 3443.4) |
| 3 | 29.9 | least unfinished requests | 5 | 1198.6 (959.3 to over 5% failed) | 1198.6 (959.3 to 7304.7) |
| 3 | 29.9 | feedback | 5 | 1055.5 (769.7 to 3280.8) | 1055.5 (769.7 to 2262.1) |

## Clear differences

A difference is clear only when the two rules' p95 ranges don't overlap. Every pair not listed here shows no clear difference under these conditions; `comparisons.csv` has all of them.

- Scenario 3, 10 per s: weighted round-robin below round-robin
- Scenario 3, 16.6 per s: least unfinished requests below round-robin
- Scenario 3, 29.9 per s: weighted round-robin below round-robin
- Scenario 3, 29.9 per s: feedback below round-robin

## Overhead

Median over all runs of each scenario and rule, with min and max.

| Scenario | Rule | Runs | Dispatcher CPU s | Mean select time ns | Probes |
|---|---|---|---|---|---|
| 1 | round-robin | 15 | 11.9 (6.9 to 47.5) | 10805.3 (10008.0 to 17212.0) | 0.0 (0.0 to 0.0) |
| 1 | weighted round-robin | 15 | 13.8 (6.9 to 38.4) | 16292.0 (14866.3 to 51612.3) | 0.0 (0.0 to 0.0) |
| 1 | least unfinished requests | 15 | 13.6 (6.9 to 56.4) | 11156.3 (10212.5 to 25621.9) | 0.0 (0.0 to 0.0) |
| 1 | feedback | 15 | 12.2 (6.9 to 29.5) | 11889.7 (10694.4 to 16902.8) | 2.0 (2.0 to 2.0) |
| 2 | round-robin | 15 | 10.0 (5.2 to 24.9) | 11147.7 (10354.0 to 16515.3) | 0.0 (0.0 to 0.0) |
| 2 | weighted round-robin | 15 | 10.0 (5.2 to 23.0) | 16881.6 (16015.0 to 24392.6) | 0.0 (0.0 to 0.0) |
| 2 | least unfinished requests | 15 | 10.1 (5.2 to 49.3) | 11315.5 (10450.5 to 29928.7) | 0.0 (0.0 to 0.0) |
| 2 | feedback | 15 | 9.7 (5.3 to 48.6) | 12064.6 (11131.7 to 38456.9) | 2.0 (2.0 to 7.0) |
| 3 | round-robin | 15 | 7.4 (4.3 to 32.5) | 11134.8 (10148.9 to 39095.0) | 0.0 (0.0 to 0.0) |
| 3 | weighted round-robin | 15 | 7.1 (4.3 to 20.8) | 16508.0 (15767.6 to 36569.4) | 0.0 (0.0 to 0.0) |
| 3 | least unfinished requests | 15 | 7.1 (4.2 to 45.1) | 11376.7 (10768.4 to 28029.1) | 0.0 (0.0 to 0.0) |
| 3 | feedback | 15 | 7.0 (4.2 to 30.7) | 12205.1 (11498.1 to 33569.7) | 6.0 (2.0 to 24.0) |

## Figures

p95-every-run.png, when it is here, shows the p95 the verdicts use. The others show p95 over successful requests only.

![p95-against-rate.png](p95-against-rate.png)
![p95-per-size-class-scenario-2.png](p95-per-size-class-scenario-2.png)
![p95-per-size-class-scenario-3.png](p95-per-size-class-scenario-3.png)

## Method

Each metric is computed per run from the generator, dispatcher, and metadata files, over requests planned after the dropped window. p95 is the nearest rank. The comparisons and H1 to H3 use the p95 over all measured requests, where every rejected, expired, timed-out, or failed request counts as slower than any success, so a rule can't look faster by failing requests; it reads "over 5% failed" when more than 5% of a run's requests failed. The successes-only p95 and the p95 per size class are shown next to it. Requests are never pooled across runs, and no statistical test is claimed.
