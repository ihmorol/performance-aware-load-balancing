# Performance-aware load balancing

A comparison of four load balancing rules on a small testbed of four Ubuntu Server machines: one dispatcher, two image processing workers, and one that sends the load. All four are containers in one VM on one PC. The dispatcher routes resize and recompression requests by round-robin, weighted round-robin, least unfinished requests (least connections counted in requests), or a rule that tracks each worker's recent processing time. We measure response time, throughput, failures, and resource use across three scenarios: uniform images, mixed sizes, and mixed sizes with one slowed worker.

The research question: when does knowing each worker's recent speed improve routing enough to justify the extra monitoring?

Our contribution is a fair, repeatable comparison. Not a new algorithm, and no claim that the feedback rule always wins.

## Status

The proposal stage is done. Its artifacts are frozen in `final/`. The current plan is `paper/revised-proposal.md` (2026-11-19), which keeps the frozen theme and fixes wording and open details. The build follows `implementation/spec.md` in the issue order of `implementation/ORCHESTRATION.md`. The code for every build issue (#2 to #7) and the analysis (#25) is merged. The testbed is four LXD containers in one VM on the team PC (`implementation/setup/pc.md`), because neither the teammate's VirtualBox plan nor the cloud sign-up worked out. The pilot ran on 2026-12-17 (`notes/pilot-2026-12-17.md`), and the settings for the main runs were frozen on 2026-12-23 (`notes/freeze-2026-12-23.md`). The 180 main runs finished on 2026-12-24. Other programs on the PC had slowed many of the first 62, so those 62 were repeated for a second analysis; `results/README.md` says what is in each folder. The term paper has a full draft in `paper/draft.md`. Still to come: the team reads and checks the draft, adds full names and IDs, and confirms the course's rule on AI use.

## Team and proposal slides

| Member | Slides | Focus |
|---|---|---|
| Mahim | 1 to 3 | Motivation and research question |
| Ikramul | 4 to 6 | Objectives, rules, architecture |
| Omlan | 7, 8, 10 | Experiment plan, contributions, closing |

Slide 9 (references) is backup only. The talk goes from slide 8 to slide 10.

## Finalized files

All five live in [final/](final/):

- `Performance-Aware Load Balancing.pptx`, the slide deck
- `Performance-Aware Load Balancing.pdf`, the same deck as PDF
- `Cloud_Load_Balancing_Presentation_Guide.docx`, the per-slide speaking guide
- `Performance_Aware_Load_Balancing_Defense_Study_Guide_EN_BN.md`, defense prep in simple English and Bangla
- `Cloud Computing Project_Term paper Guidelines.pdf`, the course requirements

New to the project? Start with [notes/team-guide.md](notes/team-guide.md), which explains load balancing, VMs, the plan, and who does what from scratch. Then read the defense study guide and the deck.

## Layout

| Path | Contents |
|---|---|
| `final/` | Frozen deliverables, do not edit |
| `paper/` | Term paper workspace |
| `implementation/` | Dispatcher, workers, experiments, and the testbed setup (on the team PC) |
| `results/` | Measurements, one folder per scenario |
| `notes/` | Decisions and open questions |
| `skills/` | The writing rules used across this repo |

## Writing rules

Every document here follows [AGENTS.md](AGENTS.md). In short: use the words the team already uses, otherwise simple common words, skip AI-typical vocabulary and patterns, and never dress up planned work as finished work. The full rulebook is vendored in `skills/`.

## For AI agents

Read [AGENTS.md](AGENTS.md) before writing anything. It is binding.
