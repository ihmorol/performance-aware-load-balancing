# Free places to run the pilot and the main runs

Written 2026-12-16, after the Google Cloud sign-up did not work. Nothing here is a measurement of the experiment. Facts about the project come from the files named; facts about providers come from the pages under "Sources", read on 2026-12-16. Offers change, so check a page again on the day you sign up.

## What a platform has to give us

These needs come from main, not from taste. A platform that misses one of them changes the experiment.

| Need | Where it comes from |
|---|---|
| Each worker on its own Linux system with its own systemd. Both workers run as `plb-worker.service`, and the SSH backend reads `/sys/fs/cgroup/system.slice/plb-worker.service/cpu.max`, so two workers on one plain VM would clash. | `implementation/experiments/ssh_backend.py`, `implementation/setup/plb-worker.service`, `implementation/setup/plb-sudoers` |
| The generator and the dispatcher may share one 2 vCPU machine, each pinned to its own core with `CPUAffinity`, if the paper says so. | `implementation/cloud-deployment.md`, "The four VMs" |
| Root access, systemd as PID 1, and cgroup v2, so `systemctl set-property --runtime plb-worker.service CPUQuota=...` slows worker 2 in scenario 3. | `implementation/spec.md`, `notes/decisions.md` (2026-11-19) |
| SSH with keys between the machines over a private network. The generator never reaches the dispatcher over the internet. | `implementation/cloud-deployment.md` |
| The same CPU model on both workers, and a CPU that doesn't drop speed during a run (burstable CPUs need their credit balance recorded). | `implementation/cloud-deployment.md`, "Fairness rules for cloud runs" |
| Ubuntu 24.04 and Python 3.12. | `notes/decisions.md` (2026-11-19) |
| Enough unbroken time for the pilot, the dry run, and 180 main runs on one set of machines. | `implementation/cloud-deployment.md`: "All runs, pilot included, use one set of four VMs." |

One point decides more than any price. The pilot sets values for the hardware it runs on: capacity, weights, D, T, and the steal limit. Values from a pilot on one platform don't carry over to main runs on another. So the platform for the pilot has to be the platform for the main runs. A run somewhere else tonight can still check that the tools work end to end, but its numbers can't go into `notes/decisions.md`.

This PC, checked on 2026-12-16: AMD Ryzen 5 5600G (6 cores, 12 threads), 13.9 GB RAM with 4.1 GB free at the time of the check, Windows 11 Enterprise with the hypervisor present, WSL not installed. Those numbers match the "teammate's PC" in the 2026-11-19 decisions.

## Options at a glance

"Fits" means the code runs on it unchanged and the fairness rules can hold.

| # | Option | Card | Someone must approve | Fits | Time limit | Can start today |
|---|---|---|---|---|---|---|
| 1 | This PC: one Multipass VM with four LXD containers | No | No | Yes; the quota check passed on 2026-12-16 | None | Yes |
| 2 | GitHub Actions runner with four LXD containers | No | No | Pilot yes; main runs only with care | 6 hours per job | Yes |
| 3 | Azure for Students | No | Microsoft's student check | Yes, with credit tracking | $100 credit | Maybe |
| 4 | AWS Free plan, new sign-up | Usually not | No | Yes, with credit tracking | 6 months, $100 to $200 | Maybe |
| 5 | iximiuz Labs playground, free plan | No | No | Smoke test only | 1 hour per day | Yes |
| 6 | BdREN Nova VMs | Not stated | University IT | Probably | Not stated | No |
| 7 | AWS Academy Learner Lab | No | A teacher | Probably | Session timer | No |
| 8 | CloudLab | No | A faculty project lead | Yes, best fairness | Per experiment | No |
| 9 | Webdock University Program | Not stated | A professor | Not known | Set per university | No |
| 10 | University lab PCs | No | The department | Yes | Lab hours | Maybe |
| 11 | Oracle Always Free | Yes | No | No | None | No |
| 12 | DigitalOcean through the GitHub Student Developer Pack | Card or PayPal | GitHub student check | Yes, with credit tracking | 1 year, $200 | No |
| 13 | iximiuz Labs Tinkerer plan | Paid, $2.40 a month | No | Probably | 24 hours per session | No |
| 14 | Google Cloud with a different card | Yes | No | Yes, the original plan | 90 days, $300 | Only if a card passes |

## Options that can start today

### 1. This PC: one Multipass VM with four LXD containers

Install Multipass. Version 1.17 runs VMs through Windows' Host Compute System and needs only the Virtual Machine Platform feature, which is already on here. Launch one Ubuntu 24.04 VM with 4 vCPUs and about 3 GB of RAM. Inside it, install LXD (`sudo snap install lxd`, then `lxd init --auto`) and launch four Ubuntu 24.04 system containers named `plb-gen`, `plb-disp`, `plb-w1`, and `plb-w2`, each pinned to its own vCPU (`lxc config set plb-w1 limits.cpu 2-2` and so on). A system container boots its own systemd, so from the code's side each one looks like a small VM: the units, the sudoers file, `deploy.sh`, and the SSH backend work as they are, with the LXD bridge on the same addresses as `config/cloud.toml`. The steps are in `implementation/setup/pc.md`.

Why it's first: no card, no account, nobody to wait for, no time cap, and the pilot and all 180 main runs stay on one platform. Both workers have the same CPU model by definition. Four containers share one kernel, so they need far less RAM than four VMs; I have no measured figure, so check `free -m` during the first pilot run.

What can go wrong:

- The scenario 3 quota. systemd inside a container can set `CPUQuota` only if LXD hands the cpu controller to the container. No page I read confirms this for LXD or Incus. It takes ten minutes to check: inside `plb-w2`, `cat /sys/fs/cgroup/cgroup.controllers` has to list `cpu`, and the pilot's quota check has to show `nr_throttled` rising. If it fails, use four small Multipass VMs instead (Multipass defaults to 1 GB each; 512 MB to 768 MB may be enough for these services, but that's a guess to check).

  Checked on 2026-12-16 with `implementation/setup/pc-lxd.sh`: it works. In `plb-w2`, a test unit with `CPUQuota=50%` showed `cpu.max` as `50000 100000` and `nr_throttled` at 29. The scenario 3 smoke run then showed worker 2's `nr_throttled` rising from 7 to 10 while worker 1 stayed at 0. That run used the sampler fix from PR #29.
- The VM's internet. Found on 2026-12-16: Windows' NAT for the Multipass network sends the VM's packets out and drops every reply, so the VM can't download anything. Setup downloads now go through an ssh tunnel to a proxy on Windows, and the testbed has no internet during runs. The details are in `implementation/setup/pc.md`.
- Noise from Windows. Other programs on this PC share the CPU, and Hyper-V doesn't pin VM cores to real cores. Close other programs during runs and note what was open. The CPU steal column may not show contention from Windows.
- The paper. This returns to the frozen idea of one PC, with containers in one VM in place of three VMs. The owner has to record it in `notes/decisions.md` as a row that replaces the 2026-11-23 move to the cloud.

Skip WSL for this. WSL2 starts with both cgroup v1 and v2 and keeps the controllers in v1, so the quota needs a kernel command line change first.

### 2. GitHub Actions runner with four LXD containers

The repository is public (`gh repo view` on 2026-12-16), and public repositories get the standard Linux runner for free: 4 CPUs, 16 GB RAM, 14 GB SSD. GitHub's docs say each runner "is a new virtual machine" and that Linux runners use passwordless `sudo`. Canonical's `setup-lxd` action installs LXD on a runner, and its example launches `ubuntu:24.04`. Inside the job you build the same four containers as in option 1, run the pilot steps, and upload the results as an artifact.

Why it's useful: free, no card, a clean machine each time, and no Windows programs in the background. It's the quickest way to see every tool run end to end tonight without using this PC's RAM.

What can go wrong:

- A job stops after 6 hours, and the next job gets a new VM, maybe on a different CPU model. One pilot can fit in one job. The 180 main runs would span several jobs, which breaks "one set of VMs" unless each job carries whole rounds and the CPU model is checked against the pilot's.
- The 4 vCPUs are probably two cores with two threads each. Check `lscpu -e` in the job and pin the two workers to different cores.
- GitHub's terms limit hosted runners to work related to the "production, testing, deployment, or publication" of the repository's software. Load testing the repository's own code fits that reading, but long heavy jobs could still be flagged.
- It needs a workflow file under `.github/workflows/`. That's new setup, not a change to the pipeline.
- The artifacts of a public repository are public.

### 3. Azure for Students

This is the fallback `implementation/cloud-deployment.md` already describes step by step. Microsoft's page says "No credit card required": $100 a year, verified through a school email, for students aged 18 or over at an accredited degree-granting institution.

The risk is eligibility. On 2026-02-24 a student at Hamdard University Bangladesh, with a verified GitHub Student Developer Pack, got "You're not eligible" on Microsoft Q&A. A moderator listed possible reasons, among them a university missing from Microsoft's records and a regional limitation, and the thread shows no fix. It costs ten minutes to try with a university email. If it works, the free sizes are burstable, so record "CPU Credits Remaining" before and after every run as the deployment guide says, and check the vCPU quota first (forum reports say 4).

### 4. AWS Free plan, new sign-up

AWS's sign-up page now says most new customers "will not be required to provide a payment method", though it may ask for one "in some cases". New accounts get $100 in credit and up to $100 more, for 6 months. Accounts made after 2025-07-15 can use t3.micro, t3.small, t4g.micro, t4g.small, c7i-flex.large, and m7i-flex.large.

All of those are burstable or flex types, which `implementation/cloud-deployment.md` already calls weak: t3.small has a 20% baseline, and the flex types reach full speed "a majority of the time". The setup guide has no AWS steps, but the code needs none, since it only uses `ssh`, `scp`, and the config. The version record reads only Google and Azure metadata, so it will write "unknown" for the provider fields, and those go into the paper by hand. Worth ten minutes to see whether the sign-up asks for a card from Bangladesh.

### 5. iximiuz Labs playground, free plan

The MiniLAN (Ubuntu) playground gives four real VMs, each with "its own kernel, root filesystem, network interface, and init system", on one private network, with no install. The free plan allows "1 hour" of runtime a day, one playground at a time, up to 2 CPU and 4 GB per VM and 5 CPU and 8 GB per playground, no saved disks, and internet access only to "safe destinations", which may block `pip install` or a GitHub clone.

One hour is enough to deploy and run one smoke run per scenario, including the scenario 3 quota. It is not enough for the pilot, and the CPUs are probably shared with other users.

## Options that need a teacher or the university

These take days, not hours, but options 6 and 8 would be better homes for the main runs than anything above.

### 6. BdREN Nova

The Bangladesh Research and Education Network runs VMs on Proxmox for member institutions, with full root access. Its page gives no price or eligibility rules. One blog post says BdREN can give free VPS to public university students; that's unverified. Ask university IT whether the university is a member and whether a course project can get four small VMs on one private network.

### 7. AWS Academy Learner Lab

A teacher at a member institution opens a class, and students get a sandbox with credits and no card. A session ends when its timer runs out, and instance types and counts are limited; each course page lists its own limits. Only useful if the university is already an AWS Academy member.

### 8. CloudLab

Free bare-metal machines for research and teaching. Identical machines on a private network would give the fairest setup on this list, with no other tenants. CloudLab requires project leaders to be "faculty, senior research staff", so a supervisor has to open the project. Its docs don't say whether universities outside the US qualify.

### 9. Webdock University Program

"A professor contacts Webdock and signs his university up for free", and students then log in with a university email. The page gives no server specs and doesn't say whether the servers are full VMs, so whether systemd quotas work is unknown.

### 10. University lab PCs

Two or three identical lab machines on a wired network, each running Ubuntu 24.04 (installed or from a live USB with persistence), give real cores, the same CPU model on both workers, and no hypervisor. It needs the department's permission and a lab that can stay booked for long sessions. Not checked on the web, since it depends on our own department.

## Options that need a card or payment

- Oracle Always Free. A card is needed for identity checks. Third-party reports from 2026 say the Arm A1 allowance was cut in half, to 1,500 OCPU hours and 9,000 GB-hours a month (about 2 OCPUs and 12 GB), and the two AMD micro VMs are too weak for the dispatcher. It doesn't fit.
- DigitalOcean through the GitHub Student Developer Pack. $200 for one year, but a DigitalOcean moderator says verification needs a card or PayPal, and some students report that PayPal alone wasn't accepted.
- iximiuz Labs Tinkerer plan. $2.40 a month after a regional discount, with sessions of up to 24 hours. Not free, and the payment method isn't stated.
- Google Cloud with a different card. This keeps the documented plan (t2d-standard-1, whole cores, no bursting) if any member's card allows international USD payments.

## Checked and ruled out

- Google Cloud education credits. They need no card, but Bangladesh is not on Google's country list (India and Pakistan are).
- IBM LinuxONE Community Cloud. Free for 120 days with no card, but the guests are s390x mainframe VMs, and nothing I found says several guests share a private network.
- Codespaces, Gitpod, Google Cloud Shell, Colab, Kaggle, Render, Railway, and Koyeb. They run containers without systemd as PID 1, so `systemctl set-property` can't apply the quota. `implementation/spec.md` already rules out Colab.
- One VM running both workers as plain services. Both use the unit name `plb-worker.service`, so the second would replace the first.
- Members' laptops as separate machines over Wi-Fi. The workers would have different CPU models, and Wi-Fi delay would end up inside every response time.

## Suggested order for tonight

1. Choose the platform for the pilot and the main runs together. My suggestion is option 1: it's the only one that is free, needs nobody's approval, has no time cap, and can carry all 180 runs.
2. Do the ten-minute quota check from option 1 before anything else. If the cpu controller isn't there, switch to four small Multipass VMs. (Done on 2026-12-16; it passed.)
3. At the same time, one member tries Azure for Students and the AWS sign-up, ten minutes each. If one gives four VMs without a card, the team can pick it instead and accept burstable CPUs with credit records.
4. If the PC route fails tonight, run the tools end to end on a GitHub Actions runner (option 2) and call it a tooling run. Its values don't go into `notes/decisions.md` unless the main runs also go there.
5. The owner records the chosen platform in `notes/decisions.md` before the pilot starts.

## Sources

Read on 2026-12-16.

- Google Cloud education credits, eligible countries: https://support.google.com/google-cloud-higher-ed/answer/10723190?hl=en
- Google Cloud education credits, redeeming: https://docs.cloud.google.com/billing/docs/how-to/edu-grants
- Azure for Students: https://azure.microsoft.com/en-us/free/students and https://learn.microsoft.com/en-us/azure/education-hub/about-azure-for-students
- Bangladeshi student blocked from Azure for Students: https://learn.microsoft.com/en-us/answers/questions/5785964/urgent-azure-for-students-eligibility-block-github
- AWS sign-up without a payment method: https://aws.amazon.com/resources/create-account/ and https://aws.amazon.com/free/faqs/
- AWS free-plan instance types: https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html
- GitHub-hosted runners: https://docs.github.com/en/actions/reference/runners/github-hosted-runners
- GitHub Actions job limit: https://docs.github.com/en/actions/reference/limits
- GitHub terms for Actions: https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features
- LXD on GitHub runners: https://github.com/canonical/setup-lxd
- WSL2 cgroup v2: https://github.com/spurin/wsl-cgroupsv2
- Multipass: https://canonical.com/multipass/docs/latest/how-to-guides/manage-instances/create-an-instance/
- iximiuz Labs: https://labs.iximiuz.com/playgrounds/mini-lan-ubuntu, https://labs.iximiuz.com/pricing/tinkerer, https://labs.iximiuz.com/docs/playgrounds/what-are-playgrounds
- BdREN Nova: https://nova.bdren.net.bd/services/virtual-machines and https://pulse.apan.net/?p=920
- AWS Academy Learner Lab (third-party copy of the guide): https://cyberlab.pacific.edu/courses/comp175/resources/aws-academy
- CloudLab: https://docs.cloudlab.us/users.html
- Webdock University Program: https://webdock.io/en/university-program
- Oracle Always Free: https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm and https://www.linuxtoday.com/blog/oracle-quietly-cuts-free-tier-ampere-a1-resources-in-half/
- DigitalOcean student credit: https://www.digitalocean.com/github-students and https://www.digitalocean.com/community/questions/digital-ocean-in-github-developer-is-useless-sign-in-without-payment-method
- IBM LinuxONE Community Cloud: https://community.ibm.com/community/user/blogs/bruce-gilkes1/2023/03/28/get-access-to-linuxone
