# Performance-aware load balancing: a repeatable comparison of four routing rules on a small testbed

Ikramul, Omlan, Mahim

Draft started 2026-12-23. Sections 5.6 to 5.8, the abstract's result sentences, and the conclusion wait for the main runs. Nothing below states a result that has not been measured.

## Abstract

[Written last, from the results.]

## 1. Introduction

A load balancer decides which server handles each request. The simplest rule, round-robin, gives every server the same number of requests. That works when requests need similar effort and servers run at the same speed. Neither holds in many cloud services. Dean and Barroso describe how uneven components and interference stretch the slowest responses, even at moderate load [10], and Google's Prequal work argues that balancing CPU load is the wrong target, because requests in flight and latency say more about where the next request should go [9].

The alternatives are well known. Weighted round-robin fixes the share of each server in advance. Least connections, here counted in requests and called least unfinished requests, sends work to the server with the shortest backlog. A rule that also uses each server's recent processing time can tell a short queue on a slow server from a short queue on a fast one, but it has to collect that information while the system runs.

What we did not find is a small, controlled comparison of all of these under the same conditions. Testbed studies leave out a rule, report averages, or repeat runs two or three times (Section 3.4). In a review of 63 studies, CloudSim made up 51% of the tools used [11], so much of the evidence comes from simulation.

This paper asks:

> Which routing rule keeps response time low when request sizes differ and workers have unequal speed, and does knowing each worker's recent processing time pay for the extra monitoring it needs?

We built a testbed with one dispatcher and two image processing workers and ran four rules through three scenarios at three request rates, five times each, for 180 runs. We make three contributions:

1. Every rule runs in every scenario at every rate, with the same request schedule, so a difference between two rules cannot come from a difference in load (Sections 5.3 and 5.4).
2. We report the 95th percentile (p95) response time per run and per image size, with the spread over five shuffled rounds, and we count failed requests as slow so that no rule looks fast by refusing work (Section 5.5).
3. We measure what the feedback rule costs: dispatcher CPU time, time to choose a worker, and probe requests (Section 5.8).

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

The system has four machines: a load generator, a dispatcher, and two workers. They are Linux containers (LXD, Ubuntu 24.04) inside one virtual machine on a desktop PC with an AMD Ryzen 5 5600G processor (6 cores, 12 threads), 13.9 GB of RAM, and Windows 11. The virtual machine has 3 GB of RAM and 8 virtual CPUs, which appear as 4 cores with 2 threads each. Each container is pinned to its own core and the second thread stays idle.

That pinning came from a mistake. In the first pilot the two workers shared one core, and each ran about 2.2 times slower while the other was busy. We discarded those measurements and gave every container its own core. CPU steal read zero during that contention, so on this setup zero steal does not show that the workers were undisturbed.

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

We changed that rule once, after 72 runs. Other programs on the PC had started to use much of the processor, and late sends rose from at most 59 ms to more than 2 s. We then decided to throw out and repeat every run made while the PC was busy. The time of the run decides, whatever its result, and we made the change before looking at any response time from the affected runs. After the first repeats we also found that our check for a quiet PC read the wrong Windows counter, so 6 repeats had to be repeated again. In all, 18 runs were thrown out: 10 first attempts and 6 repeats in round 2, and 2 runs in round 3. [Update the count after the last run.] Their files are kept, and Section 5.6 says whether any verdict changes when the first attempts are used.

From the final restart in round 2 onward, the runs started only after Windows had stayed under 25% of the processor for 10 minutes, and its load was logged every minute. The load was not measured during the 62 earlier runs that we kept. One of them sent a request 59 ms late, above our 50 ms limit for flagging a run. Flagged runs stay in the results.

### 5.5 Metrics and comparison rule

Response time is measured on the generator's clock, from the moment a request was planned to go out until the whole reply has arrived. A request that leaves late therefore counts the delay instead of hiding it. For each run we compute the mean and p95, p95 per image size, successful requests per second, and failures by type.

Comparisons use the p95 over all measured requests, where a failed request counts as slower than any success. Otherwise a rule could improve its p95 by refusing work. If more than 5% of requests fail, that p95 has no finite value and we write "over 5% failed".

For each condition we report the median of the five runs with their minimum and maximum. We never pool requests from different runs, and we make no claim of statistical significance.

### 5.6 Response time

[After the main runs.]

### 5.7 Throughput and failures

[After the main runs.]

### 5.8 Overhead of the feedback rule

[After the main runs.]

## 6. Challenges and limitations

- The four machines are containers in one virtual machine on one PC. They share its memory, and Windows and other programs share the processor with them. Shuffled rounds spread such disturbance over all rules but do not remove it. It was strong enough to make us repeat runs under a rule changed during the experiment, and for the first 62 kept runs we know the send times but not the load of the PC (Section 5.4).
- There are two workers and one dispatcher. Nothing here shows how the rules behave in a cluster or with several dispatchers.
- The slowed worker stays slow for the whole run, so we test unequal speed and not a sudden change.
- A CPU quota pauses a worker in bursts and does not stand for every kind of slow machine.
- The average processing time mixes image size with worker speed. After one large image a healthy worker looks slow for a while. Probes use a small image and can make an idle worker look faster than it is for mixed traffic.
- Non-overlapping ranges over five runs are a cautious reading aid, not a statistical test.
- The requests and the images are synthetic.

We planned to use VirtualBox on a team member's PC and then rented cloud machines. The first lacked free memory and the cloud sign-up did not work out, which is why the final testbed is one PC.

## 7. Future work

A worker whose speed changes during a run would test what fixed weights cannot do: adapt. Other useful steps are an estimate per image size, more workers, several dispatchers with separate counts, and the same runs on rented cloud machines.

## 8. Conclusion

[After the main runs.]

## Use of AI tools

We used Claude, an AI assistant, to write much of the code, to choose the final experiment settings from the pilot data, to run the experiments, and to draft this paper. The settings and their reasons are in `notes/freeze-2026-12-23.md`. [The team confirms this statement and the course's rule on AI use before submission.]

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
