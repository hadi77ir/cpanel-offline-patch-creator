# Offline cPanel Patcher Testing Guide

[فارسی](TESTING.fa.md)

This guide is for external testers who want to validate the repository on their own cPanel hosts before any production rollout.

## Purpose

Use this guide to:

- collect safe host facts first
- build a host-specific offline patch bundle
- validate the patcher with `--dry-run`
- apply the patch only after the dry-run looks correct
- report back enough detail for troubleshooting

## Important warning

- Do not start on a production host unless you have a maintenance window and a rollback plan.
- Prefer a staging host, clone, snapshot-based VM, or disposable test server first.
- Before any patch attempt, take a verified backup of all cPanel-hosted account data and all cPanel/WHM configuration files.
- Always run inventory and `--dry-run` before a real apply.

## What the tester needs

### Local machine requirements

- `python3` 3.10+
- `ssh`
- `curl`
- `tar` for `--transfer-mode tarball`
- `rsync` for `--transfer-mode rsync`
- `scp` for `--transfer-mode scp`
- `sshpass` only if password-based SSH is used with `--ssh-password-env`
- network reachability to required cPanel hosts and package mirrors, directly or through proxies

### Remote host requirements

- root access
- working cPanel installation
- `/scripts/upcp`
- `/usr/local/cpanel/version`
- `python3`
- `jq`
- `tar` if tarball transfer is used
- `rsync` if rsync transfer is used

## Recommended test path

### Step 1: Read the main docs

Review these first:

- `README.md`
- `docs/examples.md`

### Step 2: Gather host facts only

Start with a no-build inventory run:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --gather-info-from-ssh \
  --ssh-target root@example-host \
  --inventory-output inventory/example-host.json
```

Save the resulting JSON and review:

- OS family
- OS version
- cPanel version
- tier
- binary sync source
- suggested RPM mirrors
- suggested APT sources

### Step 3: Choose mirrors and proxy settings

- If cPanel sites are only reachable through a special proxy, use `--cpanel-proxy` or `CPANEL_PROXY`.
- If package mirrors need another path, use `--proxy` or `--host-proxy`.
- For RHEL-family hosts, define `--rpm-mirror` values and any needed `--cpanel-rpm-repo` and `--cpanel-rpm-package` inputs.
- For Ubuntu hosts, define `--apt-source` values and optional `--deb-package-url` inputs.

### Step 4: Build the bundle

Either enter the source version manually, or reuse SSH auto-detect.

Example:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --detect-from-ssh \
  --ssh-target root@example-host \
  --target-version 11.110.0.112 \
  --output-dir output/test-bundle
```

After build, inspect:

- `output/test-bundle/manifest.json`
- `output/test-bundle/offline-patcher.sh`
- bundled RPMs or DEBs, if any

### Step 5: Transfer and perform a dry-run

Recommended remote dry-run:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --detect-from-ssh \
  --ssh-target root@example-host \
  --target-version 11.110.0.112 \
  --output-dir output/test-bundle \
  --transfer-to-ssh \
  --apply-on-ssh \
  --remote-patcher-arg --dry-run
```

Or run manually on the remote host after transfer:

```bash
cd /root/offline-cpanel-patches/test-bundle
./offline-patcher.sh --dry-run
```

The dry-run should clearly show:

- detected source and target versions
- planned backup directory
- package repo override actions, if any
- local package installation actions, if any
- planned `/scripts/upcp --force`

### Step 6: Apply the patch only if the dry-run is clean

Remote apply via creator:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --detect-from-ssh \
  --ssh-target root@example-host \
  --target-version 11.110.0.112 \
  --output-dir output/test-bundle \
  --transfer-to-ssh \
  --apply-on-ssh
```

Or manual apply on the remote host:

```bash
cd /root/offline-cpanel-patches/test-bundle
./offline-patcher.sh
```

### Step 7: Post-apply verification

Verify at minimum:

- `cat /usr/local/cpanel/version`
- `/scripts/restartsrv_cpsrvd --status` if available on the host
- WHM/cPanel service responsiveness
- no obvious package manager breakage

## What testers should report back

Please include:

- host OS family and version
- original cPanel version
- target cPanel version
- binary sync source
- whether RPM or APT inputs were used
- whether proxies were needed
- whether transfer mode was `scp`, `tarball`, or `rsync`
- whether `--dry-run` succeeded
- whether real apply succeeded
- final version after patching
- any errors, especially from `manifest.json`, `offline-patcher.sh`, `yum`, `dnf`, `apt`, `dpkg`, or `/scripts/upcp`

## Suggested result template

Copy and fill this:

```text
Host OS:
Host version:
cPanel version before:
Target version:
Binary sync source:
Package mode: RPM / APT / none
Proxy mode: none / cPanel only / split proxy
Transfer mode: scp / tarball / rsync
Inventory success: yes / no
Bundle build success: yes / no
Dry-run success: yes / no
Real apply success: yes / no
cPanel version after:
Observed errors:
Notes:
```

## Known limitations to keep in mind

- The repository is ready for testing, but not yet proven across every cPanel deployment variant.
- Mirror correctness depends on the tester’s own reachable repositories and distro layout.
- Ubuntu is the modeled Debian-family path in this project; generic Debian is not treated here as a confirmed supported target.
- No public cPanel-owned APT repository equivalent to the cPanel RPM repos was identified during research.

## If the tester wants the shortest safe flow

Use this sequence:

1. `--gather-info-from-ssh`
2. build host-specific bundle
3. transfer bundle
4. run `--dry-run`
5. apply only if dry-run looks correct
6. verify `/usr/local/cpanel/version`
