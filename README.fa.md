# سازندهٔ وصلهٔ آفلاین cPanel

[English](README.md)

این مخزن برای ساخت بسته‌های وصلهٔ آفلاین cPanel & WHM طراحی شده است؛ زمانی که سرورهای مقصد به زیرساخت به‌روزرسانی اصلی cPanel دسترسی ندارند.

نمونه‌سناریوها: `docs/examples.fa.md`

راهنمای تحویل برای تست‌کننده‌ها: `TESTING.fa.md`

## محتوای مخزن

- `tools/cpanel_offline_patcher_creator.py`: سازندهٔ بستهٔ آفلاین برای نسخهٔ مبدا و مقصد
- خروجی بسته:
  - `manifest.json`
  - `offline-patcher.sh`
  - محتوای آینه‌شدهٔ `cpanelsync/`
  - در صورت نیاز بسته‌های `.rpm` و `.deb`

## روش کار

1. سازنده، فایل‌های لازم برای به‌روزرسانی cPanel را دریافت می‌کند.
2. در صورت نیاز، ورودی‌های مربوط به مدیر بستهٔ سیستم‌عامل را هم داخل بسته قرار می‌دهد:
   - آینه‌های RPM و بسته‌های RPM متعلق به cPanel
   - منابع APT و بسته‌های مستقیم `.deb`
3. فایل `offline-patcher.sh` تولید می‌شود.
4. این patcher روی سرور مقصد اجرا می‌شود و:
   - نسخهٔ فعلی cPanel را بررسی می‌کند
   - از تنظیمات مهم پشتیبان می‌گیرد
   - `HTTPUPDATE` را موقتاً به یک HTTP server محلی اشاره می‌دهد
   - در صورت وجود، بسته‌های محلی را نصب می‌کند
   - `/scripts/upcp --force` را اجرا می‌کند

## نکته دربارهٔ Ubuntu و Debian

- در این بررسی، مخزن عمومی APT متعلق به cPanel مشابه مخازن RPM اختصاصی cPanel پیدا نشد.
- برای Ubuntu، cPanel از APT معمولی برای پیش‌نیازها و بسته‌های سیستم‌عامل استفاده می‌کند و خود cPanel از مسیر mirrored `cpanelsync` دریافت می‌شود.
- Debian عمومی در این مخزن به‌عنوان مسیر نصب پشتیبانی‌شده مدل نشده است؛ مسیر خانوادهٔ Debian که در منطق installer دیده شد Ubuntu است.

## پیش‌نیازها

- Python 3.10 یا بالاتر
- دسترسی شبکه از سیستم سازنده به منابع لازم، به‌صورت مستقیم یا از طریق پراکسی
- فضای دیسک کافی برای payloadهای mirrored و بسته‌های اختیاری

### پیش‌نیازهای ماشین سازنده

- `python3` نسخهٔ 3.10 یا جدیدتر
- `curl` برای بررسی upstream و تست mirrorها
- `tar` برای `--transfer-mode tarball`
- `scp` از OpenSSH برای `--transfer-mode scp`
- `rsync` برای `--transfer-mode rsync`
- `ssh` برای همهٔ قابلیت‌های مبتنی بر SSH
- `sshpass` فقط در صورت استفاده از `--ssh-password-env`
- فضای دیسک کافی برای `cpanelsync/`، فایل‌های RPM، فایل‌های DEB و tarballهای موقت

### پیش‌نیازهای سرور مقصد

- دسترسی در سطح root برای انتقال و اعمال patch
- نصب سالم cPanel با وجود `/scripts/upcp` و `/usr/local/cpanel/version`
- `python3` برای اجرای HTTP server محلی تولیدشده
- `jq` برای خواندن manifest در `offline-patcher.sh`
- `tar` در صورت استفاده از `--transfer-mode tarball`
- `rsync` در صورت استفاده از `--transfer-mode rsync`
- فضای خالی کافی در مسیر انتخاب‌شده با `--remote-dir`

### بررسی‌های اختیاری سمت سرور توسط creator

مگر این‌که `--skip-remote-preflight` یا `--force-remote` فعال شده باشد، creator این موارد را بررسی می‌کند:

- دسترسی root
- وجود `/scripts/upcp`
- وجود `/usr/local/cpanel/version`
- وجود `tar` پیش از extract کردن tarball
- وجود `python3` و `jq` پیش از apply از راه دور

## گردش‌کار پیشنهادی

### گام ۱: جمع‌آوری اطلاعات سرورها

این مرحله برای زمانی مناسب است که می‌خواهید ابتدا inventory بسازید یا قبل از دانلود، mirrorهای مناسب را پیشنهاد بگیرید.

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --gather-info-from-ssh \
  --ssh-target root@example-host \
  --inventory-output inventory/example-host.json
```

گزینه‌های مهم این مرحله:

- `--ssh-port`
- `--ssh-identity-file`
- `--ssh-password-env`
- `--proxy`، `--cpanel-proxy`، `--host-proxy`

در حالت inventory-only، گزینه‌های `--target-version` و `--output-dir` لازم نیستند.

### گام ۲: انتخاب mirror و منبع بسته‌ها

ورودی‌ها را بر اساس خانوادهٔ سیستم‌عامل انتخاب کنید:

- برای RHEL-family از `--rpm-mirror` برای repoهای سیستم‌عامل و از `--cpanel-rpm-repo` به‌همراه `--cpanel-rpm-package` برای RPMهای اختصاصی cPanel استفاده کنید.
- برای Ubuntu از `--apt-source` برای repoهای سیستم‌عامل و از `--deb-package-url` برای DEBهای اضافی استفاده کنید.
- برای payloadهای خود cPanel از `--cpanel-proxy` برای میزبان‌هایی مثل `cpanel.net` و `httpupdate.cpanel.net` استفاده کنید اگر فقط از طریق پراکسی قابل دسترسی‌اند.
- برای سایر منابع بسته از `--proxy` یا `--host-proxy` استفاده کنید.

در این تحقیق، `https://mirror.arvancloud.ir/` و `https://runflare.com/mirrors/` به‌عنوان نقطهٔ شروع مناسب برای mirrorهای داخل ایران شناسایی شدند.

### گام ۳: ساخت bundle آفلاین

می‌توانید نسخه‌ها را مستقیم وارد کنید یا از تشخیص خودکار از طریق SSH استفاده کنید.

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --source-version 11.110.0.83 \
  --target-version 11.110.0.112 \
  --binary-sync-source linux-c7-x86_64 \
  --output-dir output/my-bundle
```

گزینه‌های مهم این مرحله:

- `--detect-from-ssh`
- `--include-topdir`
- `--include-binaries`
- `--include-install`
- `--metadata-only`
- `--limit-files` برای ساخت preview به‌جای bundle کامل

### گام ۴: بازبینی و اعتبارسنجی محلی bundle

پیش از هر انتقال، این موارد را بررسی کنید:

- `output/.../manifest.json`
- فایل‌های RPM یا DEB داخل خروجی تولیدشده
- فایل `offline-patcher.sh`

در صورت نیاز، syntax check محلی اجرا کنید:

```bash
python3 -m py_compile tools/cpanel_offline_patcher_creator.py
```

### گام ۵: انتقال و در صورت نیاز اعمال از راه دور

اگر rollout هدایت‌شده می‌خواهید، از خود creator استفاده کنید:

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

گزینه‌های مهم این مرحله:

- `--transfer-mode scp|tarball|rsync`
- `--remote-dir`
- `--remote-patcher-arg`
- `--skip-remote-preflight`
- `--force-remote`

### گام ۶: اجرای دستی patcher در صورت نیاز

اگر می‌خواهید فاز دوم کاملاً دستی باشد، bundle را جداگانه منتقل کنید و سپس این دستورات را اجرا کنید:

```bash
cd output/my-bundle
./offline-patcher.sh --dry-run
./offline-patcher.sh
```

## سناریوهای رایج مدیران سیستم

- inventory اول، patch بعد: با `--gather-info-from-ssh` برای همهٔ سرورها JSON جمع کنید و بعداً bundle مناسب هر host را بسازید.
- فقط preview: با `--limit-files` یا `--metadata-only` ابتدا ببینید چه چیزهایی جمع‌آوری می‌شود.
- rollout هدایت‌شده: از `--detect-from-ssh` به‌همراه `--transfer-to-ssh` و `--apply-on-ssh` استفاده کنید.
- rollout اضطراری با force: فقط وقتی از وضعیت محیط مطمئن هستید و ابزارهای preflight موجود نیستند، `--skip-remote-preflight` را فعال کنید.

## مرجع سازنده

گردش‌کار کامل در بخش `گردش‌کار پیشنهادی` آمده و فرمان‌های سناریومحور در `docs/examples.fa.md` قرار دارند.

### گزینه‌های مهم

- `--source-version`: نسخهٔ فعلی مورد انتظار روی سرور مقصد
- `--target-version`: نسخهٔ patched مقصد
- `--binary-sync-source`: خانوادهٔ binary مانند `linux-c7-x86_64`
- `--output-dir`: مسیر ساخت بسته
- `--base-url`: آدرس پایهٔ به‌روزرسانی cPanel
- `--include-topdir`: دایرکتوری‌های بالادستی بیشتر برای mirror
- `--include-binaries`: اضافه‌کردن subtree مربوط به `binaries/`
- `--include-install`: اضافه‌کردن subtree مربوط به `install/`
- `--limit-files`: حالت preview برای تست بدون دانلود کامل
- `--metadata-only`: فقط نوشتن manifest بدون ذخیرهٔ payload
- `--detect-from-ssh`: تشخیص خودکار نسخهٔ نصب‌شدهٔ cPanel و در صورت امکان binary sync source از طریق SSH
- `--gather-info-from-ssh`: جمع‌آوری اطلاعات و mirrorهای پیشنهادی بدون ساخت bundle
- `--inventory-output`: ذخیرهٔ خروجی inventory در فایل JSON

### کنترل پراکسی

این ابزار می‌تواند برای میزبان‌های cPanel و سایر منابع، پراکسی جداگانه داشته باشد.

#### گزینه‌های خط فرمان

- `--proxy`: پراکسی پیش‌فرض برای میزبان‌های غیر-cPanel
- `--cpanel-proxy`: پراکسی مخصوص میزبان‌های cPanel
- `--host-proxy hostname=proxyurl`: پراکسی ویژه برای یک میزبان مشخص

#### متغیرهای محیطی

- `DEFAULT_PROXY`: پراکسی پیش‌فرض برای میزبان‌های غیر-cPanel
- `CPANEL_PROXY`: پراکسی مخصوص میزبان‌های cPanel
- `HOST_PROXY_<HOST>`: پراکسی مخصوص یک میزبان مشخص

قواعد نام‌گذاری `HOST_PROXY_<HOST>`:

- نقطه `.` به `_` تبدیل شود
- خط فاصله `-` به `__` تبدیل شود

نمونه:

```bash
export CPANEL_PROXY=http://127.0.0.1:2089
export DEFAULT_PROXY=http://127.0.0.1:2089
export HOST_PROXY_archive_ubuntu_com=http://127.0.0.1:2089
```

### ورودی‌های RPM / خانوادهٔ RHEL

برای سیستم‌هایی که از `yum` یا `dnf` استفاده می‌کنند:

- `--rpm-mirror repoid=baseurl`
- `--cpanel-rpm-repo repoid=baseurl-or-mirrorlist`
- `--cpanel-rpm-package package-name`
- `--cpanel-rpm-package-file file.txt`

برای سناریوهای آمادهٔ RHEL-family به `docs/examples.fa.md` مراجعه کنید.

### ورودی‌های Debian / Ubuntu

برای سیستم‌هایی که از `apt` استفاده می‌کنند:

- `--apt-source 'deb ...'`
- `--deb-package-url https://.../package.deb`
- `--deb-package-url-file deb-urls.txt`

برای سناریوهای آمادهٔ Ubuntu به `docs/examples.fa.md` مراجعه کنید.

## گردش‌کار مبتنی بر SSH

این ابزار می‌تواند به‌صورت اختیاری از طریق SSH به یک سرور وصل شود، نسخهٔ فعلی را تشخیص دهد، bundle را منتقل کند و patcher تولیدشده را روی همان سرور اجرا کند. مراحل کامل rollout در `گردش‌کار پیشنهادی` و `docs/examples.fa.md` آمده‌اند.

### گزینه‌های SSH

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

برای نمونه‌های SSH شامل transfer-only، dry-run و rollout با force به `docs/examples.fa.md` مراجعه کنید.

اگر از `--ssh-password-env` استفاده می‌کنید، روی ماشین سازنده باید `sshpass` نصب باشد.

### preflight روی سرور مقصد

قبل از انتقال یا اجرا، ابزار می‌تواند این موارد را روی سرور بررسی کند:

- root بودن کاربر
- وجود `/scripts/upcp`
- وجود `/usr/local/cpanel/version`
- وجود `tar`
- و هنگام apply، وجود `python3` و `jq`

این بررسی‌ها را فقط وقتی غیرفعال کنید که عمداً می‌خواهید عملیات را با force انجام دهید.

### حالت‌های انتقال

- `scp`: کپی بازگشتی کل دایرکتوری bundle
- `tarball`: فشرده‌سازی محلی، انتقال یک tarball، سپس extract روی مقصد
- `rsync`: همگام‌سازی افزایشی با `rsync`

## استفاده از patcher تولیدشده

پس از ساخت bundle یا انتقال آن از طریق creator:

```bash
cd output/my-bundle
./offline-patcher.sh --dry-run
./offline-patcher.sh
```

### گزینه‌های patcher

- `--dry-run`: فقط نمایش عملیات بدون تغییر واقعی
- `--port <port>`: پورت محلی HTTP برای سرو bundle
- `--keep-server`: بعد از پایان، HTTP server محلی را متوقف نکند
- `--skip-local-rpms`: نصب RPMهای محلی را رد کند
- `--skip-local-debs`: نصب DEBهای محلی را رد کند

برای نمونه‌های اجرای دستی patcher به `docs/examples.fa.md` مراجعه کنید.

## نکات ایمنی

- همیشه ابتدا `--dry-run` را اجرا کنید.
- قبل از production روی staging یا clone تست کنید.
- پیش از هر تلاش برای patch، از تمام داده‌های میزبانی‌شده توسط cPanel و همهٔ فایل‌های پیکربندی cPanel/WHM یک backup معتبر و قابل‌بازگردانی تهیه کنید.
- فایل `manifest.json` تولیدشده را بررسی کنید.
- اطلاعات حساس، شواهد جمع‌آوری‌شده و bundleهای واقعی را وارد نسخه‌بندی نکنید.

## بهداشت مخزن عمومی

این مخزن عمداً شامل موارد زیر نیست:

- credentialها
- fingerprintهای سرور
- evidence جمع‌آوری‌شده از سرورهای واقعی
- bundleهای خروجی ساخته‌شده
- فایل‌های cache و bytecode پایتون

مسیرهای نادیده‌گرفته‌شده در `.gitignore` آمده‌اند.

## یادداشت توسعه

این مخزن با کمک دستیارهای هوش مصنوعی توسعه داده شده است، به‌ویژه GPT-5.x روی Codex.

## مجوز

این پروژه تحت مجوز MIT منتشر می‌شود. فایل `LICENSE` را ببینید.
