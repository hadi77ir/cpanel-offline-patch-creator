# نمونه‌های Offline cPanel Patcher

[English](examples.md)

این صفحه شامل سناریوهای آماده برای کپی/پیست در موقعیت‌های رایج مدیران سیستم است.

## ۱. فقط inventory برای یک سرور

وقتی می‌خواهید ابتدا فقط اطلاعات را جمع کنید و بعداً patch بسازید:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --gather-info-from-ssh \
  --ssh-target root@example-host \
  --inventory-output inventory/example-host.json
```

گزینه‌های مفید:

- `--ssh-port 2222`
- `--ssh-identity-file ~/.ssh/id_ed25519`
- `--ssh-password-env PATCHER_SSH_PASSWORD`

## ۲. ساخت bundle برای CentOS / AlmaLinux / Rocky

برای بسته‌های سیستم‌عامل از mirrorهای distro و برای بسته‌های اختصاصی cPanel از ورودی‌های RPM اختصاصی استفاده کنید.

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

اگر host شما از خانوادهٔ جدیدتری استفاده می‌کند، مقدار `--binary-sync-source` را از inventory همان host بردارید.

## ۳. ساخت bundle برای Ubuntu

برای بسته‌های سیستم‌عامل از mirrorهای Ubuntu و برای خود cPanel از payloadهای mirrored `cpanelsync` استفاده کنید.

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

اگر نیاز دارید فایل‌های `.deb` اضافی داخل bundle قرار بگیرند:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --output-dir output/ubuntu-bundle-extra \
  --apt-source 'deb https://mirror.arvancloud.ir/ubuntu/ jammy main restricted universe multiverse' \
  --deb-package-url https://archive.ubuntu.com/ubuntu/pool/main/h/hello/hello_2.10-2ubuntu4_amd64.deb
```

## ۴. استفاده از پراکسی جدا برای cPanel و mirrorها

وقتی میزبان‌های cPanel فقط از یک پراکسی خاص در دسترس‌اند، اما mirrorهای بسته مسیر دیگری دارند:

```bash
export CPANEL_PROXY=http://127.0.0.1:2089
export DEFAULT_PROXY=http://proxy.example.net:8080
export HOST_PROXY_mirror_arvancloud_ir=http://direct-proxy.example.net:8080

python3 tools/cpanel_offline_patcher_creator.py \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --output-dir output/proxy-split-bundle
```

نسخهٔ CLI:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --cpanel-proxy http://127.0.0.1:2089 \
  --proxy http://proxy.example.net:8080 \
  --host-proxy mirror.arvancloud.ir=http://direct-proxy.example.net:8080 \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --output-dir output/proxy-split-bundle
```

## ۵. تشخیص خودکار از SSH و سپس ساخت bundle

وقتی نمی‌خواهید نسخهٔ نصب‌شده یا binary source را دستی وارد کنید:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --detect-from-ssh \
  --ssh-target root@example-host \
  --target-version 11.110.0.112 \
  --output-dir output/detected-bundle
```

## ۶. فقط انتقال، بدون apply از راه دور

وقتی تیم دیگری قرار است بعداً patch را بررسی و اجرا کند:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --detect-from-ssh \
  --ssh-target root@example-host \
  --target-version 11.110.0.112 \
  --output-dir output/transfer-only-bundle \
  --transfer-to-ssh \
  --transfer-mode tarball
```

حالت‌های دیگر انتقال:

- `--transfer-mode scp`
- `--transfer-mode rsync`

## ۷. انتقال و dry-run روی سرور مقصد

برای اعتبارسنجی محیط مقصد پیش از maintenance window:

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

## ۸. اجرای دستی patcher روی سرور مقصد

بعد از انتقال bundle:

```bash
cd /root/offline-cpanel-patches/remote-dry-run
./offline-patcher.sh --dry-run
./offline-patcher.sh
```

گزینه‌های مفید patcher:

- `--port 18089`
- `--keep-server`
- `--skip-local-rpms`
- `--skip-local-debs`

## ۹. ساخت preview بدون دانلود کامل

برای دیدن ساختار مورد انتظار bundle بدون دانلود کامل payload:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --output-dir output/preview-bundle \
  --limit-files 20
```

یا فقط metadata:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --output-dir output/metadata-only \
  --metadata-only
```

## ۱۰. rollout اضطراری با force

فقط وقتی از وضعیت host مطمئن هستید اما ابزارهای preflight در دسترس نیستند:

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

این حالت باید آخرین انتخاب باشد و بهتر است ابتدا `--remote-patcher-arg --dry-run` را اجرا کنید.
