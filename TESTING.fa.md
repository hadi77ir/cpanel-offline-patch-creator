# راهنمای تست Offline cPanel Patcher

[English](TESTING.md)

این راهنما برای تست‌کننده‌هایی است که می‌خواهند مخزن را روی hostهای cPanel خودشان پیش از هر rollout عملیاتی بررسی کنند.

## هدف

از این راهنما برای این کارها استفاده کنید:

- ابتدا اطلاعات host را با کمترین ریسک جمع کنید
- برای هر host یک bundle آفلاین اختصاصی بسازید
- patcher را با `--dry-run` اعتبارسنجی کنید
- فقط بعد از dry-run موفق، patch واقعی را اعمال کنید
- نتیجه را به‌گونه‌ای گزارش کنید که عیب‌یابی ممکن باشد

## هشدار مهم

- بدون maintenance window و برنامهٔ rollback روی host production شروع نکنید.
- در اولویت از staging، clone، snapshot-based VM یا سرور تستی disposable استفاده کنید.
- پیش از هر تلاش برای patch، از تمام داده‌های میزبانی‌شده توسط cPanel و همهٔ فایل‌های پیکربندی cPanel/WHM یک backup معتبر و قابل‌بازگردانی تهیه کنید.
- همیشه قبل از apply واقعی، inventory و `--dry-run` را اجرا کنید.

## پیش‌نیازهای تست‌کننده

### پیش‌نیازهای ماشین محلی

- `python3` نسخهٔ 3.10 یا بالاتر
- `ssh`
- `curl`
- `tar` برای `--transfer-mode tarball`
- `rsync` برای `--transfer-mode rsync`
- `scp` برای `--transfer-mode scp`
- `sshpass` فقط اگر SSH مبتنی بر پسورد را با `--ssh-password-env` استفاده می‌کنید
- دسترسی شبکه به hostهای لازم cPanel و mirrorهای بسته، مستقیم یا از طریق پراکسی

### پیش‌نیازهای host مقصد

- دسترسی root
- نصب سالم cPanel
- وجود `/scripts/upcp`
- وجود `/usr/local/cpanel/version`
- `python3`
- `jq`
- `tar` در صورت استفاده از انتقال tarball
- `rsync` در صورت استفاده از انتقال rsync

## مسیر پیشنهادی تست

### گام ۱: مطالعهٔ مستندات اصلی

ابتدا این فایل‌ها را بخوانید:

- `README.md`
- `docs/examples.md`

### گام ۲: فقط اطلاعات host را جمع کنید

ابتدا یک inventory بدون ساخت bundle اجرا کنید:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --gather-info-from-ssh \
  --ssh-target root@example-host \
  --inventory-output inventory/example-host.json
```

خروجی JSON را ذخیره و این موارد را بررسی کنید:

- خانوادهٔ سیستم‌عامل
- نسخهٔ سیستم‌عامل
- نسخهٔ cPanel
- tier
- binary sync source
- mirrorهای پیشنهادی RPM
- source lineهای پیشنهادی APT

### گام ۳: mirror و تنظیمات پراکسی را انتخاب کنید

- اگر hostهای cPanel فقط از طریق پراکسی ویژه در دسترس‌اند، از `--cpanel-proxy` یا `CPANEL_PROXY` استفاده کنید.
- اگر mirrorهای بسته مسیر دیگری لازم دارند، از `--proxy` یا `--host-proxy` استفاده کنید.
- برای hostهای RHEL-family مقادیر `--rpm-mirror` و در صورت نیاز `--cpanel-rpm-repo` و `--cpanel-rpm-package` را تعیین کنید.
- برای hostهای Ubuntu مقادیر `--apt-source` و در صورت نیاز `--deb-package-url` را تعیین کنید.

### گام ۴: bundle را بسازید

یا نسخهٔ مبدا را دستی وارد کنید یا از تشخیص خودکار SSH استفاده کنید.

نمونه:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --detect-from-ssh \
  --ssh-target root@example-host \
  --target-version 11.110.0.112 \
  --output-dir output/test-bundle
```

بعد از ساخت، این موارد را بررسی کنید:

- `output/test-bundle/manifest.json`
- `output/test-bundle/offline-patcher.sh`
- بسته‌های RPM یا DEB در صورت وجود

### گام ۵: انتقال و dry-run

dry-run پیشنهادی از راه دور:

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

یا بعد از انتقال، dry-run دستی روی host مقصد:

```bash
cd /root/offline-cpanel-patches/test-bundle
./offline-patcher.sh --dry-run
```

در dry-run باید این موارد به‌وضوح مشخص باشد:

- نسخهٔ مبدا و مقصد تشخیص‌داده‌شده
- مسیر backup که قرار است ساخته شود
- عملیات override روی repoها، در صورت وجود
- عملیات نصب بسته‌های محلی، در صورت وجود
- اجرای برنامه‌ریزی‌شدهٔ `/scripts/upcp --force`

### گام ۶: فقط اگر dry-run تمیز بود patch را اعمال کنید

اعمال از طریق creator:

```bash
python3 tools/cpanel_offline_patcher_creator.py \
  --detect-from-ssh \
  --ssh-target root@example-host \
  --target-version 11.110.0.112 \
  --output-dir output/test-bundle \
  --transfer-to-ssh \
  --apply-on-ssh
```

یا apply دستی روی host مقصد:

```bash
cd /root/offline-cpanel-patches/test-bundle
./offline-patcher.sh
```

### گام ۷: اعتبارسنجی بعد از اعمال

حداقل این موارد را بررسی کنید:

- `cat /usr/local/cpanel/version`
- `/scripts/restartsrv_cpsrvd --status` اگر روی host موجود است
- پاسخ‌دهی سرویس WHM/cPanel
- نبودِ خرابی واضح در package manager

## تست‌کننده چه چیزهایی را گزارش کند

لطفاً این موارد را در گزارش بفرستید:

- خانواده و نسخهٔ سیستم‌عامل host
- نسخهٔ اولیهٔ cPanel
- نسخهٔ مقصد cPanel
- binary sync source
- این‌که از RPM یا APT استفاده شده یا نه
- این‌که پراکسی لازم بوده یا نه
- حالت انتقال `scp`، `tarball` یا `rsync` بوده یا نه
- این‌که `--dry-run` موفق بوده یا نه
- این‌که apply واقعی موفق بوده یا نه
- نسخهٔ نهایی بعد از patch
- هر خطا، به‌ویژه خطاهای مربوط به `manifest.json`، `offline-patcher.sh`، `yum`، `dnf`، `apt`، `dpkg` یا `/scripts/upcp`

## قالب پیشنهادی گزارش

این قالب را کپی و پر کنید:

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

## محدودیت‌های شناخته‌شده

- این مخزن برای تست آماده است، اما هنوز روی همهٔ variantهای cPanel اثبات عملی نشده است.
- درستی mirrorها به repoهای در دسترس تست‌کننده و layout سیستم‌عامل او بستگی دارد.
- در این پروژه، Ubuntu مسیر مدل‌شده برای خانوادهٔ Debian است؛ Debian عمومی به‌عنوان هدف پشتیبانی‌شدهٔ تأییدشده در نظر گرفته نشده است.
- در تحقیق انجام‌شده، مخزن عمومی APT متعلق به cPanel مشابه repoهای RPM اختصاصی cPanel پیدا نشد.

## اگر تست‌کننده کوتاه‌ترین مسیر امن را می‌خواهد

این توالی را استفاده کند:

1. `--gather-info-from-ssh`
2. ساخت bundle اختصاصی host
3. انتقال bundle
4. اجرای `--dry-run`
5. فقط اگر dry-run درست بود apply کند
6. نسخهٔ `/usr/local/cpanel/version` را بررسی کند
