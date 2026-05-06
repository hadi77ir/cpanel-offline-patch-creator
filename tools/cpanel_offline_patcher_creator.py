#!/usr/bin/env python3
import argparse
import bz2
import gzip
import hashlib
import json
import lzma
import os
import re
import subprocess
import sys
import textwrap
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse
from urllib.request import ProxyHandler, Request, build_opener


DEFAULT_PROXY = "http://127.0.0.1:2089"
DEFAULT_BASE_URL = "https://httpupdate.cpanel.net/"
DEFAULT_TOPDIRS = ["cpanel", "jupiter", "openapi"]
CPANEL_HOST_SUFFIXES = (".cpanel.net",)
CPANEL_HOSTS = {
    "cpanel.net",
    "httpupdate.cpanel.net",
    "securedownloads.cpanel.net",
    "support.cpanel.net",
    "verify.cpanel.net",
}


class IndexParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        for key, value in attrs:
            if key == "href" and value:
                self.hrefs.append(value)


@dataclass
class DownloadRecord:
    relative_path: str
    size: int
    sha256: str
    url: str


@dataclass
class RepoSpec:
    name: str
    baseurl: str
    source: str


@dataclass
class RepoPackage:
    name: str
    arch: str
    version: str
    release: str
    epoch: str
    href: str
    repo_name: str
    repo_baseurl: str


@dataclass
class AptSource:
    line: str
    source: str


@dataclass
class SshTarget:
    host: str
    user: str
    port: int
    identity_file: str | None
    password_env: str | None


@dataclass
class RemoteHostInfo:
    hostname: str
    os_id: str
    os_version_id: str
    os_codename: str
    os_family: str
    arch: str
    cpanel_version: str
    cpanel_tier: str
    binary_sync_source: str
    suggested_rpm_mirrors: list[str]
    suggested_apt_sources: list[str]


def build_http_opener(proxy: str | None):
    handlers = []
    if proxy:
        handlers.append(ProxyHandler({"http": proxy, "https": proxy}))
    return build_opener(*handlers)


class Fetcher:
    def __init__(self, default_proxy: str | None, cpanel_proxy: str | None, host_proxy_map: dict[str, str]) -> None:
        self.default_proxy = default_proxy or None
        self.cpanel_proxy = cpanel_proxy or None
        self.host_proxy_map = {key.lower(): value for key, value in host_proxy_map.items() if value}
        self._openers: dict[str, object] = {}

    def _proxy_for_host(self, host: str) -> str | None:
        host = host.lower()
        if host in self.host_proxy_map:
            return self.host_proxy_map[host]
        if host in CPANEL_HOSTS or any(host.endswith(suffix) for suffix in CPANEL_HOST_SUFFIXES):
            return self.cpanel_proxy
        return self.default_proxy

    def _opener_for_url(self, url: str):
        host = (urlparse(url).hostname or "").lower()
        proxy = self._proxy_for_host(host)
        cache_key = proxy or "__direct__"
        if cache_key not in self._openers:
            self._openers[cache_key] = build_http_opener(proxy)
        return self._openers[cache_key]

    def request_text(self, url: str) -> str:
        req = Request(url, headers={"User-Agent": "Mozilla/5.0 Codex Offline Patcher Creator"})
        with self._opener_for_url(url).open(req, timeout=120) as response:
            return response.read().decode("utf-8", errors="replace")

    def request_bytes(self, url: str) -> bytes:
        req = Request(url, headers={"User-Agent": "Mozilla/5.0 Codex Offline Patcher Creator"})
        with self._opener_for_url(url).open(req, timeout=300) as response:
            return response.read()


def parse_index(html: str) -> list[str]:
    parser = IndexParser()
    parser.feed(html)
    links = []
    for href in parser.hrefs:
        if href in {"../", "./"}:
            continue
        links.append(href)
    return links


def walk_index(fetcher: Fetcher, base_url: str, root_relative: str) -> Iterable[str]:
    queue = [root_relative.rstrip("/") + "/"]
    seen = set()

    while queue:
        current = queue.pop(0)
        if current in seen:
            continue
        seen.add(current)
        html = fetcher.request_text(urljoin(base_url, current))
        for href in parse_index(html):
            child = current + href
            if href.endswith("/"):
                queue.append(child)
            else:
                yield child


def sha256_bytes(data: bytes) -> str:
    digest = hashlib.sha256()
    digest.update(data)
    return digest.hexdigest()


def write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def parse_repo_spec(raw: str, default_prefix: str) -> RepoSpec:
    if "=" in raw:
        name, url = raw.split("=", 1)
        name = name.strip()
        url = url.strip()
    else:
        url = raw.strip()
        stem = re.sub(r"[^a-zA-Z0-9]+", "-", url).strip("-").lower() or default_prefix
        name = f"{default_prefix}-{stem}"
    if not url.endswith("/") and "mirrorlist" not in url:
        url += "/"
    return RepoSpec(name=name, baseurl=url, source=raw)


def parse_ssh_target(target: str, port: int, identity_file: str | None, password_env: str | None) -> SshTarget:
    if "@" not in target:
        raise ValueError("SSH target must be in the form user@host")
    user, host = target.split("@", 1)
    user = user.strip()
    host = host.strip()
    if not user or not host:
        raise ValueError("SSH target must be in the form user@host")
    return SshTarget(host=host, user=user, port=port, identity_file=identity_file, password_env=password_env)


def _sshpass_prefix(password_env: str | None) -> list[str]:
    if not password_env:
        return []
    password = os.environ.get(password_env)
    if not password:
        raise RuntimeError(f"SSH password environment variable '{password_env}' is not set")
    return ["sshpass", "-e"]


def _ssh_env(password_env: str | None) -> dict[str, str]:
    env = os.environ.copy()
    if password_env:
        env["SSHPASS"] = os.environ[password_env]
    return env


def _ssh_base_command(target: SshTarget) -> list[str]:
    command = [
        "ssh",
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        "UserKnownHostsFile=/dev/null",
        "-p",
        str(target.port),
    ]
    if target.identity_file:
        command.extend(["-i", target.identity_file])
    command.append(f"{target.user}@{target.host}")
    return command


def _scp_base_command(target: SshTarget) -> list[str]:
    command = [
        "scp",
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        "UserKnownHostsFile=/dev/null",
        "-P",
        str(target.port),
    ]
    if target.identity_file:
        command.extend(["-i", target.identity_file])
    return command


def run_ssh(target: SshTarget, remote_command: str, capture_output: bool = False) -> subprocess.CompletedProcess:
    command = _sshpass_prefix(target.password_env) + _ssh_base_command(target) + [remote_command]
    return subprocess.run(
        command,
        check=True,
        env=_ssh_env(target.password_env),
        text=True,
        capture_output=capture_output,
    )


def detect_remote_os_info(target: SshTarget) -> dict[str, str]:
    command = (
        "sh -c '"
        "test -f /etc/os-release && . /etc/os-release; "
        "printf \"ID=%s\\nVERSION_ID=%s\\nVERSION_CODENAME=%s\\n\" \"${ID:-}\" \"${VERSION_ID:-}\" \"${VERSION_CODENAME:-}\"; "
        "uname -m | awk '{print \"ARCH=\"$0}'; "
        "hostname | awk '{print \"HOSTNAME=\"$0}'"
        "'"
    )
    result = run_ssh(target, command, capture_output=True)
    info = {}
    for line in result.stdout.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        info[key.strip()] = value.strip()
    return info


def detect_remote_cpanel_tier(target: SshTarget) -> str:
    result = run_ssh(target, "awk -F= '/^CPANEL=/{print $2}' /etc/cpupdate.conf 2>/dev/null || true", capture_output=True)
    return result.stdout.strip()


def suggest_rpm_mirrors(os_id: str, version_id: str) -> list[str]:
    suggestions: list[str] = []
    major = version_id.split(".", 1)[0] if version_id else ""
    if os_id == "centos" and major == "7":
        suggestions.extend(
            [
                "base=https://vault.centos.org/7.9.2009/os/x86_64/",
                "updates=https://vault.centos.org/7.9.2009/updates/x86_64/",
                "extras=https://vault.centos.org/7.9.2009/extras/x86_64/",
            ]
        )
    elif os_id in {"almalinux", "rocky", "cloudlinux", "rhel"} and major:
        suggestions.append(f"BaseOS=https://mirror.example.invalid/{os_id}/{major}/BaseOS/x86_64/os/")
        suggestions.append(f"AppStream=https://mirror.example.invalid/{os_id}/{major}/AppStream/x86_64/os/")
    return suggestions


def suggest_apt_sources(os_id: str, codename: str) -> list[str]:
    suggestions: list[str] = []
    if os_id == "ubuntu" and codename:
        suggestions.extend(
            [
                f"deb https://mirror.arvancloud.ir/ubuntu/ {codename} main restricted universe multiverse",
                f"deb https://mirror.arvancloud.ir/ubuntu/ {codename}-updates main restricted universe multiverse",
                f"deb https://mirror.arvancloud.ir/ubuntu/ {codename}-security main restricted universe multiverse",
            ]
        )
    return suggestions


def classify_os_family(os_id: str) -> str:
    if os_id in {"ubuntu", "debian"}:
        return "debian"
    if os_id in {"centos", "cloudlinux", "almalinux", "rocky", "rhel", "redhat"}:
        return "rhel"
    return "unknown"


def gather_remote_host_info(target: SshTarget) -> RemoteHostInfo:
    os_info = detect_remote_os_info(target)
    os_id = os_info.get("ID", "")
    version_id = os_info.get("VERSION_ID", "")
    codename = os_info.get("VERSION_CODENAME", "")
    family = classify_os_family(os_id)
    return RemoteHostInfo(
        hostname=os_info.get("HOSTNAME", ""),
        os_id=os_id,
        os_version_id=version_id,
        os_codename=codename,
        os_family=family,
        arch=os_info.get("ARCH", ""),
        cpanel_version=detect_remote_cpanel_version(target),
        cpanel_tier=detect_remote_cpanel_tier(target),
        binary_sync_source=detect_remote_binary_sync_source(target),
        suggested_rpm_mirrors=suggest_rpm_mirrors(os_id, version_id),
        suggested_apt_sources=suggest_apt_sources(os_id, codename),
    )


def remote_host_info_as_dict(info: RemoteHostInfo) -> dict:
    return {
        "hostname": info.hostname,
        "os_id": info.os_id,
        "os_version_id": info.os_version_id,
        "os_codename": info.os_codename,
        "os_family": info.os_family,
        "arch": info.arch,
        "cpanel_version": info.cpanel_version,
        "cpanel_tier": info.cpanel_tier,
        "binary_sync_source": info.binary_sync_source,
        "suggested_rpm_mirrors": info.suggested_rpm_mirrors,
        "suggested_apt_sources": info.suggested_apt_sources,
    }


def detect_remote_cpanel_version(target: SshTarget) -> str:
    result = run_ssh(target, "cat /usr/local/cpanel/version", capture_output=True)
    return result.stdout.strip()


def detect_remote_binary_sync_source(target: SshTarget) -> str:
    command = "/usr/local/cpanel/3rdparty/bin/perl -MCpanel::OS -e 'print Cpanel::OS::binary_sync_source(), qq(\\n)' 2>/dev/null || perl -MCpanel::OS -e 'print Cpanel::OS::binary_sync_source(), qq(\\n)' 2>/dev/null"
    result = run_ssh(target, command, capture_output=True)
    return result.stdout.strip()


def transfer_bundle(target: SshTarget, bundle_root: Path, remote_dir: str) -> None:
    run_ssh(target, f"mkdir -p {remote_dir}")
    command = _sshpass_prefix(target.password_env) + _scp_base_command(target) + ["-r", str(bundle_root), f"{target.user}@{target.host}:{remote_dir}"]
    subprocess.run(command, check=True, env=_ssh_env(target.password_env), text=True)


def transfer_bundle_tarball(target: SshTarget, bundle_root: Path, remote_dir: str) -> None:
    tarball = bundle_root.parent / f"{bundle_root.name}.tar.gz"
    subprocess.run(["tar", "-czf", str(tarball), "-C", str(bundle_root.parent), bundle_root.name], check=True, text=True)
    try:
        run_ssh(target, f"mkdir -p {remote_dir}")
        command = _sshpass_prefix(target.password_env) + _scp_base_command(target) + [str(tarball), f"{target.user}@{target.host}:{remote_dir}/"]
        subprocess.run(command, check=True, env=_ssh_env(target.password_env), text=True)
        remote_tarball = f"{remote_dir}/{tarball.name}"
        run_ssh(target, f"cd {remote_dir} && tar -xzf {remote_tarball} && rm -f {remote_tarball}")
    finally:
        if tarball.exists():
            tarball.unlink()


def transfer_bundle_rsync(target: SshTarget, bundle_root: Path, remote_dir: str) -> None:
    run_ssh(target, f"mkdir -p {remote_dir}")
    command = _sshpass_prefix(target.password_env) + [
        "rsync",
        "-az",
        "-e",
        " ".join(_ssh_base_command(target)[:-1]),
        f"{bundle_root}/",
        f"{target.user}@{target.host}:{remote_dir}/{bundle_root.name}/",
    ]
    subprocess.run(command, check=True, env=_ssh_env(target.password_env), text=True)


def apply_remote_bundle(target: SshTarget, remote_dir: str, bundle_root: Path, patcher_args: list[str]) -> None:
    remote_bundle_dir = f"{remote_dir}/{bundle_root.name}"
    joined_args = " ".join(patcher_args)
    run_ssh(target, f"cd {remote_bundle_dir} && ./offline-patcher.sh {joined_args}".strip())


def preflight_remote_target(target: SshTarget, require_apply_tools: bool = False) -> dict[str, str]:
    command = (
        "sh -c '"
        "id -u | awk '{print \"UID=\"$0}'; "
        "test -x /scripts/upcp && echo HAS_UPCP=1 || echo HAS_UPCP=0; "
        "test -f /usr/local/cpanel/version && echo HAS_CPANEL_VERSION=1 || echo HAS_CPANEL_VERSION=0; "
        "command -v python3 >/dev/null 2>&1 && echo HAS_PYTHON3=1 || echo HAS_PYTHON3=0; "
        "command -v jq >/dev/null 2>&1 && echo HAS_JQ=1 || echo HAS_JQ=0; "
        "command -v tar >/dev/null 2>&1 && echo HAS_TAR=1 || echo HAS_TAR=0; "
        "df -Pk /root 2>/dev/null | awk 'NR==2 {print \"ROOT_AVAIL_KB=\"$4}'"
        "'"
    )
    result = run_ssh(target, command, capture_output=True)
    info = {}
    for line in result.stdout.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        info[key.strip()] = value.strip()

    failures = []
    if info.get("UID") != "0":
        failures.append("remote user is not root")
    if info.get("HAS_UPCP") != "1":
        failures.append("/scripts/upcp is not available")
    if info.get("HAS_CPANEL_VERSION") != "1":
        failures.append("/usr/local/cpanel/version is not available")
    if info.get("HAS_TAR") != "1":
        failures.append("tar is not available")
    if require_apply_tools:
        if info.get("HAS_PYTHON3") != "1":
            failures.append("python3 is not available")
        if info.get("HAS_JQ") != "1":
            failures.append("jq is not available")

    if failures:
        raise RuntimeError("Remote preflight failed: " + "; ".join(failures))
    return info


def resolve_mirrorlist_if_needed(fetcher: Fetcher, repo: RepoSpec) -> RepoSpec:
    if "mirrorlist" not in repo.baseurl:
        return repo
    content = fetcher.request_text(repo.baseurl)
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("http://") or line.startswith("https://"):
            if not line.endswith("/"):
                line += "/"
            return RepoSpec(name=repo.name, baseurl=line, source=repo.source)
    raise RuntimeError(f"Unable to resolve mirrorlist for {repo.source}")


def read_repo_metadata(fetcher: Fetcher, repo: RepoSpec) -> bytes:
    repomd_url = urljoin(repo.baseurl, "repodata/repomd.xml")
    repomd = fetcher.request_bytes(repomd_url)
    root = ET.fromstring(repomd)
    ns = {"repo": "http://linux.duke.edu/metadata/repo"}
    primary_href = None
    for node in root.findall("repo:data", ns):
        if node.attrib.get("type") != "primary":
            continue
        location = node.find("repo:location", ns)
        if location is not None:
            primary_href = location.attrib.get("href")
            break
    if not primary_href:
        raise RuntimeError(f"Primary metadata not found for {repo.baseurl}")
    payload = fetcher.request_bytes(urljoin(repo.baseurl, primary_href))
    if primary_href.endswith(".gz"):
        return gzip.decompress(payload)
    if primary_href.endswith(".bz2"):
        return bz2.decompress(payload)
    if primary_href.endswith(".xz"):
        return lzma.decompress(payload)
    return payload


def build_repo_package_index(fetcher: Fetcher, repo: RepoSpec) -> dict[str, list[RepoPackage]]:
    metadata = read_repo_metadata(fetcher, repo)
    root = ET.fromstring(metadata)
    ns = {
        "common": "http://linux.duke.edu/metadata/common",
        "rpm": "http://linux.duke.edu/metadata/rpm",
    }
    index: dict[str, list[RepoPackage]] = {}
    for package in root.findall("common:package", ns):
        if package.attrib.get("type") != "rpm":
            continue
        name = package.findtext("common:name", default="", namespaces=ns)
        arch = package.findtext("common:arch", default="", namespaces=ns)
        version_node = package.find("common:version", ns)
        location_node = package.find("common:location", ns)
        if not name or not arch or version_node is None or location_node is None:
            continue
        record = RepoPackage(
            name=name,
            arch=arch,
            version=version_node.attrib.get("ver", ""),
            release=version_node.attrib.get("rel", ""),
            epoch=version_node.attrib.get("epoch", "0"),
            href=location_node.attrib.get("href", ""),
            repo_name=repo.name,
            repo_baseurl=repo.baseurl,
        )
        index.setdefault(name, []).append(record)
    return index


def choose_package(candidates: list[RepoPackage]) -> RepoPackage:
    arch_priority = {"x86_64": 0, "noarch": 1}
    candidates = sorted(
        candidates,
        key=lambda item: (
            arch_priority.get(item.arch, 99),
            item.epoch,
            item.version,
            item.release,
        ),
    )
    return candidates[-1 if len(candidates) == 1 else 0]


def load_package_requests(args: argparse.Namespace) -> list[str]:
    requested = list(args.cpanel_rpm_package)
    for package_file in args.cpanel_rpm_package_file:
        for line in Path(package_file).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                requested.append(line)
    return requested


def load_url_requests(urls: list[str], files: list[str]) -> list[str]:
    requested = list(urls)
    for path in files:
        for line in Path(path).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                requested.append(line)
    return requested


def bundle_deb_urls(fetcher: Fetcher, bundle_root: Path, args: argparse.Namespace, records: list[DownloadRecord]) -> dict:
    sources = [AptSource(line=entry.strip(), source=entry) for entry in args.apt_source if entry.strip()]
    deb_urls = load_url_requests(args.deb_package_url, args.deb_package_url_file)
    bundled = []
    for url in deb_urls:
        payload = fetcher.request_bytes(url)
        name = Path(url.split("?", 1)[0]).name or f"package-{len(bundled)+1}.deb"
        relative_path = f"debs/{name}"
        if not args.metadata_only:
            write_bytes(bundle_root / relative_path, payload)
        records.append(DownloadRecord(relative_path, len(payload), sha256_bytes(payload), url))
        bundled.append({"url": url, "bundle_path": relative_path, "name": name})
    return {
        "sources": [{"line": source.line, "source": source.source} for source in sources],
        "deb_packages": bundled,
    }


def bundle_cpanel_rpms(fetcher: Fetcher, bundle_root: Path, args: argparse.Namespace, records: list[DownloadRecord]) -> dict:
    package_requests = load_package_requests(args)
    if not args.cpanel_rpm_repo and not package_requests:
        return {
            "repo_overrides": [],
            "cpanel_repos": [],
            "cpanel_packages": [],
        }
    if package_requests and not args.cpanel_rpm_repo:
        raise RuntimeError("cPanel RPM packages were requested, but no --cpanel-rpm-repo values were provided")

    repos = [resolve_mirrorlist_if_needed(fetcher, parse_repo_spec(spec, "cpanel-rpm")) for spec in args.cpanel_rpm_repo]
    selected_packages = []
    repo_indexes = []
    for repo in repos:
        repo_indexes.append((repo, build_repo_package_index(fetcher, repo)))

    for package_name in package_requests:
        chosen = None
        for repo, index in repo_indexes:
            if package_name not in index:
                continue
            chosen = choose_package(index[package_name])
            break
        if not chosen:
            raise RuntimeError(f"Package '{package_name}' was not found in the supplied cPanel RPM repos")
        package_url = urljoin(chosen.repo_baseurl, chosen.href)
        relative_path = f"rpms/cpanel/{chosen.repo_name}/{Path(chosen.href).name}"
        payload = fetcher.request_bytes(package_url)
        if not args.metadata_only:
            write_bytes(bundle_root / relative_path, payload)
        records.append(DownloadRecord(relative_path, len(payload), sha256_bytes(payload), package_url))
        selected_packages.append(
            {
                "name": chosen.name,
                "arch": chosen.arch,
                "epoch": chosen.epoch,
                "version": chosen.version,
                "release": chosen.release,
                "repo_name": chosen.repo_name,
                "repo_baseurl": chosen.repo_baseurl,
                "source_href": chosen.href,
                "bundle_path": relative_path,
            }
        )

    return {
        "repo_overrides": [
            {
                "name": repo.name,
                "baseurl": repo.baseurl,
                "source": repo.source,
            }
            for repo in [parse_repo_spec(spec, "rpm-mirror") for spec in args.rpm_mirror]
        ],
        "cpanel_repos": [
            {
                "name": repo.name,
                "baseurl": repo.baseurl,
                "source": repo.source,
            }
            for repo in repos
        ],
        "cpanel_packages": selected_packages,
    }


def patcher_script(manifest_name: str) -> str:
    return textwrap.dedent(
        f"""\
        #!/usr/bin/env bash
        set -euo pipefail

        SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd)
        MANIFEST="$SCRIPT_DIR/{manifest_name}"
        PORT=${{PORT:-18089}}
        DRY_RUN=0
        KEEP_SERVER=0
        SKIP_LOCAL_RPMS=0
        SKIP_LOCAL_DEBS=0

        while [[ $# -gt 0 ]]; do
          case "$1" in
            --dry-run) DRY_RUN=1 ;;
            --port) PORT="$2"; shift ;;
            --keep-server) KEEP_SERVER=1 ;;
            --skip-local-rpms) SKIP_LOCAL_RPMS=1 ;;
            --skip-local-debs) SKIP_LOCAL_DEBS=1 ;;
            *) echo "Unknown argument: $1" >&2; exit 1 ;;
          esac
          shift
        done

        command -v jq >/dev/null 2>&1 || {{ echo "jq is required" >&2; exit 1; }}
        command -v python3 >/dev/null 2>&1 || {{ echo "python3 is required" >&2; exit 1; }}

        TARGET_VERSION=$(jq -r '.target_version' "$MANIFEST")
        SOURCE_VERSION=$(jq -r '.source_version' "$MANIFEST")
        BUNDLE_ROOT=$(jq -r '.bundle_root' "$MANIFEST")
        REQUIRED_TOPDIRS=$(jq -r '.included_topdirs[]' "$MANIFEST" | xargs)
        RPM_MIRROR_COUNT=$(jq '.rpm_bundle.repo_overrides | length' "$MANIFEST")
        BUNDLED_CPANEL_RPM_COUNT=$(jq '.rpm_bundle.cpanel_packages | length' "$MANIFEST")
        APT_SOURCE_COUNT=$(jq '.apt_bundle.sources | length' "$MANIFEST")
        BUNDLED_DEB_COUNT=$(jq '.apt_bundle.deb_packages | length' "$MANIFEST")

        if [[ $EUID -ne 0 ]]; then
          echo "Run as root on the target server." >&2
          exit 1
        fi

        INSTALLED_VERSION=$(cat /usr/local/cpanel/version 2>/dev/null || true)
        echo "Installed version: $INSTALLED_VERSION"
        echo "Bundle source version: $SOURCE_VERSION"
        echo "Bundle target version: $TARGET_VERSION"
        echo "Bundle payload root: $BUNDLE_ROOT"
        echo "Included topdirs: $REQUIRED_TOPDIRS"
        echo "RPM mirror overrides: $RPM_MIRROR_COUNT"
        echo "Bundled cPanel RPMs: $BUNDLED_CPANEL_RPM_COUNT"
        echo "APT source overrides: $APT_SOURCE_COUNT"
        echo "Bundled DEBs: $BUNDLED_DEB_COUNT"

        if [[ "$INSTALLED_VERSION" != "$SOURCE_VERSION" ]]; then
          echo "Refusing to continue: installed version does not match bundle source version." >&2
          exit 1
        fi

        BACKUP_DIR="/var/cpanel/offline-patcher-backups/${{TARGET_VERSION}}-$(date +%Y%m%d%H%M%S)"
        mkdir -p "$BACKUP_DIR"

        HAD_CPSOURCES=0
        if [[ -f /etc/cpsources.conf ]]; then
          HAD_CPSOURCES=1
          cp -a /etc/cpsources.conf "$BACKUP_DIR/cpsources.conf"
        fi
        cp -a /etc/cpupdate.conf "$BACKUP_DIR/cpupdate.conf"

        HAD_YUM_REPOS=0
        if [[ -d /etc/yum.repos.d ]]; then
          HAD_YUM_REPOS=1
          cp -a /etc/yum.repos.d "$BACKUP_DIR/yum.repos.d"
        fi

        HAD_APT_SOURCES=0
        if [[ -f /etc/apt/sources.list ]]; then
          HAD_APT_SOURCES=1
          mkdir -p "$BACKUP_DIR/apt"
          cp -a /etc/apt/sources.list "$BACKUP_DIR/apt/sources.list"
        fi

        HAD_APT_SOURCES_D=0
        if [[ -d /etc/apt/sources.list.d ]]; then
          HAD_APT_SOURCES_D=1
          cp -a /etc/apt/sources.list.d "$BACKUP_DIR/apt/sources.list.d"
        fi

        restore_configs() {{
          if [[ $HAD_CPSOURCES -eq 1 ]]; then
            cp -af "$BACKUP_DIR/cpsources.conf" /etc/cpsources.conf
          else
            rm -f /etc/cpsources.conf
          fi
          cp -af "$BACKUP_DIR/cpupdate.conf" /etc/cpupdate.conf
          if [[ $HAD_YUM_REPOS -eq 1 ]]; then
            rm -rf /etc/yum.repos.d
            cp -a "$BACKUP_DIR/yum.repos.d" /etc/yum.repos.d
          fi
          if [[ $HAD_APT_SOURCES -eq 1 ]]; then
            cp -af "$BACKUP_DIR/apt/sources.list" /etc/apt/sources.list
          fi
          if [[ $HAD_APT_SOURCES_D -eq 1 ]]; then
            rm -rf /etc/apt/sources.list.d
            cp -a "$BACKUP_DIR/apt/sources.list.d" /etc/apt/sources.list.d
          fi
        }}

        HTTP_PID=""
        cleanup() {{
          set +e
          if [[ -n "$HTTP_PID" ]] && kill -0 "$HTTP_PID" 2>/dev/null; then
            kill "$HTTP_PID" 2>/dev/null || true
          fi
          restore_configs
        }}
        trap cleanup EXIT

        TMP_CPUPDATE=$(mktemp)
        awk -v target="$TARGET_VERSION" '
          BEGIN {{ seen=0 }}
          /^CPANEL=/ {{ print "CPANEL=" target; seen=1; next }}
          {{ print }}
          END {{ if (!seen) print "CPANEL=" target }}
        ' /etc/cpupdate.conf > "$TMP_CPUPDATE"

        if [[ $DRY_RUN -eq 1 ]]; then
          echo "Dry run only. Planned backup dir: $BACKUP_DIR"
          echo "Would write /etc/cpsources.conf with HTTPUPDATE=127.0.0.1:$PORT"
          echo "Would replace CPANEL in /etc/cpupdate.conf with $TARGET_VERSION"
          if [[ $RPM_MIRROR_COUNT -gt 0 ]]; then
            echo "Would replace active yum repo definitions with manifest-provided local mirror definitions"
          fi
          if [[ $BUNDLED_CPANEL_RPM_COUNT -gt 0 && $SKIP_LOCAL_RPMS -eq 0 ]]; then
            echo "Would install bundled cPanel RPMs from $SCRIPT_DIR/rpms/cpanel"
          fi
          if [[ $APT_SOURCE_COUNT -gt 0 ]]; then
            echo "Would replace active apt sources with manifest-provided source lines"
          fi
          if [[ $BUNDLED_DEB_COUNT -gt 0 && $SKIP_LOCAL_DEBS -eq 0 ]]; then
            echo "Would install bundled DEBs from $SCRIPT_DIR/debs"
          fi
          echo "Would start a temporary HTTP server and run /scripts/upcp --force"
          exit 0
        fi

        cp -af "$TMP_CPUPDATE" /etc/cpupdate.conf
        cat > /etc/cpsources.conf <<EOF
HTTPUPDATE=127.0.0.1:$PORT
EOF

        if [[ $RPM_MIRROR_COUNT -gt 0 ]]; then
          mkdir -p /etc/yum.repos.d
          find /etc/yum.repos.d -maxdepth 1 -type f -name '*.repo' -delete
          jq -r '.rpm_bundle.repo_overrides[] | "[" + .name + "]\nname=Offline Patcher Repo " + .name + "\nbaseurl=" + .baseurl + "\nenabled=1\ngpgcheck=0\n"' "$MANIFEST" > /etc/yum.repos.d/offline-cpanel-patcher.repo
          yum clean all >/dev/null 2>&1 || true
        fi

        if [[ $APT_SOURCE_COUNT -gt 0 ]]; then
          mkdir -p /etc/apt/sources.list.d
          : > /etc/apt/sources.list
          find /etc/apt/sources.list.d -maxdepth 1 -type f \\( -name '*.list' -o -name '*.sources' \\) -delete
          jq -r '.apt_bundle.sources[].line' "$MANIFEST" > /etc/apt/sources.list.d/offline-cpanel-patcher.list
          apt-get update
        fi

        if [[ $BUNDLED_CPANEL_RPM_COUNT -gt 0 && $SKIP_LOCAL_RPMS -eq 0 ]]; then
          mapfile -t LOCAL_RPMS < <(find "$SCRIPT_DIR/rpms/cpanel" -type f -name '*.rpm' | sort)
          if [[ ${{#LOCAL_RPMS[@]}} -gt 0 ]]; then
            yum -y localinstall "${{LOCAL_RPMS[@]}}"
          fi
        fi

        if [[ $BUNDLED_DEB_COUNT -gt 0 && $SKIP_LOCAL_DEBS -eq 0 ]]; then
          mapfile -t LOCAL_DEBS < <(find "$SCRIPT_DIR/debs" -type f -name '*.deb' | sort)
          if [[ ${{#LOCAL_DEBS[@]}} -gt 0 ]]; then
            dpkg -i "${{LOCAL_DEBS[@]}}" || apt-get -f -y install
          fi
        fi

        cd "$SCRIPT_DIR"
        python3 -m http.server "$PORT" --bind 127.0.0.1 >/var/log/cpanel-offline-httpserver.log 2>&1 &
        HTTP_PID=$!
        sleep 2
        kill -0 "$HTTP_PID" 2>/dev/null || {{ echo "Temporary HTTP server failed to start" >&2; exit 1; }}

        /scripts/upcp --force
        /scripts/restartsrv_cpsrvd --hard

        NEW_VERSION=$(cat /usr/local/cpanel/version 2>/dev/null || true)
        if [[ "$NEW_VERSION" != "$TARGET_VERSION" ]]; then
          echo "Update did not land on expected version: $NEW_VERSION" >&2
          exit 1
        fi

        if [[ $KEEP_SERVER -eq 1 ]]; then
          wait "$HTTP_PID"
        fi

        echo "Offline cPanel patch complete: $SOURCE_VERSION -> $TARGET_VERSION"
        """
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create an offline cPanel patch bundle from cPanel updater payloads, "
            "with optional SSH inventory, transfer, and remote apply workflows."
        ),
        epilog=(
            "Examples:\n"
            "  Inventory only:\n"
            "    python3 tools/cpanel_offline_patcher_creator.py --gather-info-from-ssh --ssh-target root@example-host\n\n"
            "  Build a bundle locally:\n"
            "    python3 tools/cpanel_offline_patcher_creator.py --source-version 11.110.0.83 --target-version 11.110.0.112 --output-dir output/my-bundle\n\n"
            "  Detect, build, transfer, and dry-run remotely:\n"
            "    python3 tools/cpanel_offline_patcher_creator.py --detect-from-ssh --ssh-target root@example-host --target-version 11.110.0.112 --output-dir output/remote-bundle --transfer-to-ssh --apply-on-ssh --remote-patcher-arg --dry-run"
        ),
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument("--source-version", default="", help="Installed cPanel version expected on the target; optional when --detect-from-ssh is used")
    parser.add_argument("--target-version", default="", help="Patched cPanel version to mirror and install; not required in inventory-only mode")
    parser.add_argument("--binary-sync-source", default="", help="Binary sync source such as linux-c7-x86_64; auto-detected from SSH when possible")
    parser.add_argument("--proxy", default=None, help="Default proxy for non-cPanel hosts; falls back to DEFAULT_PROXY env if set")
    parser.add_argument("--cpanel-proxy", default=None, help="Proxy for cPanel hosts; falls back to CPANEL_PROXY env or built-in default")
    parser.add_argument("--host-proxy", action="append", default=[], help="Host-specific proxy in the form hostname=proxyurl")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="Base cPanel update URL used for payload discovery")
    parser.add_argument("--output-dir", default="", help="Directory where the offline bundle will be created; not required in inventory-only mode")
    parser.add_argument("--include-topdir", action="append", default=[], help="Additional top-level cPanel payload directory to mirror")
    parser.add_argument("--include-binaries", action="store_true", help="Include the binaries subtree; requires --binary-sync-source")
    parser.add_argument("--include-install", action="store_true", help="Include the install subtree in the mirrored payload")
    parser.add_argument("--limit-files", type=int, default=0, help="Limit downloaded files for preview testing instead of a full bundle")
    parser.add_argument("--metadata-only", action="store_true", help="Write manifest metadata without saving payload files")
    parser.add_argument("--rpm-mirror", action="append", default=[], help="Local RPM mirror override in the form repoid=baseurl")
    parser.add_argument("--cpanel-rpm-repo", action="append", default=[], help="cPanel-owned RPM repo or mirrorlist in the form repoid=baseurl")
    parser.add_argument("--cpanel-rpm-package", action="append", default=[], help="Package name to download from cPanel-owned RPM repos")
    parser.add_argument("--cpanel-rpm-package-file", action="append", default=[], help="File containing cPanel RPM package names")
    parser.add_argument("--apt-source", action="append", default=[], help="APT source line to use temporarily on Debian/Ubuntu targets")
    parser.add_argument("--deb-package-url", action="append", default=[], help="Direct .deb URL to bundle for offline installation")
    parser.add_argument("--deb-package-url-file", action="append", default=[], help="File containing direct .deb URLs to bundle")
    parser.add_argument("--ssh-target", default="", help="SSH target in the form user@host")
    parser.add_argument("--ssh-port", type=int, default=22, help="SSH port for detection/transfer/apply")
    parser.add_argument("--ssh-identity-file", default="", help="SSH identity file path")
    parser.add_argument("--ssh-password-env", default="", help="Environment variable name containing the SSH password for sshpass")
    parser.add_argument("--detect-from-ssh", action="store_true", help="Detect source version and binary sync source from the SSH target when omitted")
    parser.add_argument("--transfer-to-ssh", action="store_true", help="Transfer the generated bundle to the SSH target")
    parser.add_argument("--apply-on-ssh", action="store_true", help="Run the generated offline patcher on the SSH target after transfer")
    parser.add_argument("--remote-dir", default="/root/offline-cpanel-patches", help="Remote base directory used for bundle transfer")
    parser.add_argument("--remote-patcher-arg", action="append", default=[], help="Additional argument passed to the remote offline-patcher.sh")
    parser.add_argument("--gather-info-from-ssh", action="store_true", help="Collect remote host info and suggested mirrors without building a bundle")
    parser.add_argument("--inventory-output", default="", help="Write gathered remote host info JSON to this path instead of stdout")
    parser.add_argument("--transfer-mode", choices=["scp", "tarball", "rsync"], default="scp", help="Transfer mode for remote bundle delivery")
    parser.add_argument("--skip-remote-preflight", action="store_true", help="Skip remote preflight checks before transfer/apply")
    parser.add_argument("--force-remote", action="store_true", help="Alias for skipping remote preflight checks")
    return parser.parse_args()


def env_host_proxy_map() -> dict[str, str]:
    mapping = {}
    prefix = "HOST_PROXY_"
    for key, value in os.environ.items():
        if not key.startswith(prefix) or not value:
            continue
        host = key[len(prefix):].lower().replace("__", "-").replace("_", ".")
        mapping[host] = value
    return mapping


def parse_host_proxy_entries(entries: list[str]) -> dict[str, str]:
    mapping = {}
    for entry in entries:
        host, proxy = entry.split("=", 1)
        mapping[host.strip().lower()] = proxy.strip()
    return mapping


def main() -> int:
    args = parse_args()
    default_proxy = args.proxy if args.proxy is not None else os.environ.get("DEFAULT_PROXY")
    cpanel_proxy = args.cpanel_proxy if args.cpanel_proxy is not None else os.environ.get("CPANEL_PROXY", DEFAULT_PROXY)
    host_proxy_map = env_host_proxy_map()
    host_proxy_map.update(parse_host_proxy_entries(args.host_proxy))
    fetcher = Fetcher(default_proxy=default_proxy, cpanel_proxy=cpanel_proxy, host_proxy_map=host_proxy_map)

    ssh_target = None
    if args.ssh_target:
        ssh_target = parse_ssh_target(
            args.ssh_target,
            args.ssh_port,
            args.ssh_identity_file or None,
            args.ssh_password_env or None,
        )

    if args.detect_from_ssh:
        if not ssh_target:
            raise RuntimeError("--detect-from-ssh requires --ssh-target")
        if not args.source_version:
            args.source_version = detect_remote_cpanel_version(ssh_target)
        if not args.binary_sync_source:
            args.binary_sync_source = detect_remote_binary_sync_source(ssh_target)

    remote_info = None
    if args.gather_info_from_ssh or args.detect_from_ssh:
        if not ssh_target:
            raise RuntimeError("SSH info gathering requires --ssh-target")
        remote_info = gather_remote_host_info(ssh_target)
        if not args.source_version:
            args.source_version = remote_info.cpanel_version
        if not args.binary_sync_source:
            args.binary_sync_source = remote_info.binary_sync_source
        if not args.rpm_mirror and remote_info.suggested_rpm_mirrors:
            args.rpm_mirror = list(remote_info.suggested_rpm_mirrors)
        if not args.apt_source and remote_info.suggested_apt_sources:
            args.apt_source = list(remote_info.suggested_apt_sources)

    if args.gather_info_from_ssh and not args.output_dir and not args.target_version:
        info_dict = remote_host_info_as_dict(remote_info) if remote_info else {}
        rendered = json.dumps(info_dict, indent=2) + "\n"
        if args.inventory_output:
            Path(args.inventory_output).write_text(rendered)
        else:
            print(rendered, end="")
        return 0

    if not args.target_version:
        raise RuntimeError("--target-version is required unless running inventory-only mode")

    if not args.source_version:
        raise RuntimeError("--source-version is required unless --detect-from-ssh is used")

    if not args.output_dir and not args.gather_info_from_ssh:
        raise RuntimeError("--output-dir is required unless --gather-info-from-ssh is used")

    topdirs = args.include_topdir or DEFAULT_TOPDIRS.copy()
    if args.include_install and "install" not in topdirs:
        topdirs.append("install")

    bundle_root = Path(args.output_dir).resolve()
    payload_root = bundle_root / "cpanelsync"
    payload_root.mkdir(parents=True, exist_ok=True)

    target_root_rel = f"cpanelsync/{args.target_version}"
    selected_roots = [f"{target_root_rel}/{name}" for name in topdirs]
    if args.include_binaries:
        if not args.binary_sync_source:
            print("--binary-sync-source is required when --include-binaries is set", file=sys.stderr)
            return 1
        selected_roots.append(f"{target_root_rel}/binaries/{args.binary_sync_source}")

    records: list[DownloadRecord] = []
    for extra in ["cpanelsync/TIERS.json", f"{target_root_rel}/build.json"]:
        data = fetcher.request_bytes(urljoin(args.base_url, extra))
        local_path = bundle_root / extra
        if not args.metadata_only:
            write_bytes(local_path, data)
        records.append(DownloadRecord(extra, len(data), sha256_bytes(data), urljoin(args.base_url, extra)))

    count = 0
    for root in selected_roots:
        for relative_path in walk_index(fetcher, args.base_url, root):
            data = fetcher.request_bytes(urljoin(args.base_url, relative_path))
            local_path = bundle_root / relative_path
            if not args.metadata_only:
                write_bytes(local_path, data)
            records.append(DownloadRecord(relative_path, len(data), sha256_bytes(data), urljoin(args.base_url, relative_path)))
            count += 1
            if args.limit_files and count >= args.limit_files:
                break
        if args.limit_files and count >= args.limit_files:
            break

    rpm_bundle = bundle_cpanel_rpms(fetcher, bundle_root, args, records)
    apt_bundle = bundle_deb_urls(fetcher, bundle_root, args, records)

    manifest = {
        "created_at": int(time.time()),
        "base_url": args.base_url,
        "proxy": default_proxy,
        "cpanel_proxy": cpanel_proxy,
        "host_proxy_map": host_proxy_map,
        "source_version": args.source_version,
        "target_version": args.target_version,
        "binary_sync_source": args.binary_sync_source,
        "bundle_root": str(bundle_root),
        "included_topdirs": topdirs,
        "include_binaries": args.include_binaries,
        "include_install": args.include_install,
        "metadata_only": args.metadata_only,
        "rpm_bundle": rpm_bundle,
        "apt_bundle": apt_bundle,
        "files": [record.__dict__ for record in records],
    }

    manifest_path = bundle_root / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

    patcher_path = bundle_root / "offline-patcher.sh"
    patcher_path.write_text(patcher_script("manifest.json"))
    patcher_path.chmod(0o755)

    readme = textwrap.dedent(
        f"""\
        # Offline cPanel patch bundle

        - Source version: `{args.source_version}`
        - Target version: `{args.target_version}`
        - Binary sync source: `{args.binary_sync_source or 'not included'}`
        - Included topdirs: `{', '.join(topdirs)}`
        - Includes binaries: `{args.include_binaries}`
        - Includes install tree: `{args.include_install}`
        - Metadata only: `{args.metadata_only}`
        - Local RPM mirror overrides: `{len(args.rpm_mirror)}`
        - Bundled cPanel RPM repos: `{len(args.cpanel_rpm_repo)}`
        - Bundled cPanel RPM packages: `{len(load_package_requests(args))}`
        - APT source overrides: `{len(args.apt_source)}`
        - Bundled DEB URLs: `{len(load_url_requests(args.deb_package_url, args.deb_package_url_file))}`

        ## Use on target server

        1. Copy this directory to the target server.
        2. Run `./offline-patcher.sh --dry-run` first.
        3. If dry-run output looks correct, run `./offline-patcher.sh`.
        4. Confirm `/usr/local/cpanel/version` matches `{args.target_version}`.

        ## Notes

        - The generated patcher temporarily redirects `HTTPUPDATE` to a local HTTP server rooted at this bundle.
        - The cPanel installer bootstrap is distro-aware, but the updater fetch path is shared: it downloads `updatenow.static` from `/cpanelsync/<version>/cpanel/scripts/updatenow.static.bz2` and then runs the same updater flow.
        - If RPM mirror overrides are included, the patcher temporarily replaces active `yum` repo files with the manifest-provided local mirror definitions and restores the originals on exit.
        - If cPanel-owned RPM packages are bundled, the patcher installs them locally before running `upcp`.
        - If APT sources are included, the patcher temporarily replaces active apt source definitions with the manifest-provided source lines and restores the originals on exit.
        - If direct `.deb` URLs are bundled, the patcher installs them locally before running `upcp`.
        - Use `--skip-local-rpms` on the target only if you intentionally want to bypass bundled cPanel RPM installation.
        - Use `--skip-local-debs` on the target only if you intentionally want to bypass bundled `.deb` installation.
        """
    )
    (bundle_root / "README.md").write_text(readme)

    if args.transfer_to_ssh or args.apply_on_ssh:
        if not ssh_target:
            raise RuntimeError("--transfer-to-ssh and --apply-on-ssh require --ssh-target")
        if not (args.skip_remote_preflight or args.force_remote):
            preflight_remote_target(ssh_target, require_apply_tools=args.apply_on_ssh)
        if args.transfer_mode == "scp":
            transfer_bundle(ssh_target, bundle_root, args.remote_dir)
        elif args.transfer_mode == "tarball":
            transfer_bundle_tarball(ssh_target, bundle_root, args.remote_dir)
        else:
            transfer_bundle_rsync(ssh_target, bundle_root, args.remote_dir)
        if args.apply_on_ssh:
            apply_remote_bundle(ssh_target, args.remote_dir, bundle_root, args.remote_patcher_arg)

    print(json.dumps({
        "bundle": str(bundle_root),
        "manifest": str(manifest_path),
        "files_recorded": len(records),
        "rpm_mirror_overrides": len(args.rpm_mirror),
        "bundled_cpanel_rpm_packages": len(rpm_bundle["cpanel_packages"]),
        "apt_source_overrides": len(args.apt_source),
        "bundled_debs": len(apt_bundle["deb_packages"]),
        "ssh_target": args.ssh_target or None,
        "remote_info": remote_host_info_as_dict(remote_info) if remote_info else None,
        "transferred": args.transfer_to_ssh or args.apply_on_ssh,
        "applied": args.apply_on_ssh,
        "metadata_only": args.metadata_only,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
