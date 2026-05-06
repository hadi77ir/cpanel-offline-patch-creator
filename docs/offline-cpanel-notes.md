# Offline cPanel patching notes

- Advisory confirms `CVE-2026-41940` affects supported cPanel systems and requires prompt branch-appropriate patching.
- The workflow was traced against a real deployment and reproduced locally as a safer offline process.
- Branch-specific targets should be resolved from the current `TIERS.json` at bundle build time.
- `upcp` delegates version selection to `Cpanel::Update::Tiers`, which fetches `/cpanelsync/TIERS.json` from the host named by `HTTPUPDATE`.
- `Cpanel::Update::Now::make_cpanelsync_object` builds URLs in the form `http://<HTTPUPDATE>/cpanelsync/<target_version>/...`.
- `HTTPUPDATE` defaults to `httpupdate.cpanel.net`, but `Cpanel::Config::Sources` allows an override in `/etc/cpsources.conf`.
- For in-place updates, `stage_files` downloads cPanel content, themes, and package metadata; it does not download the `binaries` subtree unless it is a fresh install.
- The generated offline patcher uses the same vendor updater flow by serving a local mirror and temporarily overriding `HTTPUPDATE`.
- The current cPanel installer is distro-aware: it ships dedicated RHEL-family and Ubuntu-family installer modules, but both converge on the same updater bootstrap by downloading `/cpanelsync/<version>/cpanel/scripts/updatenow.static.bz2` and then running `updatenow.static --upcp --force`.
- Research did not identify a public cPanel-owned APT repository equivalent to cPanel’s RPM repos. For Ubuntu, the installer relies on normal APT operations for OS and prerequisite packages, while cPanel itself is delivered through mirrored `cpanelsync` updater payloads.
- Generic Debian was not treated as a supported new-install target in the inspected installer logic; Ubuntu is the Debian-family path represented in the installer.
- For fleet workflows, remote SSH inventory can be used to gather installed cPanel versions, OS family, binary sync source, and suggested mirror inputs before bundle generation.
- Common cPanel-owned RPM repos include `EA4`, `cpanel-plugins`, and `cPAddons`, sourced from `httpupdate.cpanel.net` mirrorlists.
- The creator now accepts `--rpm-mirror repoid=baseurl` for temporary local distro mirror replacement during patching.
- The creator now accepts `--cpanel-rpm-repo` plus `--cpanel-rpm-package` or `--cpanel-rpm-package-file` to pre-download cPanel-owned RPMs into the bundle and install them locally in the patcher before `upcp` runs.
- The creator now accepts `--apt-source` for Debian/Ubuntu mirror override lines and `--deb-package-url` or `--deb-package-url-file` for optional bundled `.deb` installation before `upcp` runs.
- Direct probing found `https://runflare.com/mirrors/` and `https://mirror.arvancloud.ir/` / `https://www.arvancloud.ir/dev/linux-repository` as relevant Iranian mirror entry points; Arvan’s main site uses a JS challenge, but the mirror host itself is directly reachable.
