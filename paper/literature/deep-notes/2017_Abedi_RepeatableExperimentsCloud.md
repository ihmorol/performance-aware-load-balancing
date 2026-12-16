# Conducting repeatable experiments in highly variable cloud computing environments (Abedi and Brecht, 2017)

Group B, method. Number 7 of the 16 papers on the reading list. PDF: [2017_Abedi_RepeatableExperimentsCloud.pdf](../papers/2017_Abedi_RepeatableExperimentsCloud.pdf), 6 pages. Page numbers below are PDF pages. Add 286 to get the printed page (PDF page 1 is printed page 287).

## Full citation

Ali Abedi and Tim Brecht. "Conducting Repeatable Experiments in Highly Variable Cloud Computing Environments." In Proceedings of the 8th ACM/SPEC International Conference on Performance Engineering (ICPE '17), L'Aquila, Italy, April 22 to 26, 2017, pages 287 to 292. DOI 10.1145/3030207.3030229.

Checked against the PDF's first page and [the summary](../summaries/2017_Abedi_RepeatableExperimentsCloud.md). They agree. The PDF doesn't print "8th"; that comes from the summary's Crossref check.

## How much we read

Full. All 6 pages, with Tables 1 to 3 and Figures 1 to 7.

## In one paragraph

Cloud VMs don't run at the same speed from hour to hour. The authors ask whether the usual ways of comparing two systems in the cloud can be trusted. They run no new experiments. They take a month of hourly benchmark scores that another group (Schad et al., 2010) measured on Amazon EC2, label slices of the same trace "A" and "B", and compare them the way researchers usually do. A and B are the same system, so any significant difference is false. Running all trials of A and then all of B produced false differences in up to 14.9% of comparisons, and a false gap as large as 37.8%. Taking turns (A, B, A, B) helped, but a regular pattern in the cloud still fooled it once. Shuffling the order inside each round, which they call RMIT, gave no false differences in the three traces they show. Their advice is to always randomize the order.

## Why it matters to us

This paper is our source for the run order. We run all 36 conditions once per round, five rounds, and shuffle the order in each round with a saved seed ("Matrix and repetitions" in `paper/revised-proposal.md`). That is RMIT, with our 36 conditions as the alternatives and each round as a block. It also backs gap G3 (repeats and spread). And it warns us that a gap between two rules can come from the cloud's mood that hour, not from the rules.

## The problem

Cloud performance drifts because VMs share hosts, disks and networks with other customers. If A happens to run in a good hour and B in a bad one, the gap looks like a property of A and B. Confidence intervals don't fix this, because the noise moves over time instead of sitting inside each set of trials.

## What they did

- Data: traces from Schad et al. (2010). CPU and memory (Ubench), disk (Bonnie++) and network benchmarks ran once an hour for a month on EC2 small and large instances in the US and the EU (p. 3, Tables 1 and 2). There's no web service and no load balancer.
- Four ways to order trials (Figure 1, p. 2): single trial, multiple consecutive trials (MCT), multiple interleaved trials (MIT), and randomized multiple interleaved trials (RMIT).
- For MCT they took 20 trials of A, then 20 of B, and compared the means with 95% confidence intervals. Non-overlapping intervals counted as "different" (p. 4). They slid this along the whole month to see what happens at different times of day, and got similar results with 5 and 10 trials (p. 4).
- Metrics: the ratio of flawed experiments (RFE), meaning the share of A-versus-B comparisons with non-overlapping intervals, and the largest false difference (p. 5).
- A check of practice: the methods used in the 38 papers of SoCC 2016 (Section 3.1, p. 2).

## What they found

- Of the 38 SoCC 2016 papers, 9 ran on public clouds. Single trial was used by 7 of these and MCT by 4, and no other method appeared (Section 3.1, p. 2). Section 4.1 (p. 3) says 11 of the 38 used single trial, which seems to include papers run on research clusters.
- The spread is large. CPU scores for large US instances range from 116,243 to 558,446 (Table 2, p. 3). The coefficient of variation runs from 0.07 to 0.24 across traces (Table 2).
- Single trial: in the CPU trace, 20% of back-to-back trial pairs differ by more than 100%. Even memory, the steadiest trace, has 17% of pairs differing by more than 20% (Figure 3, Section 4.1, pp. 3 to 4).
- MCT: RFE is at least 4% for every trace except two disk traces (0.0%), and reaches 14.9% (CPU, large, EU). The largest false difference is 37.8% (CPU, small, US), reported as significant at 95% confidence (Table 3, p. 5). An extra Azure network trace gave RFE 14.3% and a largest false difference of 16.6% (p. 5).
- MIT: no false differences in the small-instance CPU and memory traces (Figures 4-b and 5-b), but a regular odd-even pattern between hours 100 and 180 gave 3 false results in the large US CPU trace (Figures 6-b and 7, pp. 5 to 6).
- RMIT: no non-overlapping intervals in the three traces shown (Figures 4-c, 5-c and 6-c, p. 6).
- Large variation can still hide small real differences, even with RMIT (p. 6).

## Limits

Stated by the authors:

- Trials run one after another on one VM. Running alternatives in parallel on many VMs is left for future work (Section 5, p. 6).
- The traces are from 2010. They argue age doesn't matter because they test methods, not performance, and cite a 2016 study with equal or higher variation (p. 3).
- With large variation, RMIT can't separate small differences (p. 6).

What we see:

- There's no real experiment. A and B are slices of one trace, so no workload or load balancer is involved.
- RMIT is shown on only three traces, in figures. There's no table for RMIT across all traces like Table 3 for MCT.
- They call two results different when 95% confidence intervals don't overlap. We use a different rule: the five-run minimum-to-maximum ranges must not overlap.
- Each point is one hourly benchmark. Our runs last minutes, so the timing of cloud noise may look different for us.

## What we take from it and what we must not claim

We take:

- Shuffle the order of the 36 conditions in every round, and save the seed.
- Never run the five repeats of one rule back to back.
- Report the spread across rounds, since a gap can be noise in time.

We must not claim:

- That shuffling makes our results right or removes cloud noise. It spreads the noise fairly over the rules. It doesn't remove it.
- That Abedi and Brecht tested load balancers or web services. They replayed benchmark traces.
- That 38% was measured between two live systems. It is the largest false gap found by replaying a 2010 trace under MCT (Table 3, p. 5).

## Words to know

| Word | Plain meaning |
|---|---|
| Trial | One measurement, one run of a benchmark |
| Alternative | One of the things being compared, here A or B |
| Round | One trial of every alternative |
| MCT | Run all trials of A, then all trials of B |
| MIT | Take turns: A, B, A, B |
| RMIT | Take turns, but shuffle the order inside every round |
| Randomized block design | Split time into blocks, test every option once per block, in random order |
| Confidence interval | A range around a mean that should contain the true mean, here at 95% |
| RFE | The share of comparisons that wrongly found a difference |
| Coefficient of variation | Standard deviation divided by the mean, a spread measure without units |

## Where to look in the PDF

- Figure 1 (p. 2) draws the four orders as strings of letters. It's the clearest picture for "why we shuffle".
- Table 3 (p. 5) lists the false differences under MCT, with the 37.8% figure.
- Figures 6 and 7 (pp. 5 to 6) show plain turn-taking failing on a regular pattern, and RMIT fixing it.

## If the teacher asks

| Question | Short answer |
|---|---|
| Why do you shuffle the order each round? | Cloud speed drifts. Abedi and Brecht found that running all of one alternative and then the other made a system look up to 37.8% different from itself (Table 3). Shuffling inside each round gives every rule the same chance of a good or bad hour |
| Isn't taking turns enough? | Not always. In one trace a regular pattern hit odd trials harder than even ones, so taking turns gave false differences (Figures 6-b and 7). A random order breaks that link |
| Did they test load balancers? | No. They replayed hourly CPU, memory, disk and network benchmarks from EC2 in 2010. We borrow their method, not their numbers |
| Does shuffling make five runs enough? | No. It makes the comparison fair, not precise. With large variation small real differences stay hidden, as they say on p. 6. That's why we call a difference clear only when the five-run ranges don't overlap |
| Is a 2010 trace still valid? | They argue it is, because they test methods, and a 2016 study they cite found equal or higher variation (p. 3). The method is what we use, and it doesn't age |

## বাংলায়

বাংলায়: cloud-এ VM-এর speed সময়ের সাথে বদলায়, তাই একটা rule-এর সব run পরপর চালালে ভুল পার্থক্য দেখা যায়। এই paper-এ একই system নিজের থেকে 37.8% আলাদা দেখিয়েছে, তাই আমরা প্রতি round-এ ৩৬টা condition-এর order random করি।
