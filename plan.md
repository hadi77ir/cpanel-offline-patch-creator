# Offline cPanel Patcher Creator Plan

Status legend: `[ ]` pending, `[-]` in progress, `[x]` done.

## Safety rules
- [x] Treat the provided server as production and avoid changes on it.
- [x] Use the server only for read-only inspection and file collection.
- [x] Build and test all tooling locally first.
- [x] Avoid running cPanel update/upgrade commands on the server.

## Work plan
1. [x] Inspect workspace inputs and repository instructions.
2. [x] Read the provided server access files and capture connection details.
3. [x] Fetch the CVE advisory through the required proxy and extract affected/fixed versions.
4. [x] Connect to the server in read-only mode and identify installed cPanel version, update tier, OS, and relevant update configuration.
5. [x] Copy only required updater-related files and metadata from the server into a local evidence directory.
6. [x] Study the local/collected updater code to understand how cPanel discovers, downloads, validates, stages, and applies updates.
7. [x] Locate the patched target artifacts for the fixed version from cPanel sources using proxy-aware `curl` and related tooling.
8. [x] Determine the minimal offline payload needed to move from an input version to a target fixed version.
9. [x] Design an "offline patcher creator" interface that accepts source version and target version and emits a reusable offline patch bundle.
10. [x] Implement the creator locally, including artifact manifesting, integrity metadata, and packaging.
11. [x] Implement the generated offline patcher so it can verify environment, back up touched files, stage artifacts, and invoke the local cPanel updater path without Internet access.
12. [x] Add dry-run and verification modes to reduce risk before production use.
13. [x] Perform local validation of the creator and generated patcher against collected metadata and package structure.
14. [x] Update this plan with final status and document exact usage steps, assumptions, and remaining production-test steps.

## Current findings
- [x] Advisory confirms the production server's branch (`11.110`) is affected and fixed at `11.110.0.97+`.
- [x] Live `TIERS.json` resolves branch targets to current patched builds.
- [x] The updater flow has been traced on a real deployment and reproduced locally in a safer offline workflow.
- [x] The updater resolves versions from `/cpanelsync/TIERS.json` and fetches payloads from `http://<HTTPUPDATE>/cpanelsync/<target_version>/...`.
- [x] `/etc/cpsources.conf` can safely override `HTTPUPDATE`, enabling a local offline mirror for update runs.
- [x] A local creator script now exists at `tools/cpanel_offline_patcher_creator.py`.
- [x] A generated patcher script now supports `--dry-run` and exact-version validation before any update attempt.
- [ ] First end-to-end production execution remains intentionally deferred pending operator approval and a full payload build.

## Remaining production-test steps
- [ ] Build a full bundle for the desired source and target versions without `--limit-files`.
- [ ] Add the required local distro repo overrides with `--rpm-mirror` values for the environment where the patcher will run.
- [ ] For Debian/Ubuntu targets, add the needed `--apt-source` mirror lines and any optional `--deb-package-url` bundle inputs.
- [ ] Add any needed cPanel-owned RPM repos and package names with `--cpanel-rpm-repo` and `--cpanel-rpm-package` so the bundle carries those RPMs offline.
- [ ] Copy the bundle to a non-production clone or maintenance window target.
- [ ] Run `./offline-patcher.sh --dry-run` and confirm config backups and version checks.
- [ ] Execute `./offline-patcher.sh` during a maintenance window.
- [ ] Confirm `/usr/local/cpanel/version` returns `11.110.0.112` and verify `cpsrvd` health.
- [ ] If the environment requires local RPM mirror coverage, extend the bundle workflow to include the needed repos before broad rollout.
