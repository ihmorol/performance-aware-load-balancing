# Performance-aware load balancing: a repeatable comparison of four routing rules on a small testbed

Ikramul, Omlan, Mahim

## Abstract

A load balancer can use each server's recent processing time to choose where a request goes, but that needs monitoring. We ask whether the monitoring pays. On a small testbed with one dispatcher and two image processing workers we compared round-robin, weighted round-robin, least unfinished requests, and a feedback rule that combines unfinished requests with recent processing time. The rules ran with uniform images, with mixed image sizes, and with mixed sizes while a CPU quota halved the speed of one worker, at three request rates and in five shuffled rounds, 180 runs in all. With the slowed worker, round-robin was the worst rule. At 50% of capacity its median 95th percentile response time was 825 ms, against 306 to 329 ms for the other three, and near capacity it lost 10 to 16% of its requests. The feedback rule was never clearly better than least unfinished requests in the planned analysis. Other programs on the PC had slowed many of the first 62 runs, so we repeated all 62 on a quiet PC. In that second analysis the feedback rule clearly beat least unfinished requests once, by about 30 ms at light load with the slowed worker, and clearly lost to it once, by about 3 ms with equal workers. The feedback rule cost almost nothing to run. In this testbed, counting unfinished requests gave most of the benefit without any speed measurement.

## 1. Introduction

A load balancer decides which server handles each request. The simplest rule, round-robin, gives every server the same number of requests. That works when requests need similar effort and servers run at the same speed. Neither holds in many cloud services. Dean and Barroso describe how uneven components and interference stretch the slowest responses, even at moderate load [10], and Google's Prequal work argues that balancing CPU load is the wrong target, because requests in flight and latency say more about where the next request should go [9].

The alternatives are well known. Weighted round-robin fixes the share of each server in advance. Least connections, here counted in requests and called least unfinished requests, sends work to the server with the shortest backlog. A rule that also uses each server's recent processing time can tell a short queue on a slow server from a short queue on a fast one, but it has to collect that information while the system runs.

What we did not find is a small, controlled comparison of all of these under the same conditions. Testbed studies leave out a rule, report averages, or repeat runs two or three times (Section 3.4). In a review of 63 studies, CloudSim made up 51% of the tools used [11], so much of the evidence comes from simulation.

This paper asks:

> Which routing rule keeps response time low when request sizes differ and workers have unequal speed, and does knowing each worker's recent processing time pay for the extra monitoring it needs?

We built a testbed with one dispatcher and two image processing workers and ran four rules through three scenarios at three request rates, five times each, for 180 runs. When we found that other programs on the PC had slowed many of the first 62, we repeated all 62 and report both analyses. We make three contributions:

1. Every rule runs in every scenario at every rate, with the same request schedule, so a difference between two rules cannot come from a difference in load (Sections 5.3 and 5.4).
2. We report the 95th percentile (p95) response time per run and per image size, with the spread over five shuffled rounds, and we count failed requests as slow so that no rule looks fast by refusing work (Section 5.5).
3. We measure what the feedback rule costs: dispatcher CPU time, time to choose a worker, and probe requests (Section 5.8).

The short answer is that the feedback rule was cheap, but it seldom beat the much simpler count of unfinished requests. Both were far better than round-robin once the workers had unequal speed.

None of the four rules is new, and we don't claim a new algorithm. The contribution is the comparison.

## 2. Objectives

1. Build a testbed with one dispatcher and two workers that process real images.
2. Implement round-robin, weighted round-robin, least unfinished requests, and a feedback rule behind one shared forwarding path.
3. Run repeatable tests with uniform images, mixed image sizes, and one slowed worker.
4. Analyze response time, throughput, failures, and overhead, and report results for and against our expectations.

## 3. Background and literature review

### 3.1 The feedback rule is shortest expected delay

Our fourth rule picks the worker with the smaller value of (unfinished requests + 1) × recent average processing time. Queueing theory calls this shortest expected delay (SED). Selen et al. solve the two-server case exactly for known service rates and exponential service times [1]. With equal speeds, SED becomes join the shortest queue. With unequal speeds it differs, and it is not exactly optimal. Our version replaces the known rate with an average measured while the system runs.

Gardner et al. define SED-d, which samples d servers and compares queue lengths scaled by speed [3]. At a speed ratio of 1.1 it performs about the same as the version that ignores speed. As the gap grows, ignoring speed hurts. Abdul Jaleel et al. reach a related conclusion: rules that ignore speed can do poorly when servers differ, and at heavy load the choice of which sampled server gets the job matters most [2]. Both study very large systems with known speeds. We have two workers and must estimate.

### 3.2 Feedback in real systems

L3 is the closest system we found [4]. It sets each backend's weight to 1 / ((n + 1)² × l), where n is the normalized number of requests in flight and l is a smoothed latency. Against round-robin on DeathStarBench it lowered p99 latency from 93.0 to 68.8 ms. It keeps a minimum weight so that slow backends still produce measurements. Our probes serve the same purpose. L3 updates weights every five seconds from a monitoring system, while our dispatcher decides per request.

Prequal probes a few servers and combines requests in flight with latency in a different rule [9]. It motivates our choice of signals, but we do not reproduce it. Meta's ServiceRouter picks the better of two servers and uses outstanding requests as its load metric for 77% of calls [12], so least unfinished requests is a realistic baseline. Join-Idle-Queue shows that what a dispatcher knows about its servers can be out of date [14]. Our dispatcher counts unfinished requests itself, so those counts are current. The processing time average always lags.

### 3.3 Request size

Large and small jobs share the same queue in our system. Xie et al. show that knowing each job's size can cut mean delay a lot at high load [15]. All four of our rules ignore size. We therefore report p95 per image size, which shows whether small images wait behind large ones. Hermod found that a least-loaded rule becomes necessary when job times vary widely and load is high, and it checked that all compared schedulers had the same overhead [16]. We share one forwarding path between the rules for the same reason.

### 3.4 How earlier comparisons were done

Aslanpour et al. is the closest testbed study [5]. They set weighted round-robin weights from each node's measured throughput, and a least-request rule beat those fixed weights, mainly under heavy load. They ran each rate at least three times and showed tail latency at p90. They discuss balancer overhead without measuring it. Ma and Chi compare Nginx rules by average response time and do not state how often the load tests were repeated [13].

Table 1 lists what we add. "Gap" means not found in our search of 30 papers, not that no such study exists.

| Gap in the studies we found | What this paper does |
|---|---|
| At least one of the four rules is missing [4, 5, 13] | All four rules in all three scenarios |
| Averages [13] or p90 [5] | p95 per run and per image size |
| Two or three repeats [4, 5], or none stated [13] | Five shuffled rounds with the spread shown |
| Balancer overhead discussed, not measured [5] | Dispatcher CPU, selection time, and probe count |

Table 1. Gaps in earlier comparisons.

### 3.5 Method papers we follow

Abedi and Brecht show that running all trials of one option before the next can produce false differences: two identical systems appeared 38% apart [7]. Shuffling the order inside each round avoids this. Kogias et al. explain why a load generator that waits for replies hides slow responses, and why the achieved rate must be checked [8]. Papadopoulos et al. ask for a stated number of repeats, a full description of the setup, and a report of the spread [6]. They also ask for a statistical test. We use a simpler rule fixed before the runs: two rules differ clearly only when their five-run ranges do not overlap.

## 4. Expected results, written before the runs

- H1. With workers of equal speed (scenarios 1 and 2), the feedback rule and least unfinished requests show no clear difference, because SED becomes join the shortest queue [1].
- H2. With one slowed worker (scenario 3), the feedback rule and weighted round-robin have a lower p95 than round-robin and least unfinished requests, and the gap is larger at the highest rate [2].
- H3. At the lightest rate, the four rules show no clear difference.

Each is reported as held, not held, or unclear. The exact conditions were recorded in the project's decision log before any main run.

## 5. Comparative analysis

### 5.1 Testbed

Figure 1 shows the system. It has four machines: a load generator, a dispatcher, and two workers. They are Linux containers (LXD, Ubuntu 24.04) inside one virtual machine on a desktop PC with an AMD Ryzen 5 5600G processor (6 cores, 12 threads), 13.9 GB of RAM, and Windows 11. The virtual machine has 3 GB of RAM and 8 virtual CPUs, which appear as 4 cores with 2 threads each. Each container is pinned to its own core and the second thread stays idle.

That pinning came from a mistake. In the first pilot the two workers shared one core, and each ran about 2.2 times slower while the other was busy. We discarded those measurements and gave every container its own core. CPU steal read zero during that contention, so on this setup zero steal does not show that the workers were undisturbed.

![Testbed](figures/testbed.png)

Figure 1. The testbed. Arrows are HTTP requests and their replies.

The containers cannot reach the internet, so no update or outside traffic can land in a run. The software is Python 3.12.3 with FastAPI 0.165.0, Uvicorn 0.54.0, HTTPX 0.28.1, and Pillow 13.0.0.

### 5.2 Workload and the slowed worker

A request carries a JPEG image. The worker decodes it, resizes it to half its width and height, and returns it as a JPEG of quality 80. It handles one image at a time and keeps the rest in a bounded queue. The images are generated from a fixed seed in three sizes. Table 2 gives their processing times, measured one at a time on an idle worker.

| Size | Resolution | Median processing time |
|---|---|---|
| Small | 640 × 480 | 4.9 ms |
| Medium | 1920 × 1080 | 31.1 ms |
| Large | 3840 × 2160 | 124.0 ms |

Table 2. Image sizes.

In scenario 3, a Linux CPU quota limits worker 2 to 50% of a CPU in every 100 ms period. This halved its measured throughput, from 21.71 to 10.86 images per second. A quota is not the same as a slower processor. It lets the worker run at full speed until the period's time is used up and then pauses it, so a small image can finish before any pause. We therefore call this worker quota-limited. Kernel throttling counters, read before and after every run, confirm where the quota was active.

### 5.3 The four rules

All rules share one forwarding path in the dispatcher and differ only in how they pick a worker. No rule retries a failed request, and ties alternate between the workers.

1. Round-robin alternates strictly.
2. Weighted round-robin follows fixed weights from each worker's measured throughput, as in Aslanpour et al. [5]. Calibration gave 1:1 in scenarios 1 and 2 and 2:1 in scenario 3. With 1:1 weights it behaves like round-robin, which we expect and use as a check of the setup.
3. Least unfinished requests picks the worker with fewer waiting and running requests.
4. The feedback rule picks the smaller (unfinished + 1) × recent average processing time. The average gives each new sample a weight of 0.1. A worker with no work and no completed request for 1.5 s receives one small probe image.

Weighted round-robin knows about the slowed worker in advance, through calibration. The feedback rule has to find out during the run.

### 5.4 Load and experiment design

| Scenario | Images | Workers | Request rates per second |
|---|---|---|---|
| 1 | Medium only | Equal | 18.4, 30.7, 55.2 |
| 2 | 40% small, 40% medium, 20% large | Equal | 13.4, 22.3, 40.1 |
| 3 | Same mix as scenario 2 | Worker 2 quota-limited | 10.0, 16.6, 29.9 |

Table 3. Scenarios and rates.

The rates are 30, 50, and 90% of each scenario's measured capacity. The load generator sends requests at planned times drawn from a seeded Poisson process, whether or not earlier replies have arrived. For a given scenario, rate, and round, all four rules receive the same images at the same times.

Four rules, three scenarios, and three rates give 36 conditions. Each of five rounds runs all of them once in a freshly shuffled order, which makes 180 runs. Before every run the services restart and each worker processes ten warm-up images. A run lasts 120 s, and requests planned in the first 10 s are dropped.

A worker holds at most 32 waiting requests and refuses more with an error at once. Pilot runs without that limit set the number: round-robin with the slowed worker built a queue of 23 at 50% of capacity and 43 at 60%. The dispatcher gives up on a request after 10 s.

We fixed every setting before the first main run. At first, a run could be thrown out only for a wrong setup or an interrupted machine, never because of its result.

We changed that rule once, after 72 runs. Other programs on the PC had started to use much of the processor, and late sends rose from at most 59 ms to more than 2 s. We then decided to throw out and repeat every run made while the PC was busy. The time of the run decides, whatever its result, and we made the change before looking at any response time from the affected runs.

After the first repeats we also found that our check for a quiet PC read the wrong Windows counter, so 6 repeats had to be repeated again. In all, 18 runs were thrown out: 10 first attempts and 6 repeats in round 2, and 2 runs in round 3. Three more were cut off when we paused, and were started again. All files are kept, and Section 5.6 says whether any verdict changes when the first attempts are used.

From the final restart in round 2 onward, the runs started only after Windows had stayed under 25% of the processor for 10 minutes, and its load was logged every minute. The load was not measured during the 62 earlier runs that we kept. One of them sent a request 59 ms late, above our 50 ms limit for flagging a run. Flagged runs stay in the results.

The planned analysis then showed slower responses in rounds 1 and 2 than later, even at light load. The workers' own timings gave the reason. In the 118 kept runs with a measured, low PC load, worker 1 took a median of 32.1 ms for a medium image. In the 62 earlier runs it took 35.0 ms, and 49.4 ms in the slowest of them. The PC had been busy during many of those runs too. At 90% of capacity, a worker that is 9% slower has almost no room left.

We therefore repeated all 62 on a quiet PC, with the same code, settings, request schedules, and order. We decided this after seeing the results, so we wrote down the rules before the first repeat. The planned analysis stays the main result and its verdicts are not replaced. The quiet analysis uses the 118 other runs and all 62 repeats, none picked by its result, under the same rules for comparison. During the repeats Windows never used more than 7% of the processor in any minute, and the median time for a medium image was 31.8 ms. No run in the quiet analysis was flagged.

### 5.5 Metrics and comparison rule

Response time is measured on the generator's clock, from the moment a request was planned to go out until the whole reply has arrived. A request that leaves late therefore counts the delay instead of hiding it. For each run we compute the mean and p95, p95 per image size, successful requests per second, and failures by type.

Comparisons use the p95 over all measured requests, where a failed request counts as slower than any success. Otherwise a rule could improve its p95 by refusing work. If more than 5% of requests fail, that p95 has no finite value and we write "over 5% failed".

For each condition we report the median of the five runs with their minimum and maximum. We never pool requests from different runs, and we make no claim of statistical significance.

### 5.6 Response time

Tables 4 and 5 give the p95 for both analyses, and Figure 2 shows every run behind them. RR is round-robin, WRR weighted round-robin, and LUR least unfinished requests.

| Scenario | Rate | RR | WRR | LUR | Feedback |
|---|---|---|---|---|---|
| 1 | 18.4 | 57 (55–88) | 57 (54–67) | 57 (54–117) | 60 (59–87) |
| 1 | 30.7 | 80 (69–101) | 78 (70–99) | 78 (69–91) | 83 (72–86) |
| 1 | 55.2 | 685 (404–F) | 633 (360–F) | 384 (281–1304) | 702 (344–1376) |
| 2 | 13.4 | 186 (172–243) | 188 (175–292) | 173 (170–178) | 174 (168–381) |
| 2 | 22.3 | 266 (247–628) | 264 (240–397) | 218 (200–374) | 223 (209–249) |
| 2 | 40.1 | 1542 (1415–2452) | 1622 (1047–1881) | 841 (511–1921) | 1134 (505–1704) |
| 3 | 10.0 | 331 (313–422) | 273 (264–283) | 275 (263–316) | 244 (234–322) |
| 3 | 16.6 | 825 (501–1085) | 326 (262–480) | 329 (306–393) | 306 (278–327) |
| 3 | 29.9 | F (F–F) | 1557 (1073–3698) | 1199 (959–3412) | 1056 (770–3281) |

Table 4. Planned analysis: p95 over all requests in ms, median of five runs (minimum–maximum). Rates are requests per second. F means over 5% failed.

| Scenario | Rate | RR | WRR | LUR | Feedback |
|---|---|---|---|---|---|
| 1 | 18.4 | 56 (55–58) | 57 (54–67) | 56 (54–58) | 59 (59–60) |
| 1 | 30.7 | 75 (69–80) | 75 (70–78) | 77 (69–84) | 75 (72–83) |
| 1 | 55.2 | 449 (256–685) | 457 (257–633) | 384 (281–636) | 390 (252–702) |
| 2 | 13.4 | 173 (172–199) | 176 (175–188) | 170 (165–173) | 172 (165–174) |
| 2 | 22.3 | 247 (222–304) | 253 (239–273) | 212 (192–238) | 222 (209–249) |
| 2 | 40.1 | 1443 (984–1542) | 1477 (1047–1647) | 841 (511–1620) | 826 (505–1180) |
| 3 | 10.0 | 319 (292–422) | 264 (238–283) | 270 (263–275) | 240 (234–244) |
| 3 | 16.6 | 825 (528–1085) | 326 (262–348) | 314 (306–335) | 306 (278–321) |
| 3 | 29.9 | F (F–F) | 1557 (1073–2452) | 1167 (959–2323) | 1035 (770–1579) |

Table 5. Quiet analysis, in the form of Table 4.

![Every run](../results/main-quiet/analysis/p95-every-run.png)

Figure 2. Round-robin falls clearly behind only in scenario 3. The dots are p95 over all requests of every run. Grey is the planned analysis and blue the quiet one. The two share the 118 runs that were not repeated.

| Expectation | Planned analysis | Quiet analysis |
|---|---|---|
| H1. Feedback and LUR alike with equal workers | Held | Not held: LUR lower in scenario 1 at 18.4 per second |
| H2. Feedback and WRR ahead of RR and LUR with the slowed worker | Unclear: both clearly ahead of RR, neither of LUR | Unclear, for the same reason |
| H3. All rules alike at the lightest rate | Not held: WRR ahead of RR in scenario 3 | Not held: 8 clear differences over the three scenarios |

Table 6. Verdicts on the expectations of Section 4.

Of the 54 pairs of rules, 7 differ clearly in the planned analysis. All 7 are in scenario 3 and all have round-robin as the slower rule. The quiet analysis has the same 7 and 8 more. Using the first attempts of the runs that were thrown out for a busy PC gives the same three verdicts as the planned analysis, but 3 of its 7 clear pairs are no longer clear. How the runs were handled therefore matters for single comparisons, and we rely most on differences that appear in both analyses.

#### One slowed worker

Round-robin was the worst rule in scenario 3 at every rate. At 16.6 requests per second its median p95 was 825 ms, at least 2.5 times that of the other three, and at 29.9 it lost more than 5% of its requests in every run. This follows from the arithmetic. Half of 29.9 is about 15 requests per second, and the slowed worker finishes about 10.9.

The other three rules are harder to separate. Table 7 shows why. By measured throughput, the slowed worker should receive a third of the requests. Weighted round-robin sends exactly that because we told it to. Least unfinished requests knows nothing about speed, but its share moves from 47% at the lightest rate to 35% at the highest. Once queues form, the slower worker holds more unfinished requests and gets fewer new ones. The count of unfinished requests already carries most of the information about speed, provided that there is a queue to count.

| Rate per second | RR | WRR | LUR | Feedback |
|---|---|---|---|---|
| 10.0 | 50.0 | 33.3 | 46.8 | 27.6 |
| 16.6 | 50.0 | 33.3 | 43.9 | 28.8 |
| 29.9 | 50.0 | 33.3 | 34.7 | 32.4 |

Table 7. Share of requests sent to the slowed worker in scenario 3, in percent, median of five runs in the planned analysis. The quiet medians are within 1.5 points.

At the lightest rate about half of all requests arrived while both workers were idle. Least unfinished requests then sees a tie and alternates, so nearly half the requests still go to the slowed worker. Here the feedback rule has something to add. In the quiet analysis its p95 was 240 ms against 270 ms, a clear difference that also appeared in all five rounds. The planned analysis has the same order in four of five rounds, but its ranges overlap. At 29.9 requests per second the feedback rule had the lower p95 in four of five rounds in both analyses, again with overlapping ranges.

#### Equal workers

In scenario 2 the image sizes differ and the workers do not. The two rules that look at the queue had the lower medians at every rate, and the gap grew with load: at 40.1 requests per second the quiet medians were 841 and 826 ms, against 1443 and 1477 ms for the two round-robin rules. The spread was wide at that rate, so no pair is clear. Only three differences in scenario 2 are clear, all in the quiet analysis and all against weighted round-robin. With 1:1 weights that rule makes the same choices as round-robin, so the two should give the same verdicts. At the lightest rate, round-robin missed being clearly slower by 1 to 3 ms, which shows how fine the line is.

Scenario 1 has equal images and equal workers, and alternating is close to ideal there. The rules were nearly the same, with one exception that we did not expect. In the quiet analysis the feedback rule was slower at 18.4 requests per second, 59 ms against 56 ms for both round-robin and least unfinished requests. It was slower than each of them in all five rounds.

After seeing this we looked for the cause in the dispatcher's logs. When both workers have the same number of unfinished requests, least unfinished requests alternates and so picks the worker that got its last request earlier. The feedback rule almost never has an exact tie. Small random differences between its two averages decide, and in 17 to 23% of those cases it chose the worker that had just received the previous request, against 0 to 3% for least unfinished requests. That request then waits for nearly a whole image. Theory treats SED as join the shortest queue when speeds are equal [1]. With estimated speeds that holds only up to such ties.

#### Response time by image size

Figure 3 splits scenario 3 by image size. Under round-robin, small images suffered with the large ones: at 16.6 requests per second their p95 was 726 ms, although a small image needs about 5 ms on an idle worker. At 10 requests per second the feedback rule's gain over least unfinished requests came from the large images, 294 ms against 326 ms. Small images gained nothing (106 against 94 ms), probably because more of them waited behind large ones on the fast worker.

![p95 per image size](../results/main-quiet/analysis/p95-per-size-class-scenario-3.png)

Figure 3. With one slowed worker, round-robin was slowest for every image size. Scenario 3, quiet analysis, p95 over successful requests. Bars are medians of five runs, dots are the runs, and lines go from minimum to maximum.

### 5.7 Throughput and failures

At the two lower rates no request failed in any scenario, so all rules had the same throughput. The rules can differ in throughput only when queues overflow.

That happened to round-robin in scenario 3 at 29.9 requests per second. It lost 10.1 to 16.1% of its requests in the planned runs, with a median of 14.1%, and completed 25.8 per second. The other three rules each had a median of 29.2 per second and lost between 0 and 4.7%. The loss is close to what the calibration predicts: a worker that gets 14.95 requests per second and finishes 10.86 must drop about 13.7% of all requests.

Every failure in both analyses was a request refused by a full queue. None timed out. In scenario 1 at 55.2 requests per second, two runs of round-robin and two of weighted round-robin lost more than 5% in the planned analysis, all in rounds 1 and 2. When the same schedules were repeated on the quiet PC, no request in that condition failed. Those losses came from the busy PC and say nothing about the rules.

### 5.8 Overhead of the feedback rule

| Rule | Dispatcher CPU time per run (s) | Time to choose a worker (µs) | Probes per run |
|---|---|---|---|
| Round-robin | 7.2 (4.3–16.1) | 10.9 (10.1–13.5) | 0 |
| Weighted round-robin | 7.1 (4.3–14.1) | 16.3 (15.7–17.1) | 0 |
| Least unfinished requests | 6.9 (4.2–14.5) | 11.2 (10.7–11.9) | 0 |
| Feedback | 7.0 (4.2–13.4) | 11.6 (10.6–13.5) | 6 (2–24) |

Table 8. Overhead in scenario 3, quiet analysis: median over 15 runs (minimum–maximum).

The feedback rule was cheap. It took about half a microsecond longer to choose a worker than least unfinished requests, for images that take 5 to 124 ms to process, and its dispatcher CPU time was about the same. Weighted round-robin was the slowest at choosing, at about 16 µs, which is also too little to matter. The other two scenarios and the planned analysis give the same picture.

Probes were rare. The most were sent at the lightest rate of scenario 3, where the slowed worker gets the least work: a median of 16 per run, next to about 1200 requests.

What the rule costs is mostly in the code. It needs processing times from the workers, a moving average with a weight to choose, a warm-up, and probes with a waiting time to choose. Least unfinished requests needs one counter per worker.

### 5.9 What this means for the question

Knowing each worker's recent processing time paid off in one place: a slowed worker at light load, where queues are too short to show which worker is slow. The gain was about 30 ms on 270 ms. Under more load the count of unfinished requests did nearly as well, and with equal workers the feedback rule was slightly slower at one rate.

The larger step is from a rule that ignores the workers to one that watches the queue. This agrees with Aslanpour et al. [5], whose least-request rule beat fixed weights mainly under heavy load. In scenario 3 at 29.9 requests per second, least unfinished requests had a lower p95 than weighted round-robin in four of five planned rounds and in all five quiet ones, though the ranges overlap. Gardner et al. [3] show that ignoring speed hurts more as servers become more unequal. At our ratio of 2:1 the clear penalty for least unfinished requests appeared only at light load, and only in the quiet analysis. A larger ratio could change that, and we did not test one.

## 6. Challenges and limitations

- The four machines are containers in one virtual machine on one PC. They share its memory, and Windows and other programs share the processor with them. Shuffled rounds spread such disturbance over all rules but do not remove it. It was strong enough to make us repeat runs under a rule changed during the experiment, and it slowed many of the 62 runs that we kept from before we measured it (Section 5.4).
- We decided to repeat those 62 runs after seeing the results. The rules for the repeat were fixed first and the planned verdicts stand, but the quiet analysis is weaker evidence than a planned one would be.
- There are two workers and one dispatcher. Nothing here shows how the rules behave in a cluster or with several dispatchers.
- The slowed worker stays slow for the whole run, so we test unequal speed and not a sudden change.
- A CPU quota pauses a worker in bursts and does not stand for every kind of slow machine.
- The average processing time mixes image size with worker speed. After one large image a healthy worker looks slow for a while. Probes use a small image and can make an idle worker look faster than it is for mixed traffic.
- Non-overlapping ranges over five runs are a cautious reading aid, not a statistical test. If two rules were in truth the same and all runs independent, their ranges would still separate by chance in 2 of 252 cases (0.8%). Over 54 pairs that is less than one false difference, but one is possible.
- The explanation of the ties in Section 5.6 was found after the results. The logs support it, and no separate experiment has tested it.
- The testbed's clock is not synchronized with the outside world, so the time stamps in our files are probably local times and not UTC. Response times come from one clock and are not affected.
- The requests and the images are synthetic.

We planned to use VirtualBox on a team member's PC and then rented cloud machines. The first lacked free memory and the cloud sign-up did not work out, which is why the final testbed is one PC.

## 7. Recommendations and future work

For a small service like this one, we would start with least unfinished requests. It needs no calibration, it adapted to a worker of half the speed, and it was close to the best rule in most conditions. Weighted round-robin did well with the slowed worker too, but only because we had measured that worker first and its speed never changed. The feedback rule is worth its extra parts when servers differ in speed and queues are often empty. Plain round-robin is safe only when both the servers and the requests are nearly equal.

The feedback rule has a simple possible improvement: treat two scores as equal when they differ by a few percent, and alternate. That should remove the loss we saw with equal workers. We have not tested it.

A worker whose speed changes during a run would test what fixed weights cannot do, which is to adapt. Other useful steps are an estimate per image size, a larger difference in speed, more workers, several dispatchers with separate counts, and the same runs on rented cloud machines.

## 8. Conclusion

We compared four routing rules on two image processing workers in 180 planned runs, and repeated 62 of them because other programs had slowed many of those. Round-robin failed when one worker had half the speed: near capacity it lost a median of 14% of its requests. The other three rules lost 0.2% or less in the median run.

The feedback rule was cheap to run and rarely better than least unfinished requests. In the planned analysis the two never differed clearly. In the quiet analysis feedback won clearly once, at light load with the slowed worker, and lost clearly once, by about 3 ms with equal workers. One of our three expectations held in the planned analysis and none in the quiet one. For two workers whose speeds differ by a factor of two, the number of unfinished requests told the dispatcher most of what it needed to know.

## Use of AI tools

We used Claude, an AI assistant, to write much of the code, to choose the final experiment settings from the pilot data, to run the experiments, to decide which runs were thrown out or repeated, and to analyze the results and draft this paper. The settings, the decisions about runs, and their reasons are in `notes/freeze-2026-12-23.md`. [The team confirms this statement and the course's rule on AI use before submission.]

## References

1. J. Selen, I. Adan, S. Kapodistria, J. van Leeuwaarden. Steady-state analysis of shortest expected delay routing. Queueing Systems 84(3-4), 309-354, 2016. https://doi.org/10.1007/s11134-016-9497-7
2. J. Abdul Jaleel, S. Doroudi, K. Gardner, A. Wickeham. A general "power-of-d" dispatching framework for heterogeneous systems. Queueing Systems 102(3-4), 431-480, 2022. https://doi.org/10.1007/s11134-022-09736-z
3. K. Gardner, J. Abdul Jaleel, A. Wickeham, S. Doroudi. Scalable load balancing in the presence of heterogeneous servers. Performance Evaluation 145, 102151, 2021. https://doi.org/10.1016/j.peva.2020.102151
4. O. Michaelis, S. Schmid, H. Mostafaei. L3: Latency-aware load balancing in multi-cluster service mesh. Middleware '24, 49-61, 2024. https://doi.org/10.1145/3652892.3654793
5. M. S. Aslanpour, A. N. Toosi, M. A. Cheema, M. B. Chhetri, M. A. Salehi. Load balancing for heterogeneous serverless edge computing: A performance-driven and empirical approach. Future Generation Computer Systems 154, 266-280, 2024. https://doi.org/10.1016/j.future.2024.01.020
6. A. V. Papadopoulos, L. Versluis, A. Bauer, N. Herbst, J. von Kistowski, A. Ali-Eldin, C. L. Abad, J. N. Amaral, P. Tuma, A. Iosup. Methodological principles for reproducible performance evaluation in cloud computing. IEEE Transactions on Software Engineering 47(8), 1528-1543, 2021. https://doi.org/10.1109/TSE.2019.2927908
7. A. Abedi, T. Brecht. Conducting repeatable experiments in highly variable cloud computing environments. ICPE 2017, 287-292. https://doi.org/10.1145/3030207.3030229
8. M. Kogias, S. Mallon, E. Bugnion. Lancet: A self-correcting latency measuring tool. USENIX ATC 2019. https://www.usenix.org/conference/atc19/presentation/kogias-lancet
9. B. Wydrowski, R. Kleinberg, S. M. Rumble, A. Archer. Load is not what you should balance: Introducing Prequal. NSDI 2024, 1285-1299. https://www.usenix.org/conference/nsdi24/presentation/wydrowski
10. J. Dean, L. A. Barroso. The tail at scale. Communications of the ACM 56(2), 74-80, 2013. https://doi.org/10.1145/2408776.2408794
11. N. Devi, S. Dalal, K. Solanki, S. Dalal, U. K. Lilhore, S. Simaiya, N. Nuristani. A systematic literature review for load balancing and task scheduling techniques in cloud computing. Artificial Intelligence Review 57, 276, 2024. https://doi.org/10.1007/s10462-024-10925-w
12. H. Saokar, S. Demetriou, N. Magerko, M. Kontorovich, J. Kirstein, M. Leibold, D. Skarlatos, H. Khandelwal, C. Tang. ServiceRouter: Hyperscale and minimal cost service mesh at Meta. OSDI 2023, 969-985. https://www.usenix.org/conference/osdi23/presentation/saokar
13. C. Ma, Y. Chi. Evaluation test and improvement of load balancing algorithms of Nginx. IEEE Access 10, 14311-14324, 2022. https://doi.org/10.1109/ACCESS.2022.3146422
14. Y. Lu, Q. Xie, G. Kliot, A. Geller, J. R. Larus, A. Greenberg. Join-Idle-Queue: A novel load balancing algorithm for dynamically scalable web services. Performance Evaluation 68(11), 1056-1071, 2011. https://doi.org/10.1016/j.peva.2011.07.015
15. R. Xie, I. Grosof, Z. Scully. Heavy-traffic optimal size- and state-aware dispatching. Proceedings of the ACM on Measurement and Analysis of Computing Systems 8(1), article 9, 2024. https://doi.org/10.1145/3639035
16. K. Kaffes, N. J. Yadwadkar, C. Kozyrakis. Hermod: Principled and practical scheduling for serverless functions. SoCC '22, 289-305, 2022. https://doi.org/10.1145/3542929.3563468
