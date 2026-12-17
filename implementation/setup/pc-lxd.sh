#!/usr/bin/env bash
# Build the testbed on the team PC: four LXD system containers inside one
# Multipass VM, with the names and addresses of config/cloud.toml, so
# setup/README.md, deploy.sh, and the SSH backend work unchanged.
# Run it inside the Multipass VM (see setup/pc.md), with the code bundle at
# ~/plb.bundle and setup/pc-proxy.py running on Windows:
#   PLB_SETUP_PROXY=http://127.0.0.1:3128 bash pc-lxd.sh
# Downloads go through that proxy only while this runs. The last step takes
# every proxy setting out again and cuts the containers off from the internet,
# so the runs happen on an isolated network. Leave PLB_SETUP_PROXY unset if the
# VM has internet of its own.
# Safe to run again. It stops at the first failure, and the quota check in
# step 3 comes before the slow installs, so a dead end shows up early.
set -euo pipefail

proxy=${PLB_SETUP_PROXY:-}
bundle=$HOME/plb.bundle
[ -f "$bundle" ] || { echo "$bundle is missing; make it on Windows with git bundle (setup/pc.md)" >&2; exit 1; }
names=(plb-gen plb-disp plb-w1 plb-w2)
declare -A ip=([plb-gen]=10.128.0.10 [plb-disp]=10.128.0.20 [plb-w1]=10.128.0.21 [plb-w2]=10.128.0.22)
# One core each. Hyper-V shows the VM's 8 vCPUs as 4 cores with 2 threads (CPUs 0
# and 1 are core 0, and so on), so each container gets the first thread of its own
# core and the second thread stays idle. On 2026-12-16 the workers had the two threads
# of one core, and each slowed the other about 2.2 times. ponytail: the VM's own
# daemons (lxd, snapd) still run on any vCPU; move system.slice to the idle threads if
# they show up as noise.
declare -A cpus=([plb-gen]=0-0 [plb-disp]=2-2 [plb-w1]=4-4 [plb-w2]=6-6)
cores=$(lscpu -p=CPU,CORE | awk -F, '$1 ~ /^[0246]$/ {print $2}' | sort -u | wc -l)
[ "$cores" -eq 4 ] || { echo "CPUs 0, 2, 4 and 6 must be 4 different cores; launch the VM with --cpus 8 (setup/pc.md)" >&2; exit 1; }
lxc() { sudo lxc "$@"; }

# 1. LXD, with its bridge on the addresses the config expects.
[ -z "$proxy" ] || sudo snap set system proxy.http="$proxy" proxy.https="$proxy"
snap list lxd >/dev/null 2>&1 || sudo snap install lxd
if ! lxc network show lxdbr0 >/dev/null 2>&1; then
  if ip route | grep -q '^10\.128\.0\.'; then
    echo "10.128.0.0/24 is already used in this VM; pick other addresses" >&2
    exit 1
  fi
  sudo lxd init --auto
  lxc network set lxdbr0 ipv4.address=10.128.0.1/24 ipv6.address=none
fi
[ -z "$proxy" ] || { lxc config set core.proxy_http "$proxy"; lxc config set core.proxy_https "$proxy"; }

# 2. The four containers, each pinned to its own core with a fixed address. The pin
#    is set on every run, so running this again moves an older testbed's pins too.
for name in "${names[@]}"; do
  if ! lxc info "$name" >/dev/null 2>&1; then
    lxc init ubuntu:24.04 "$name"
    lxc config device override "$name" eth0 ipv4.address="${ip[$name]}"
  fi
  lxc config set "$name" limits.cpu="${cpus[$name]}"
  lxc info "$name" | grep -q '^Status: RUNNING' || lxc start "$name"
done
for name in "${names[@]}"; do lxc exec "$name" -- cloud-init status --wait >/dev/null; done
# While setting up, each container reaches the proxy on its own 127.0.0.1, through
# an LXD proxy device to the VM's loopback. Only apt and pip are told about it, in
# files step 7 deletes: never in the environment, where httpx would pick it up
# and send the test traffic through it.
if [ -n "$proxy" ]; then
  port=${proxy##*:}
  for name in "${names[@]}"; do
    lxc config device show "$name" | grep -q '^setup-proxy:' ||
      lxc config device add "$name" setup-proxy proxy bind=container \
        listen="tcp:127.0.0.1:$port" connect="tcp:127.0.0.1:$port" >/dev/null
    lxc exec "$name" -- bash -euc "
      printf 'Acquire::http::Proxy \"http://127.0.0.1:$port\";\nAcquire::https::Proxy \"http://127.0.0.1:$port\";\n' > /etc/apt/apt.conf.d/95plb-setup-proxy
      printf '[global]\nproxy = http://127.0.0.1:$port\n' > /etc/pip.conf"
  done
fi

# 3. Go or no-go: systemd inside a container has to throttle a unit, or
#    scenario 3 can't run here. Prints "50000 100000" and nr_throttled above 0.
lxc exec plb-w2 -- bash -euc '
  grep -qw cpu /sys/fs/cgroup/cgroup.controllers || { echo "FAIL: no cpu controller in the container" >&2; exit 1; }
  systemctl stop plb-quota-test 2>/dev/null || true
  systemd-run -q --unit=plb-quota-test -p CPUQuota=50% -p CPUQuotaPeriodSec=100ms sh -c "while :; do :; done"
  sleep 3
  cg=/sys/fs/cgroup/system.slice/plb-quota-test.service
  max=$(cat $cg/cpu.max)
  thr=$(awk "/^nr_throttled/ {print \$2}" $cg/cpu.stat)
  systemctl stop plb-quota-test
  echo "cpu.max: $max  nr_throttled: $thr"
  [ "$max" = "50000 100000" ] && [ "$thr" -gt 0 ] || { echo "FAIL: the quota did not apply" >&2; exit 1; }'
echo "quota check passed"

# 4. User plb with full sudo (provision.sh needs it, as on the cloud VMs),
#    sshd, and the packages setup/README.md installs on every VM.
for name in "${names[@]}"; do
  lxc exec "$name" -- bash -euc '
    id plb >/dev/null 2>&1 || useradd -m -s /bin/bash plb
    echo "plb ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/90-plb-full
    chmod 0440 /etc/sudoers.d/90-plb-full
    apt-get update -q
    DEBIAN_FRONTEND=noninteractive apt-get install -y -q openssh-server python3.12-venv git tmux'
done

# 5. The generator's key on the other three, their host keys on the generator.
lxc exec plb-gen -- sudo -u plb -H bash -c '[ -f ~/.ssh/plb ] || ssh-keygen -q -t ed25519 -N "" -f ~/.ssh/plb'
pub=$(lxc exec plb-gen -- cat /home/plb/.ssh/plb.pub)
for name in plb-disp plb-w1 plb-w2; do
  lxc exec "$name" -- sudo -u plb -H bash -c "mkdir -p -m 700 ~/.ssh && touch ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys
    grep -qxF '$pub' ~/.ssh/authorized_keys || echo '$pub' >> ~/.ssh/authorized_keys"
done
lxc exec plb-gen -- sudo -u plb -H bash -c 'ssh-keyscan 10.128.0.20 10.128.0.21 10.128.0.22 > ~/.ssh/known_hosts 2>/dev/null'

# 6. Code and roles, the same commands setup/README.md runs on the cloud VMs. The
#    code comes from the Windows checkout as a bundle, so no container needs GitHub.
lxc file push "$bundle" plb-gen/home/plb/plb.bundle --uid "$(lxc exec plb-gen -- id -u plb)" --gid "$(lxc exec plb-gen -- id -g plb)"
lxc exec plb-gen -- sudo -u plb -H bash -euc "
  [ -d ~/plb/.git ] || git clone -q ~/plb.bundle ~/plb
  git -C ~/plb fetch -q ~/plb.bundle HEAD && git -C ~/plb checkout -q --detach FETCH_HEAD
  bash ~/plb/implementation/setup/provision.sh gen
  cd ~/plb/implementation
  bash setup/deploy.sh 10.128.0.20 10.128.0.21 10.128.0.22
  ssh -n -i ~/.ssh/plb plb@10.128.0.20 bash plb/implementation/setup/provision.sh dispatcher
  ssh -n -i ~/.ssh/plb plb@10.128.0.21 bash plb/implementation/setup/provision.sh worker
  ssh -n -i ~/.ssh/plb plb@10.128.0.22 bash plb/implementation/setup/provision.sh worker"

# 7. Isolate: no proxy setting left anywhere, no route out of the bridge, and no
#    snap refresh waking up during a run. Then prove it from every container.
for name in "${names[@]}"; do
  lxc config device show "$name" | grep -q '^setup-proxy:' && lxc config device remove "$name" setup-proxy >/dev/null
  lxc exec "$name" -- rm -f /etc/apt/apt.conf.d/95plb-setup-proxy /etc/pip.conf
done
lxc config unset core.proxy_http; lxc config unset core.proxy_https
sudo snap unset system proxy.http proxy.https
sudo snap refresh --hold >/dev/null
lxc network set lxdbr0 ipv4.nat=false ipv4.routing=false
for name in "${names[@]}"; do
  if lxc exec "$name" -- timeout 5 bash -c 'echo > /dev/tcp/1.1.1.1/443' 2>/dev/null; then
    echo "FAIL: $name still reaches the internet" >&2; exit 1
  fi
done
echo "isolated: no container reaches the internet"
echo "testbed ready; next: the smoke test in setup/pc.md, from plb-gen"
