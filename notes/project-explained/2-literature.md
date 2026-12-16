# 2. The literature

## How we searched, and what we kept

- Round 1 (12 to 13 Nov): 12 papers, each checked against the publisher's record.
- Round 2 (19 Nov): four searches: queueing theory, real systems, testbed comparisons, experiment method. 18 more papers.
- On 16 Dec we cut the list from 30 to the 16 that matter most. Every one is a published, peer-reviewed paper. The PDFs are in `paper/literature/papers/`. The 14 we dropped are in `paper/literature/dropped/`, with the reason for each at the end of this file.

## What the papers told us, in three lines

1. Our feedback rule is not new. It is called shortest expected delay (SED).
2. Theory says: with equal workers, SED acts like least unfinished requests. With one slow worker, knowing speed helps, most at heavy load.
3. Testbed studies are weak: averages only, 2 or 3 runs, simulators, and no measured monitoring cost. So our contribution is a careful comparison.

## The 16 papers, most important first

| # | Paper | What it says | What we took |
|---|---|---|---|
| 1 | Selen et al., Queueing Systems 2016 | Exact math for two servers of different speed under SED. Its rule (p. 2) is our formula. With equal speeds SED becomes join the shortest queue. SED is not exactly optimal (p. 3) | The name of our rule, and H1 |
| 2 | Abdul Jaleel et al., Queueing Systems 2022 | When servers differ, rules that ignore speed can do poorly (p. 2). At heavy load, how the job is assigned matters most (p. 5) | H2, and testing three rates |
| 3 | Gardner et al., Performance Evaluation 2021 | Defines SED-d: queue length scaled by speed (p. 2). At a speed ratio of 1.1, SED-d and plain shortest queue perform the same; as the gap grows, ignoring speed hurts (p. 11) | Support for H1 and H2 |
| 4 | Michaelis et al., L3, Middleware 2024 | Weight = 1 / ((in-flight + 1)² × latency), smoothed with an EWMA (p. 6). p99 68.8 ms against 93.0 ms for round-robin and 88.3 ms for C3, three runs (p. 11). Used under 1.5% of a vCPU (p. 8). A minimum weight keeps every server getting samples | The closest real system to our rule. Our probes do the job of its minimum weight |
| 5 | Aslanpour et al., FGCS 2024 | Weights from each node's measured throughput (Section 4.2, Eq. 2). Least-request beat the fixed weights, mainly at heavy load (p. 11). At least 3 runs, p90 only, a load generator that waits for replies, overhead not measured | Our weighted round-robin weights, per scenario. Also our closest testbed study, and its gaps are ours to fill |
| 6 | Papadopoulos et al., IEEE TSE 2021 | Eight rules for cloud experiments: fix the number of repeats, describe the setup, share code and data, report the spread, test significance, give units and cost (pp. 3 to 6). Over 90% of papers skip the significance test (p. 12) | 5 runs per condition, median with min and max, commit and config hash in every run, raw data kept |
| 7 | Abedi and Brecht, ICPE 2017 | Running all trials of one option and then all of the other made one system look up to 37.8% different from itself (Table 3, p. 5). Shuffling the order inside each round fixed it | Each round's order is shuffled with a saved seed |
| 8 | Kogias et al., Lancet, USENIX ATC 2019 | A load generator that waits for replies sends less when the system is slow, so the slow requests are hidden (p. 4, Fig. 1). First check that the planned load was really sent (p. 8) | Open-loop generator, send times logged, achieved rate checked |
| 9 | Wydrowski et al., Prequal, NSDI 2024 (Google) | Requests in flight and latency are better signals than CPU load | Our rule uses the same two signals |
| 10 | Dean and Barroso, The Tail at Scale, CACM 2013 | Users feel the slowest requests, and unequal parts make the tail longer | We report p95, not only the mean |
| 11 | Devi et al., Artificial Intelligence Review 2024 | In a review of 63 studies, CloudSim made up 51% of the tools used, Python 11% (p. 52, Fig. 10) | Why we use real VMs, not a simulator |
| 12 | Saokar et al., ServiceRouter, OSDI 2023 (Meta) | Picks the better of two servers by outstanding requests for 77% of calls | Least unfinished requests is a real default, not a toy |
| 13 | Ma and Chi, IEEE Access 2022 | Nginx's rules compared on averages, number of repeats not stated | The gap: we repeat 5 times and report p95 |
| 14 | Lu et al., Join-Idle-Queue, Performance Evaluation 2011 | What the dispatcher knows about the servers can be out of date | Our dispatcher counts unfinished requests itself, so counts are always current |
| 15 | Xie, Grosof and Scully, POMACS 2024 | Knowing each job's size cuts delay a lot at high load | p95 per image size. Our rules ignore size, and we say so |
| 16 | Kaffes et al., Hermod, SoCC 2022 | With very mixed job times and high load, a least-loaded rule is needed. All rules were given the same overhead | Scenario 2 mixes image sizes; all four rules share one forwarding path |

Papers 1 to 8 are the core: each one backs a hypothesis or a design choice. Papers 9 to 16 give context and back single claims.

The PDFs are free copies of the published papers. For Gardner (3), Papadopoulos (6), The Tail at Scale (10), Join-Idle-Queue (14) and Hermod (16) they are the authors' or a lab's copy rather than the publisher's file; we cite the published version.

## Careful wording

- Selen (1) solves the math. "SED is slightly worse at medium load" is something it cites from older work, not its own finding.
- Gardner (3) and Abdul Jaleel (2) study thousands of servers with known speeds. In their tests other rules beat SED, so nobody should say SED is best.
- Devi (11) reviews machine-learning schedulers, and 51% is CloudSim's share of the tools counted. Say "in a review of 63 studies", not "51% of all studies".
- Papadopoulos (6) asks for a statistical test. We chose the simpler non-overlapping range rule before any run, and the paper must say so.

## The gaps we fill

"Gap" means we didn't find it in our search, not that it doesn't exist.

| Gap | What others did | What we do |
|---|---|---|
| G1. All rules in all scenarios | A rule is missing: no feedback rule (13), no SED-style rule (5), only round-robin and C3 (4) | 4 rules × 3 scenarios × 3 rates |
| G2. Slow-request tail | Averages (13), or p90 (5) | p95 in every run |
| G3. Repeats | 3 runs (4, 5), or not stated (13) | 5 shuffled rounds, spread reported |
| G4. Cost of monitoring | Discussed, not measured (5) | Dispatcher CPU, choice time, probe count |
| G5. Theory in real conditions | Known speeds, endless queues (1, 2, 3) | Estimated speed, real image work, limited queue |
| G6. How a slow worker is made | Different hardware (5) or added delays (4) | A CPU quota, with throttling counters logged |
| G7. Image size | Size matters at high load (15) | p95 per size |
| G8. Out-of-date estimates | Studied by others (4, 12, 14) | Not studied by us, except counting probes |

## What we can't claim

- That the feedback rule is new. It is SED with a measured speed.
- That SED is optimal.
- That our results hold for clusters, service meshes or other clouds.
- That a CPU quota behaves like a slower machine.

## The 14 we dropped, and why

Listed from most to least useful. Any of them can come back if the paper needs its claim.

| Paper | Why dropped |
|---|---|
| Yassini et al., Horus, NSDI 2024 | Stale queue data makes dispatchers pile onto one server. Its point is already covered by L3 and Join-Idle-Queue |
| Tahir et al., IEEE Trans. Computers 2023 | Theory on late information and limited queues. Supports small design details only |
| Ugedal and Kumar, SBAC-PAD 2022 | On CPU quota throttling, but we only read the abstract |
| Ousterhout et al., Sparrow, SOSP 2013 | Old scheduler state hurts. Background only |
| Mitzenmacher, IEEE TPDS 2001 | The classic power of two choices. Background; papers 2 and 3 build on it |
| Lohumi et al., IEEE Access 2023 | A second survey. One survey (Devi) is enough |
| Wang, Feng and Cheng, IEEE/ACM ToN 2018 | Our copy is the arXiv preprint |
| Faridah and Suranegara, JAIC 2026 | Lower-tier journal in Indonesian |
| Eisenbud et al., Maglev, NSDI 2016 | Network-level balancing, not our layer |
| Adya et al., Slicer, OSDI 2016 | Background only |
| Detti and Funari, IEEE TNSM 2025 | Context only; large service meshes |
| Felter et al., ISPASS 2015 | Only needed if the paper discusses VM overhead; our copy is an IBM report |
| Kumar and Kumar, ACM CSUR 2019 | Closed access, no PDF |
| Shafiq et al., JKSU 2022 | No PDF; a survey like Devi |

বাংলায়: ৩০টা paper থেকে সবচেয়ে দরকারি ১৬টা রাখা হয়েছে, সবগুলো প্রকাশিত ও peer-reviewed। প্রথম ৮টা মূল: rule-এর নাম, H1, H2, weight, পরীক্ষার পদ্ধতি। বাদ দেওয়া ১৪টা `dropped/` folder-এ আছে।
