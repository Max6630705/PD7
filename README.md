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

## Features

- Segmented downloads with pause, resume and a queue
- Video downloads from streaming sites with quality selection, via [yt-dlp](https://github.com/yt-dlp/yt-dlp)
- The video engine (yt-dlp) updates itself from PyPI, with checksum verification, without rebuilding the app
- Browser extensions for Chrome, Edge and Firefox to capture downloads
- Interface in several languages, including Arabic
- Installs and uninstalls like a normal Windows program

On first run the app downloads FFmpeg ([gyan.dev build](https://www.gyan.dev/ffmpeg/builds/), GPL)
and [Deno](https://deno.com) (MIT) if they are missing.

Only download content you have the right to download.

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
- إضافة لمتصفحات Chrome وEdge وFirefox لالتقاط التحميلات
- واجهة بعدة لغات منها العربية
- تثبيت وإلغاء تثبيت من داخل Windows

حمّل فقط المحتوى الذي يحق لك تحميله.

رخصة MIT © 2026 Max6630705.

</div>
