# Running the pilot on the team PC

Written 2026-12-16. The plan is option 1 of `notes/free-compute-options.md`: one Multipass VM on this PC, with four LXD system containers inside it named `plb-gen`, `plb-disp`, `plb-w1`, and `plb-w2`. They use the same internal addresses as `config/cloud.toml`, so that config, `deploy.sh`, `provision.sh`, and the SSH backend work as they are. Each container runs its own systemd, which is what the worker units and the scenario 3 quota need.

The testbed is isolated. The containers talk only to each other, on the VM's private bridge, and nothing in them can reach the internet during a run. Downloads happen once, during setup, through a proxy on Windows that `setup/pc-proxy.py` carries into the VM over ssh; `pc-lxd.sh` removes every trace of it at the end and checks that no container gets out. The code comes in as a git bundle of the Windows checkout, so no container needs GitHub.

Steps 1 to 6 ran on 2026-12-16, and the smoke test in step 7 passed for all three scenarios. The version record is in `versions-plb-*.txt`. The pilot has not run. The numbers under "This PC" were read on 2026-12-16.

## This PC

| Item | Value on 2026-12-16 | What it means |
|---|---|---|
| CPU | AMD Ryzen 5 5600G, 6 cores, 12 threads, idle at 1 to 2% | The VM takes 8 of the 12 threads, which Hyper-V gives it as 4 whole cores. |
| RAM | 13.9 GB, 4.1 GB free in one check and 5.9 GB in another. The Claude app used 3.6 GB, Chrome 1.9 GB. | The VM takes about 3 GB. |
| Pagefile | 20 GB on E: | Windows can page instead of failing when RAM runs short. |
| C: | 12.4 GB free of 311.6 GB | Too little for Multipass's default storage on C:. |
| E: | 102.2 GB free | Multipass storage goes here. |
| Virtualization | Virtual Machine Platform on, `vmcompute` service running, Hyper-V role off, WSL not installed | Multipass 1.17 needs only Virtual Machine Platform, so no Hyper-V and probably no reboot. |
| Account | Not elevated; machine not joined to a domain or Azure AD | Installing needs one Windows admin prompt, which you approve yourself. |
| Sleep | Sleeps after 5 hours idle on mains power, never hibernates | A long unattended pilot could be cut off. |
| Network | Windows reaches the internet; the VM doesn't. A packet capture (`pktmon`) showed Windows' NAT for the Multipass network sending the VM's packets out and dropping every reply. Forwarding is off on `Ethernet 3`. | Setup downloads go through `setup/pc-proxy.py`. No Windows network setting was changed. |
| Tests | `pytest` in `implementation/.venv` (Python 3.12.12): 255 passed | main's code is healthy on this PC. |

## Is it safe, and can we keep using the PC

The PC won't hang from this. The VM can use at most 4 of the 6 cores, and the containers keep only one thread of each busy, so 2 cores stay free for Windows. If RAM runs short, Windows pages to the 20 GB pagefile on E:, which slows things down but doesn't crash them. A VM that can't get its 3 GB at start just fails to start.

Light use is fine: a browser, documents, this app. Before the VM starts, aim for about 4 GB free (Task Manager, Memory). Closing Chrome tabs is the quickest way to get there.

During pilot steps whose numbers we keep, use the PC as little as possible. The VM's vCPUs share real cores with whatever else runs, and Windows can't pin them to cores, so a game, a video call, or a big download during a run adds delay that has nothing to do with the routing rule. The CPU steal column probably won't show it. Note what was open during each session.

Three things have to be dealt with first, or a run can be lost:

1. Disk. By default Multipass keeps its images and VM disks on C:, which has 12.4 GB free. Point it at E: before the first launch (step 2 below).
2. Sleep. Turn idle sleep off on mains power for the pilot and turn it back on afterwards (steps 3 and the undo list).
3. Windows Update. Pause updates for a week in Settings, Windows Update, so a restart doesn't land in the middle of a run.

## What changes for the paper

The owner records this in `notes/decisions.md` before the pilot, as a row that replaces the 2026-11-23 move to cloud VMs. The values the pilot sets are valid only on this setup, so the main runs have to stay here too.

- The four machines are LXD system containers in one Multipass VM (8 vCPUs as 4 cores with 2 threads each, 3 GB RAM) on one Windows 11 PC, each pinned to the first thread of its own core, with the second thread idle. When the two workers had the two threads of one core (the 2026-12-16 setup), each slowed the other about 2.2 times. They aren't separate VMs, and they share the VM's 3 GB in place of the frozen 1 GB and 2 GB.
- Both workers have the same CPU model by construction. Each container is pinned to one vCPU, and the version record (`versions-plb-*.txt`) shows 1, while each run's metadata shows 8 for each worker, because `lscpu` in the pre-flight check sees the whole VM. Whichever figure the paper uses, it should name where it comes from.
- The version record writes "unknown" for provider, machine type, and zone, since neither metadata service answers here.
- The test network is closed: during runs the containers reach only each other, so no outside traffic or package update can land in a run.
- Windows and other programs share the CPU with the VM. That goes in the limitations section next to the shared public cloud line it replaces.

## Steps

### 1. Install Multipass (Windows, needs your approval)

The installer is `multipass-1.17.0+win-win64.msi` from https://github.com/canonical/multipass/releases/download/v1.17.0/multipass-1.17.0+win-win64.msi, 78,188,544 bytes. Through winget:

```powershell
winget install --id Canonical.Multipass -e
```

Windows asks for administrator approval once.

### 2. Move Multipass storage to E: (admin PowerShell)

Do this before launching anything, so there is nothing to copy.

```powershell
Stop-Service Multipass
New-Item -ItemType Directory -Path E:\multipass
Set-ItemProperty -Path "HKLM:\System\CurrentControlSet\Control\Session Manager\Environment" -Name MULTIPASS_STORAGE -Value "E:\multipass"
Start-Service Multipass
Get-ChildItem E:\multipass
```

The last line should list folders once the service has started. If it lists nothing, restart Windows once and check again before step 4, or the VM disk lands on C:.

### 3. Keep the PC awake during the pilot

```powershell
powercfg /change standby-timeout-ac 0
```

### 4. Create the VM and copy the script and code in

From the repository folder. `multipass transfer` reads `C:` in a full Windows path as an instance name, so the bundle is written to the current folder.

```powershell
multipass launch 24.04 --name plb-host --cpus 8 --memory 3G --disk 20G
git bundle create plb.bundle HEAD
multipass transfer implementation\setup\pc-lxd.sh plb-host:/home/ubuntu/pc-lxd.sh
multipass transfer plb.bundle plb-host:/home/ubuntu/plb.bundle
Remove-Item plb.bundle
```

Only committed code goes into the bundle.

### 5. Open the setup tunnel

Once, make a key and let it into the VM:

```powershell
ssh-keygen -t ed25519 -f $HOME\.ssh\plb-vm
multipass exec plb-host -- bash -c "echo '$(Get-Content $HOME\.ssh\plb-vm.pub)' >> ~/.ssh/authorized_keys"
```

Press Enter twice at the passphrase prompt. Then, in a separate window that stays open until step 6 ends, with the VM address from `multipass list`:

```powershell
python implementation\setup\pc-proxy.py <vm address> $HOME\.ssh\plb-vm
```

### 6. Build the four containers

```powershell
multipass exec plb-host -- bash -c "PLB_SETUP_PROXY=http://127.0.0.1:3128 bash /home/ubuntu/pc-lxd.sh"
```

The script checks the scenario 3 quota early, before the slow installs. If it prints `FAIL`, stop there: the container route won't work on this PC, and the fallback is four small Multipass VMs. When it ends with "isolated" and "testbed ready", every container is provisioned and cut off from the internet. Close the proxy window with Ctrl+C.

### 7. Smoke test and version record (inside plb-gen)

Open a shell in the VM, then log in to the generator inside `tmux`, so closing the window doesn't stop a run:

```powershell
multipass shell plb-host
```

```bash
sudo lxc exec plb-gen -- sudo -u plb -H tmux new -A -s plb
```

Then follow "Smoke test" and "Version record" in [README.md](README.md), with `config/cloud.toml` as it is. The scenario 3 run must show `nr_throttled` rising on worker 2. The code has to include the sampler fix from PR #29: before it, every run on the SSH backend fails after 120 s while starting the sampler.

### 8. Pilot

Run the steps of `experiments.pilot` with `--backend ssh --config config/cloud.toml` in the order of the "Pilot and calibration" table in `implementation/spec.md`: `images`, `calibrate`, `sweep`, `quota-check`, `bottleneck`, `send-accuracy`, `spread`, `estimates`. Record each value with its method in `notes/decisions.md`. The dry run comes after the freeze, as `implementation/ORCHESTRATION.md` says.

Copy results out to Windows after each session, with the VM address from `multipass list` and the key from step 5:

```powershell
multipass exec plb-host -- bash -c "sudo rm -rf ~/results && sudo lxc file pull -r plb-gen/home/plb/plb/results ~/ && sudo chown -R ubuntu: ~/results && tar czf ~/results.tgz -C ~/results ."
mkdir .\results-from-pc
scp -o BatchMode=yes -o StrictHostKeyChecking=accept-new -i $HOME\.ssh\plb-vm ubuntu@<vm address>:/home/ubuntu/results.tgz .\results-from-pc\
tar -xzf .\results-from-pc\results.tgz -C .\results-from-pc
```

The VM can get a new address when it restarts. Without `StrictHostKeyChecking=accept-new`, `scp` then waits at a "continue connecting?" prompt that you never see, and `BatchMode=yes` makes it fail instead of hanging. On 2026-12-17 this prompt held a copy for 14 hours.

Don't use `multipass transfer` for this. The files it writes on Windows give your account no right to delete them, so only an administrator can remove or move them later. Files from `scp` are yours.

## New code later

The containers can't reach GitHub, so new commits travel the way they came in. Make and copy a fresh bundle as in step 4, then:

```powershell
multipass exec plb-host -- sudo lxc file push /home/ubuntu/plb.bundle plb-gen/home/plb/plb.bundle --uid 1001 --gid 1001
multipass exec plb-host -- sudo lxc exec plb-gen -- sudo -u plb -H bash -c "cd ~/plb && git fetch -q ~/plb.bundle HEAD && git checkout -q --detach FETCH_HEAD && cd implementation && bash setup/deploy.sh 10.128.0.20 10.128.0.21 10.128.0.22"
```

Check the uid with `multipass exec plb-host -- sudo lxc exec plb-gen -- id -u plb` if the push fails. If `requirements.txt` changed, the containers need packages: open the tunnel (step 5) and run step 6 again. It is safe to run again and isolates the testbed again at the end.

## Undo

```powershell
powercfg /change standby-timeout-ac 300
multipass delete --purge plb-host
winget uninstall --id Canonical.Multipass -e
Remove-Item $HOME\.ssh\plb-vm, $HOME\.ssh\plb-vm.pub
```

Then remove `E:\multipass` and the `MULTIPASS_STORAGE` variable (admin PowerShell: `Remove-ItemProperty -Path "HKLM:\System\CurrentControlSet\Control\Session Manager\Environment" -Name MULTIPASS_STORAGE`).

## Sources

Read on 2026-12-16.

- Multipass drivers (hcs is the Windows default): https://canonical.com/multipass/docs/latest/explanation/driver/
- Multipass 1.17.0 release notes: https://canonical.com/multipass/docs/latest/reference/release-notes/1.17.0/
- Multipass install, Virtual Machine Platform and admin rights: https://canonical.com/multipass/docs/latest/how-to-guides/install-multipass/
- Moving Multipass storage: https://canonical.com/multipass/docs/latest/how-to-guides/customise-multipass/configure-where-multipass-stores-external-data/
- LXD on Ubuntu: https://canonical.com/lxd/docs/default/installing/
