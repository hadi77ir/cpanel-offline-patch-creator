# Offline cPanel Patcher Examples

[فارسی](examples.fa.md)

This page contains copy-paste-ready workflows for common admin scenarios.

## 1. Inventory only for a host

Use this when you want facts first and patch generation later.

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --gather-info-from-ssh \
  --ssh-target root@example-host \
  --inventory-output inventory/example-host.json
```

Useful additions:

- `--ssh-port 2222`
- `--ssh-identity-file ~/.ssh/id_ed25519`
- `--ssh-password-env PATCHER_SSH_PASSWORD`

## 2. Build a CentOS / AlmaLinux / Rocky bundle

Use distro mirrors for OS packages and cPanel RPM inputs for vendor-owned packages.

```bash
export CPANEL_PROXY=http://127.0.0.1:2089

python3 tools/cpanel_offline_patcher_creator.py \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --binary-sync-source linux-c7-x86_64 \
  --output-dir output/rhel-bundle \
  --rpm-mirror base=https://mirror.arvancloud.ir/centos-vault/7.9.2009/os/x86_64/ \
  --rpm-mirror updates=https://mirror.arvancloud.ir/centos-vault/7.9.2009/updates/x86_64/ \
  --cpanel-rpm-repo EA4=http://httpupdate.cpanel.net/ea4-c7-x86_64-mirrorlist \
  --cpanel-rpm-package cpanel-ea4-contrib-release
```

If the host is newer and uses another binary family, replace `--binary-sync-source` with the detected value from inventory.

## 3. Build an Ubuntu bundle

Use Ubuntu mirrors for OS packages and mirrored `cpanelsync` payloads for cPanel itself.

```bash
export CPANEL_PROXY=http://127.0.0.1:2089

python3 tools/cpanel_offline_patcher_creator.py \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --binary-sync-source linux-c7-x86_64 \
  --output-dir output/ubuntu-bundle \
  --apt-source 'deb https://mirror.arvancloud.ir/ubuntu/ jammy main restricted universe multiverse' \
  --apt-source 'deb https://mirror.arvancloud.ir/ubuntu/ jammy-updates main restricted universe multiverse' \
  --apt-source 'deb https://mirror.arvancloud.ir/ubuntu/ jammy-security main restricted universe multiverse'
```

If you need extra `.deb` files bundled:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --output-dir output/ubuntu-bundle-extra \
  --apt-source 'deb https://mirror.arvancloud.ir/ubuntu/ jammy main restricted universe multiverse' \
  --deb-package-url https://archive.ubuntu.com/ubuntu/pool/main/h/hello/hello_2.10-2ubuntu4_amd64.deb
```

## 4. Use separate proxies for cPanel and package mirrors

Use this when cPanel hosts are only reachable through one proxy, while repo mirrors need another path.

```bash
export CPANEL_PROXY=http://127.0.0.1:2089
export DEFAULT_PROXY=http://proxy.example.net:8080
export HOST_PROXY_mirror_arvancloud_ir=http://direct-proxy.example.net:8080

python3 tools/cpanel_offline_patcher_creator.py \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --output-dir output/proxy-split-bundle
```

CLI form:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --cpanel-proxy http://127.0.0.1:2089 \
  --proxy http://proxy.example.net:8080 \
  --host-proxy mirror.arvancloud.ir=http://direct-proxy.example.net:8080 \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --output-dir output/proxy-split-bundle
```

## 5. Detect from SSH, then build

Use this when you do not want to type the installed cPanel version or binary source manually.

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --detect-from-ssh \
  --ssh-target root@example-host \
  --target-version 11.110.0.112 \
  --output-dir output/detected-bundle
```

## 6. Transfer only, without remote apply

Use this when another team approves and executes the patch later.

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --detect-from-ssh \
  --ssh-target root@example-host \
  --target-version 11.110.0.112 \
  --output-dir output/transfer-only-bundle \
  --transfer-to-ssh \
  --transfer-mode tarball
```

Other transfer choices:

- `--transfer-mode scp`
- `--transfer-mode rsync`

## 7. Transfer and run a dry-run remotely

Use this to validate the remote environment before the maintenance window.

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --detect-from-ssh \
  --ssh-target root@example-host \
  --target-version 11.110.0.112 \
  --output-dir output/remote-dry-run \
  --transfer-to-ssh \
  --apply-on-ssh \
  --remote-patcher-arg --dry-run
```

## 8. Manual patcher run on the remote host

After the bundle is transferred:

```bash
cd /root/offline-cpanel-patches/remote-dry-run
./offline-patcher.sh --dry-run
./offline-patcher.sh
```

Useful patcher options:

- `--port 18089`
- `--keep-server`
- `--skip-local-rpms`
- `--skip-local-debs`

## 9. Preview-only bundle generation

Use this to inspect expected bundle structure without a full payload download.

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --output-dir output/preview-bundle \
  --limit-files 20
```

Or metadata only:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --output-dir output/metadata-only \
  --metadata-only
```

## 10. Emergency forced rollout

Use this only when preflight tooling is missing but you understand the target host state.

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --detect-from-ssh \
  --ssh-target root@example-host \
  --target-version 11.110.0.112 \
  --output-dir output/emergency-bundle \
  --transfer-to-ssh \
  --apply-on-ssh \
  --skip-remote-preflight
```

Treat this as a last resort and prefer `--remote-patcher-arg --dry-run` first.
