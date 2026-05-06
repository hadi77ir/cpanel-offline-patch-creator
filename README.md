# Offline cPanel Patcher Creator

[فارسی](README.fa.md)

Build reusable offline patch bundles for cPanel & WHM environments when target servers cannot reach upstream cPanel update infrastructure.

Scenario recipes: `docs/examples.md`

Tester handoff guide: `TESTING.md`

## What this repository contains

- `tools/cpanel_offline_patcher_creator.py`: creates an offline bundle for a chosen source and target version.
- Generated bundle contents:
  - `manifest.json`
  - `offline-patcher.sh`
  - mirrored `cpanelsync/` payloads
  - optional bundled `.rpm` and `.deb` packages

## How it works

1. The creator downloads the required cPanel update payloads and metadata.
2. It optionally bundles distro package inputs:
   - RPM repo overrides and cPanel-owned RPMs
   - APT source overrides and direct `.deb` packages
3. It writes a generated `offline-patcher.sh`.
4. The generated patcher runs on the target server and:
   - validates the installed cPanel version
   - backs up update and package-manager config
   - temporarily points `HTTPUPDATE` to a local HTTP server rooted at the bundle
   - optionally installs bundled packages
   - runs `/scripts/upcp --force`

## Ubuntu and Debian note

- Research for this repository did not identify a public cPanel-owned APT repository equivalent to cPanel’s RPM repos.
- For Ubuntu targets, cPanel uses standard APT-based OS/prerequisite handling plus mirrored cPanel updater payloads from `cpanelsync`.
- Generic Debian is not treated here as a supported new-install target; Ubuntu is the Debian-family target represented in the inspected installer logic.

## Requirements

- Python 3.10+
- Network access from the build machine to the required sources, either direct or through proxies
- Sufficient disk space for mirrored payloads and optional package bundles

### Local build machine requirements

- `python3` 3.10 or newer
- `curl` for upstream inspection and mirror testing
- `tar` for `--transfer-mode tarball`
- `scp` from OpenSSH for `--transfer-mode scp`
- `rsync` for `--transfer-mode rsync`
- `ssh` for all SSH-assisted features
- `sshpass` only when using `--ssh-password-env`
- enough disk space for mirrored `cpanelsync/`, RPMs, DEBs, and temporary tarballs

### Remote target server requirements

- root-level access for transfer and patch application workflows
- a working cPanel installation with `/scripts/upcp` and `/usr/local/cpanel/version`
- `python3` to run the generated local HTTP server
- `jq` for manifest parsing in `offline-patcher.sh`
- `tar` when using `--transfer-mode tarball`
- `rsync` when using `--transfer-mode rsync`
- enough free disk space in the selected `--remote-dir`

### Optional remote checks performed by the creator

Unless disabled with `--skip-remote-preflight` or `--force-remote`, the creator checks for:

- root access
- presence of `/scripts/upcp`
- presence of `/usr/local/cpanel/version`
- presence of `tar` before tarball extraction
- presence of `python3` and `jq` before remote apply

## Recommended workflow

### Step 1: Gather host facts

Use this when building an inventory first or when you want mirror suggestions before downloading anything.

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --gather-info-from-ssh \
  --ssh-target root@example-host \
  --inventory-output inventory/example-host.json
```

Useful options in this step:

- `--ssh-port`
- `--ssh-identity-file`
- `--ssh-password-env`
- `--proxy`, `--cpanel-proxy`, `--host-proxy`

In inventory-only mode, `--target-version` and `--output-dir` are not required.

### Step 2: Choose mirrors and package sources

Pick inputs based on the detected OS family:

- RHEL-family hosts: use `--rpm-mirror` for distro repos and `--cpanel-rpm-repo` plus `--cpanel-rpm-package` for cPanel-owned RPMs
- Ubuntu hosts: use `--apt-source` for OS repositories and `--deb-package-url` for any extra DEBs you want bundled
- cPanel payload downloads: use `--cpanel-proxy` for `cpanel.net`, `httpupdate.cpanel.net`, and related cPanel hosts when they are only reachable through a specific proxy
- other package sources: use `--proxy` or `--host-proxy`

Suggested Iranian mirror starting points discovered during research include `https://mirror.arvancloud.ir/` and `https://runflare.com/mirrors/`.

### Step 3: Build the offline bundle

Use direct version inputs, or let the creator detect the source version over SSH.

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --binary-sync-source linux-c7-x86_64 \
  --output-dir output/my-bundle
```

Useful options in this step:

- `--detect-from-ssh`
- `--include-topdir`
- `--include-binaries`
- `--include-install`
- `--metadata-only`
- `--limit-files` for preview-only bundle creation

### Step 4: Review and validate the bundle locally

Before any transfer, inspect:

- `output/.../manifest.json`
- bundled RPMs or DEBs under the generated output tree
- the generated `offline-patcher.sh`

Run a local syntax check if desired:

```bash
python3 -m py_compile tools/cpanel_offline_patcher_creator.py
```

### Step 5: Transfer and optionally apply remotely

Use the creator when you want a guided rollout:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --detect-from-ssh \
  --ssh-target root@example-host \
  --target-version 11.110.0.112 \
  --output-dir output/remote-bundle \
  --transfer-to-ssh \
  --apply-on-ssh \
  --remote-patcher-arg --dry-run
```

Useful options in this step:

- `--transfer-mode scp|tarball|rsync`
- `--remote-dir`
- `--remote-patcher-arg`
- `--skip-remote-preflight`
- `--force-remote`

### Step 6: Run the patcher manually when needed

If you prefer a fully manual second phase, transfer the bundle yourself and run:

```bash
cd output/my-bundle
./offline-patcher.sh --dry-run
./offline-patcher.sh
```

## Admin scenarios

- Inventory first, patch later: use `--gather-info-from-ssh` across all hosts, save JSON outputs, then create host-specific bundles later.
- Preview bundles only: use `--limit-files` or `--metadata-only` to inspect what would be collected before full downloads.
- Remote-assisted rollout: combine `--detect-from-ssh`, `--transfer-to-ssh`, and `--apply-on-ssh` for guided execution.
- Forced emergency rollout: add `--skip-remote-preflight` only when the environment is known and preflight tooling is unavailable.

## Creator reference

The recommended end-to-end flow is documented above in `Recommended workflow`, and scenario-specific commands live in `docs/examples.md`.

### Important options

- `--source-version`: expected currently installed cPanel version on the target
- `--target-version`: desired patched cPanel version
- `--binary-sync-source`: binary family such as `linux-c7-x86_64`
- `--output-dir`: bundle directory to create
- `--base-url`: cPanel base update URL, default `https://httpupdate.cpanel.net/`
- `--include-topdir`: additional top-level cPanel payload directories to mirror
- `--include-binaries`: include the `binaries/` subtree
- `--include-install`: include the `install/` subtree
- `--limit-files`: preview mode limiter for testing the creator without a full bundle
- `--metadata-only`: write manifests without saving payload files
- `--detect-from-ssh`: detect the installed cPanel version, and if possible the binary sync source, from a remote server
- `--gather-info-from-ssh`: collect host facts and mirror suggestions without building a bundle
- `--inventory-output`: write gathered host info to a JSON file

### Proxy controls

The creator supports separate proxies for cPanel hosts and other package sources.

#### CLI options

- `--proxy`: default proxy for non-cPanel hosts
- `--cpanel-proxy`: proxy for cPanel hosts such as `httpupdate.cpanel.net` and `securedownloads.cpanel.net`
- `--host-proxy hostname=proxyurl`: override per host

#### Environment variables

- `DEFAULT_PROXY`: default proxy for non-cPanel hosts
- `CPANEL_PROXY`: proxy for cPanel hosts
- `HOST_PROXY_<HOST>`: host-specific proxy

`HOST_PROXY_<HOST>` format rules:

- replace `.` with `_`
- replace `-` with `__`

Examples:

```bash
export CPANEL_PROXY=http://127.0.0.1:2089
export DEFAULT_PROXY=http://127.0.0.1:2089
export HOST_PROXY_archive_ubuntu_com=http://127.0.0.1:2089
```

### RPM / RHEL-family inputs

Use these when the target uses `yum`/`dnf`-style package management.

- `--rpm-mirror repoid=baseurl`
- `--cpanel-rpm-repo repoid=baseurl-or-mirrorlist`
- `--cpanel-rpm-package package-name`
- `--cpanel-rpm-package-file file.txt`

See `docs/examples.md` for copy-paste RHEL-family recipes.

### Debian / Ubuntu inputs

Use these when the target uses `apt`.

- `--apt-source 'deb ...'`
- `--deb-package-url https://.../package.deb`
- `--deb-package-url-file deb-urls.txt`

See `docs/examples.md` for copy-paste Ubuntu recipes.

## SSH-assisted workflow

The creator can optionally inspect a remote server over SSH, fill in the source version automatically, transfer the generated bundle, and invoke the generated patcher remotely. The full rollout steps are already documented in `Recommended workflow` and `docs/examples.md`.

### SSH options

- `--ssh-target user@host`
- `--ssh-port 22`
- `--ssh-identity-file /path/to/key`
- `--ssh-password-env ENV_NAME`
- `--detect-from-ssh`
- `--transfer-to-ssh`
- `--apply-on-ssh`
- `--remote-dir /root/offline-cpanel-patches`
- `--remote-patcher-arg ...`
- `--transfer-mode scp|tarball|rsync`
- `--skip-remote-preflight`
- `--force-remote`

See `docs/examples.md` for transfer-only, dry-run, and forced rollout SSH examples.

If `--ssh-password-env` is used, the local build machine must have `sshpass` installed.

### Remote preflight

Before transfer or apply, the creator can check the remote host for:

- root access
- `/scripts/upcp`
- `/usr/local/cpanel/version`
- `tar`
- and, when applying, `python3` and `jq`

Disable these checks only when you intentionally want to force the workflow.

### Transfer modes

- `scp`: recursive copy of the bundle directory
- `tarball`: pack locally, transfer one tarball, extract remotely
- `rsync`: incremental sync using `rsync`

## Generated patcher usage

After building a bundle manually or transferring one from the creator:

```bash
cd output/my-bundle
./offline-patcher.sh --dry-run
./offline-patcher.sh
```

### Generated patcher options

- `--dry-run`: print intended actions without changing the server
- `--port <port>`: local HTTP port for serving the offline bundle
- `--keep-server`: keep the temporary HTTP server running after patching
- `--skip-local-rpms`: skip bundled RPM installation
- `--skip-local-debs`: skip bundled DEB installation

See `docs/examples.md` for manual patcher execution examples.

## Safety notes

- Always run `--dry-run` first.
- Test on a staging or clone environment before production rollout.
- Take a verified backup of all cPanel-hosted account data and all cPanel/WHM configuration files before any patch attempt.
- Review the generated `manifest.json` before use.
- Keep credentials, evidence, and generated production bundles out of version control.

## Public repository hygiene

This repository intentionally excludes:

- credentials
- server fingerprints
- collected evidence from real servers
- generated output bundles
- Python bytecode and caches

See `.gitignore` for the excluded paths.

## Development note

This repository is developed with the help of AI assistants, especially GPT-5.x on Codex.

## License

This project is released under the MIT License. See `LICENSE`.
