# 1. The project

## The question

We have one dispatcher and two workers. Every request is an image to resize. The dispatcher picks a worker for each request.

Does it help to watch how fast each worker has been lately? And is that help worth the cost of watching?

Our contribution is a fair, repeatable comparison of four rules. We don't offer a new rule.

## The four rules

| Rule | How it picks | Looks at the workers? |
|---|---|---|
| Round-robin | Takes turns: w1, w2, w1, w2 | No |
| Weighted round-robin | Takes turns with fixed shares, such as 3 for w1 and 1 for w2. The shares are measured before the runs | No |
| Least unfinished requests | Picks the worker with fewer requests sent and not yet answered | Yes, the count |
| Feedback rule | Picks the smaller (unfinished + 1) × recent average time | Yes, count and speed |

The feedback rule in one example: w1 has 2 unfinished requests and takes 100 ms each, w2 has 0 and takes 500 ms. Score w1: 3 × 100 = 300. Score w2: 1 × 500 = 500. The feedback rule picks w1. Least unfinished requests picks w2, because 0 is less than 2.

"Recent average time" is an EWMA: each new time moves the average part of the way toward it, 20% in development. The pilot picks the final share.

## The setup

Four cloud VMs, 1 vCPU each:

- generator: sends the requests, and runs the orchestrator that controls each run
- dispatcher: applies the rule
- worker 1 and worker 2: resize the images, one at a time

The images are made by code from a seed, in three sizes: small, medium, large.

## The three scenarios

1. Uniform: only medium images, equal workers.
2. Mixed: all three sizes, equal workers.
3. Slowed worker: all three sizes, and worker 2 gets a CPU quota (Linux lets it use only part of the CPU).

## The plan

- 4 rules × 3 scenarios × 3 request rates = 36 conditions.
- One round runs all 36 once, in a shuffled order. Five rounds: 180 runs.
- The load generator sends requests at planned random times (a seeded Poisson schedule) and never waits for replies. This is called open loop.
- Every rule in the same round, scenario and rate gets exactly the same requests.

## What we measure

- p95 response time: 95% of successful requests finished this fast or faster. Also the mean, and p95 per image size.
- Throughput: successful requests per second.
- Failures, by type: rejected (queue full), expired, timed out, error.
- The cost of watching: dispatcher CPU time, time spent choosing a worker, number of probes.
- CPU and RAM of every machine, once a second.

## How we decide a rule is better

For each condition we get five p95 values, one per round. Two rules differ clearly only when their five values don't overlap at all: the slowest run of one is faster than the fastest run of the other. Otherwise we say "no clear difference". No statistical test. This rule was fixed before any run.

## What we expect (written before any run)

- H1. Scenarios 1 and 2: feedback and least unfinished requests show no clear difference.
- H2. Scenario 3: feedback and weighted round-robin beat round-robin and least unfinished requests, more so at the highest rate.
- H3. At the lightest rate, no rule clearly beats another.

## What we don't claim

- A new algorithm.
- That results hold for other clouds, bigger clusters, or more than two workers.
- That a CPU quota is the same as a slower CPU.
- That the feedback rule is the best possible rule.

## Where we are

Done: proposal (12 Nov), literature review (19 Nov), the code and its tests (19 Nov to 12 Dec).

Next: get a cloud account (the only blocker), run the pilot on four VMs to set the open values, freeze the config, pass a dry run, then the 180 main runs, then the analysis and the paper.

বাংলায়: আমরা চারটা rule তুলনা করছি। Feedback rule প্রতিটা worker-এর সাম্প্রতিক speed দেখে। প্রশ্ন হলো speed দেখার সুবিধা তার খরচের চেয়ে বেশি কিনা। ৩৬টা condition, ৫ round, মোট ১৮০ run। এখনো cloud-এ কিছু চলেনি।
