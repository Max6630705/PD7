# Powerful Download

Free, open-source download manager for Windows. [العربية](#arabic)

## Screenshots

![Main window](screenshots/main.png)

| Choose quality | Download progress |
| --- | --- |
| ![Download file info](screenshots/add-video.png) | ![Progress window](screenshots/progress.png) |

| Download complete | Browser extension |
| --- | --- |
| ![Download complete](screenshots/complete.png) | ![Browser extension guide](screenshots/extension.png) |

## Download and install

Download `PowerfulDownload.exe` from the [Releases page](https://github.com/Max6630705/Powerful-Download/releases/latest) and double-click it.
If Windows SmartScreen appears, choose **More info**, then **Run anyway**.

Code signing: this project is applying to use [SignPath Foundation](https://signpath.org) for free code signing
(see [Code signing policy](#code-signing-policy)). Current releases are not signed yet.

## Features

- Segmented downloads with pause, resume and a queue
- Video downloads from streaming sites with quality selection, via [yt-dlp](https://github.com/yt-dlp/yt-dlp)
- The video engine (yt-dlp) updates itself from PyPI, with checksum verification, without rebuilding the app
- Torrents (magnet links and .torrent files) via [aria2](https://github.com/aria2/aria2); seeding stops when the download completes
- Browser extensions for Chrome, Edge and Firefox to capture downloads
- Interface in several languages, including Arabic
- Installs and uninstalls like a normal Windows program

On first run the app downloads FFmpeg ([gyan.dev build](https://www.gyan.dev/ffmpeg/builds/), GPL)
and [Deno](https://deno.com) (MIT) if they are missing.
The first torrent download fetches [aria2](https://github.com/aria2/aria2) 1.37.0 (GPL-2.0), verified by checksum.

Only download content you have the right to download.

## Privacy

The app has no telemetry and collects no personal data. It connects to the network only to:

- download the files and videos you ask for
- check for a new version when you choose to (GitHub)
- update the video engine at startup and daily (PyPI); this can be turned off in Settings
- download FFmpeg and Deno if they are missing (gyan.dev, GitHub)
- download aria2 on first torrent use (GitHub)
- exchange torrent data with other peers, only for torrents you add. BitTorrent is peer to peer: your IP
  address is visible to other peers, pieces are uploaded while you download, and peer traffic does not go
  through the proxy setting

The browser extension talks only to the app on your own computer.
Privacy statements of those services: [GitHub](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement),
[PyPI](https://policies.python.org/pypi.org/Privacy-Notice/).

## Code signing policy

Releases are not signed yet. This project is applying to the SignPath Foundation
for free code signing through [SignPath.io](https://signpath.io).
Committer, reviewer and release approver: [Max6630705](https://github.com/Max6630705).
Release binaries are built from this repository by [GitHub Actions](.github/workflows/build.yml).

## Build from source

1. Install Python from python.org
2. Run `build.bat`
3. Open `dist\PowerfulDownload.exe`

License: MIT, Copyright (c) 2026 Max6630705. See [LICENSE](LICENSE).

Includes third-party components under their own licenses: Python (PSF), Tcl/Tk,
yt-dlp and yt-dlp-ejs (Unlicense, with MIT/ISC parts), PyInstaller bootloader
(GPL with bootloader exception), the libraries yt-dlp depends on, tkinterdnd2 (MIT) and TkDnD (BSD-style).

<a id="arabic"></a>

## العربية

<div dir="rtl">

مدير تحميل مجاني ومفتوح المصدر لنظام Windows.

نزّل `PowerfulDownload.exe` من [صفحة الإصدارات](https://github.com/Max6630705/Powerful-Download/releases/latest) ثم انقر عليه نقرتين.
إذا ظهرت رسالة SmartScreen فاختر More info ثم Run anyway.

- تحميل مجزأ مع الإيقاف والاستئناف وقائمة انتظار
- تحميل الفيديو من مواقع البث مع اختيار الجودة
- تحميل التورنت (روابط magnet وملفات torrent)
- إضافة لمتصفحات Chrome وEdge وFirefox لالتقاط التحميلات
- واجهة بعدة لغات منها العربية
- تثبيت وإلغاء تثبيت من داخل Windows

حمّل فقط المحتوى الذي يحق لك تحميله.

رخصة MIT © 2026 Max6630705.

</div>
