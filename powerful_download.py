#!/usr/bin/env python3
# Powerful Download - MIT License - Copyright (c) 2026 Max6630705
"""مدير تحميل بسيط: تحميل مجزأ، إيقاف واستئناف، وطابور."""
import json, os, queue, re, shutil, subprocess, sys, threading, time, traceback, uuid
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, HTTPServer
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog, font as tkfont
from urllib.parse import urljoin, urlsplit, unquote
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from lang import T, LANG, LANGS, RTL, HELP, CONFIG
from panels import Panels
from guide import Guide
import engine
import torrent
from tools import Tools, add_to_path
from install import Installer, needs_install, copy_program, uninstall, installed_target
from settings import Dialogs, DEFAULTS as SETTINGS, NET, request, set_network, proxy_url, captured, connections_for, play

STATE = os.path.join(os.path.expanduser("~"), ".sahab_downloads.json")
CONNECTIONS, MAX_ACTIVE, CHUNK, RETRIES = 8, 3, 64 * 1024, 5


class Limiter:
    rate, next, lock = 0, 0.0, threading.Lock()

    def wait(self, size, stop):
        if not self.rate:
            return
        with self.lock:
            self.next = max(self.next, time.monotonic()) + size / self.rate
            delay = self.next - time.monotonic()
        stop.wait(max(0, delay))


limiter = Limiter()


def average_speed(samples, now, done, window=5.0):
    """متوسط آخر ثوانٍ: البيانات تصل على دفعات، فثانية واحدة قد تقع بين دفعتين."""
    samples.append((now, done))
    while len(samples) > 2 and now - samples[1][0] >= window:
        samples.pop(0)
    start, first = samples[0]
    return max(0, done - first) / (now - start) if now > start else 0


class Task:
    FIELDS = ("id", "url", "folder", "name", "size", "parts",
              "ranged", "tag", "status", "error", "added", "kind",
              "fmt", "container", "base", "fixed",
              "wanted", "desc", "files")

    def __init__(self, url="", folder="", **saved):
        self.id, self.url, self.folder = uuid.uuid4().hex, url, folder
        self.name, self.size, self.parts = "", 0, []
        self.ranged, self.tag, self.status, self.error = False, "", "queued", ""
        self.kind = "file"
        self.fmt, self.container, self.base, self.fixed, self.streams = "", "mp4", "", False, []
        self.wanted, self.desc = "", ""  # اسم اختاره المستخدم ووصفه
        self.files = []  # ملفات التورنت، نسبةً إلى مجلد الحفظ
        self.stage, self.shown = "", 0  # لا يُحفظان: مرحلة الفيديو وأعلى نسبة ظهرت
        if url.startswith("video "):
            self.url, self.kind = url[6:], "video"
        elif torrent.is_torrent(url):
            self.kind = "torrent"
            if url.lower().startswith("magnet:"):
                self.name = os.path.basename(torrent.magnet_name(url).replace("\\", "/"))
        self.added = time.strftime("%Y-%m-%d %H:%M")
        self.__dict__.update(saved)
        self.stop, self.thread = threading.Event(), None
        self.speed, self.samples = 0, []

    @property
    def done(self):
        return sum(p[2] for p in list(self.parts))

    @property
    def path(self):
        return os.path.join(self.folder, self.name)

    @property
    def temp(self):
        return self.path + ".part"

    def busy(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self):
        self.stop, self.status, self.error = threading.Event(), "downloading", ""
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def pause(self):
        if self.status in ("queued", "downloading"):
            self.status = "paused"
            self.stop.set()

    def sort_folder(self, kind):
        if self.fixed:  # المستخدم اختار المجلد بنفسه
            pass
        elif NET["folders"].get(kind):
            self.folder = NET["folders"][kind]
        elif not SORT_FOLDERS:
            return
        elif os.path.basename(self.folder) != kind:
            self.folder = os.path.join(self.folder, kind)
        os.makedirs(self.folder, exist_ok=True)

    def probe(self):
        try:
            r = request(self.url, {"Range": "bytes=0-0"})
        except HTTPError as e:
            if e.code != 416:
                raise
            r = request(self.url)
        with r:
            m = re.search(r"/(\d+)$", r.headers.get("Content-Range", ""))
            self.ranged = r.status == 206 and m is not None
            self.size = int(m[1]) if self.ranged else int(r.headers.get("Content-Length", 0))
            etag = r.headers.get("ETag", "")
            self.tag = etag if etag and not etag.startswith("W/") else r.headers.get("Last-Modified", "")
            name = self.wanted or r.headers.get_filename() or unquote(urlsplit(r.url).path)
        name = os.path.basename(name.replace("\\", "/"))
        name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", name).strip(". ") or "download"
        stem, ext = os.path.splitext(name[-150:])
        self.sort_folder(category(stem + ext))
        self.name, n = stem + ext, 1
        while True:  # حجز اسم لا يكتب فوق ملف موجود
            if not os.path.exists(self.path):
                try:
                    open(self.temp, "xb").close()
                    break
                except FileExistsError:
                    pass
            self.name, n = f"{stem} ({n}){ext}", n + 1
        if self.ranged:
            count = max(1, min(connections_for(self.url, CONNECTIONS), self.size // (1024 * 1024)))
            step = self.size // count
            self.parts = [[i * step, self.size - 1 if i == count - 1 else (i + 1) * step - 1, 0]
                          for i in range(count)]
        else:
            self.parts = [[0, self.size - 1, 0]]

    def fetch(self, part, errors):
        start, end, _ = part
        failures = 0
        while not self.stop.is_set():
            if self.ranged and start + part[2] > end:
                return
            before = part[2]
            try:
                headers = {}
                if self.ranged:
                    headers["Range"] = f"bytes={start + part[2]}-{end}"
                    if self.tag:
                        headers["If-Range"] = self.tag
                else:
                    part[2] = 0
                with request(self.url, headers) as r, open(self.temp, "r+b") as f:
                    if self.ranged and r.status != 206:
                        raise ValueError(T("تغير الملف على الخادم، احذفه وأعد تحميله"))
                    f.seek(start + part[2])
                    if not self.ranged:
                        f.truncate()
                    while not self.stop.is_set():
                        data = r.read(CHUNK)
                        if not data:
                            break
                        if self.ranged:
                            data = data[:end - start + 1 - part[2]]
                        f.write(data)
                        f.flush()
                        part[2] += len(data)
                        limiter.wait(len(data), self.stop)
                if self.stop.is_set():
                    return
                if not self.ranged:
                    if self.size and part[2] != self.size:
                        raise OSError(T("انقطع الاتصال قبل اكتمال الملف"))
                    return
                if start + part[2] <= end:
                    raise OSError(T("انقطع الاتصال"))
            except ValueError as e:
                errors.append(str(e))
                self.stop.set()
            except Exception as e:
                failures = 1 if part[2] > before else failures + 1
                if failures >= RETRIES:
                    errors.append(str(e))
                    return
                self.stop.wait(2 * failures)

    def video(self):
        yt_dlp = engine.load()
        self.sort_folder("فيديو")

        class Quiet:
            def debug(self, message):
                pass
            warning = error = debug

        # الفيديو والصوت ملفان منفصلان، فنجمعهما في نسبة واحدة من 0 إلى 100
        self.stage, expected, got, sound = "info", {}, {}, set()

        def update():
            keys = set(expected) | set(got)
            done = sum(got.get(k, (0, 0))[0] for k in keys)
            total = sum(max(expected.get(k, 0), got.get(k, (0, 0))[1]) for k in keys)
            self.size = total
            self.streams = [("الصوت" if k in sound else "الصورة", got.get(k, (0, 0))[0],
                             max(expected.get(k, 0), got.get(k, (0, 0))[1]))
                            for k in list(expected) + [k for k in got if k not in expected]]
            self.parts = [[0, total - 1, done]]

        def hook(d):
            if self.stop.is_set():
                raise yt_dlp.utils.DownloadCancelled()
            key = d.get("info_dict", {}).get("format_id", "")
            total = int(d.get("total_bytes") or d.get("total_bytes_estimate") or got.get(key, (0, 0))[1])
            done = total if d.get("status") == "finished" else int(d.get("downloaded_bytes") or 0)
            got[key] = (done, total)
            self.stage = ""
            update()

        task = self

        class Ready(yt_dlp.postprocessor.common.PostProcessor):
            # يُستدعى بعد جلب المعلومات وقبل بدء التنزيل
            def run(self, info):
                for f in info.get("requested_formats") or [info]:
                    guess = (f.get("tbr") or 0) * 125 * (info.get("duration") or 0)
                    if f.get("vcodec") == "none":
                        sound.add(f.get("format_id", ""))
                    expected[f.get("format_id", "")] = int(f.get("filesize") or f.get("filesize_approx") or guess)
                task.name = os.path.basename(self._downloader.prepare_filename(info))
                task.stage = ""
                update()
                return [], info

        base = self.base.replace("%", "%%") or "%(title).120B [%(id)s]"
        options = {"outtmpl": os.path.join(self.folder.replace("%", "%%"), base + ".%(ext)s"),
                   "format": ("bv*[vcodec^=avc1]+ba[ext=m4a]/b[vcodec^=avc1][ext=mp4]/b[ext=mp4]/bv*+ba/b"
                              if shutil.which("ffmpeg") else "b[ext=mp4]/b"),
                   "merge_output_format": "mp4", "updatetime": False, "noplaylist": True,
                   "quiet": True, "noprogress": True, "logger": Quiet(),
                   "ratelimit": limiter.rate or None, "proxy": proxy_url(), "progress_hooks": [hook]}
        if options["proxy"] is None:
            del options["proxy"]
        if self.fmt:  # جودة اختارها المستخدم
            options["format"] = self.fmt
        if self.container == "mp3":
            options["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}]
        elif self.container == "mkv":
            options["merge_output_format"] = "mkv"
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                ydl.add_post_processor(Ready(), when="before_dl")
                info = ydl.extract_info(self.url, download=True)
            path = info["requested_downloads"][0]["filepath"]
            self.name, self.size = os.path.basename(path), os.path.getsize(path)
            self.parts = [[0, self.size - 1, self.size]]
            self.status = "done"
        except yt_dlp.utils.DownloadCancelled:
            pass

    def run(self):
        errors = []
        try:
            if self.kind == "video":
                return self.video()
            if self.kind == "torrent":
                return torrent.download(self, proxy_url(), lambda: limiter.rate)
            if not self.parts:
                self.probe()
            if not os.path.exists(self.temp):
                open(self.temp, "wb").close()
                for p in self.parts:
                    p[2] = 0
            threads = [threading.Thread(target=self.fetch, args=(p, errors), daemon=True)
                       for p in self.parts]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            if errors:
                raise OSError(errors[0])
            if not self.stop.is_set():
                if os.path.exists(self.path):
                    raise OSError(T("يوجد ملف بالاسم نفسه"))
                os.replace(self.temp, self.path)
                self.size = self.size or self.done
                self.status = "done"
        except Exception as e:
            self.status, self.error = "error", str(e)


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


STAGES = {"info": "جارٍ جلب معلومات الفيديو…", "tool": "جارٍ تنزيل أداة التورنت…",
          "peers": "جارٍ البحث عن مصادر…"}

incoming = queue.Queue()
PORT = 8765


# صفحات فيديو: رابطها صفحة ويب وليس ملفاً، فتُعالج بنافذة الفيديو
VIDEO_PAGES = re.compile(
    r"^https?://(?:[\w-]+\.)*(?:"
    r"youtube\.com/(?:watch\?|shorts/|live/|playlist\?)|youtu\.be/[\w-]|"
    r"vimeo\.com/\d+(?:$|[?/])|dailymotion\.com/video/|dai\.ly/|"
    r"tiktok\.com/@[^/]+/video/|instagram\.com/(?:reel|p)/|"
    r"facebook\.com/(?:watch|reel/|[^/]+/videos/)|fb\.watch/|"
    r"(?:twitter|x)\.com/[^/]+/status/|twitch\.tv/videos/)", re.I)


def fetchable(url):
    """قد يملك المتصفح ما لا نملكه (تسجيل دخول أو بيانات نموذج): لا نأخذ التحميل إلا إن أعطانا الخادم الملف."""
    try:
        try:
            r = request(url, {"Range": "bytes=0-0"}, timeout=8)
        except HTTPError as e:
            if e.code != 416:
                return False
            r = request(url, timeout=8)
        with r:
            if r.headers.get_content_type() != "text/html" or r.headers.get_filename():
                return True
            # صفحة ويب بدل الملف تعني غالباً صفحة تسجيل دخول
            return urlsplit(r.url).path.lower().endswith((".htm", ".html"))
    except Exception:
        return False


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        # لا نقبل إلا إضافة المتصفح، وليس صفحات الويب
        ok = (self.headers.get("Host") == f"127.0.0.1:{PORT}"
              and self.headers.get("Origin", "").startswith(("chrome-extension://", "moz-extension://")))
        if ok:
            length = int(self.headers.get("Content-Length", 0))
            url = self.rfile.read(min(length, 8192)).decode("utf-8", "ignore").strip()
            automatic = url.startswith("auto ")
            url = url.removeprefix("auto ")
            own = self.headers.get("Origin") == "chrome-extension://sahab"
            ok = url == "show" or (url == "quit" and own) or url.removeprefix("video ").lower().startswith(("http://", "https://"))
            ok = ok or (not automatic and url.lower().startswith("magnet:?"))
            ok = ok and (not automatic or captured(url) and fetchable(url))
            if ok:
                incoming.put(url)
        self.send_response(204 if ok else 403)
        self.end_headers()

    def log_message(self, *args):
        pass


class Server(HTTPServer):
    allow_reuse_address = False


ICON = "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"
LOGOS = {40: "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", 50: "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", 60: "iVBORw0KGgoAAAANSUhEUgAAAMwAAAA8CAYAAAAqsFXrAAArZElEQVR4Xu19CbwcVZX+d6uqu9+WhCwEEpBdloRVFhFEdkVQASWgkI0MBsiiIvofR8ZJngsqAo4CQfJHIAsDJm6gMC6gRGQTBUESRAWCBgJZyPpeL7Wc+X2n7u3U6/RbkvdCEs33+3X6pbv61q1bZz/nnjKHnX2m4F8Iz9xzv/kXutwd6GN4fTzeDuzAPzWCnl+d4y0qpKTnP+tzUEFk5/IvpSB3YCujBwxD4oxh0K6MIigAyANbjVCTzFw4DzeXHYyzrUNEquawMWa7vGFdMAyvTZQ4BU2omKMR4UBEMhyx9N9KDGNgTAWBeQMBFiMnz8DHUghygL62pubbgc4gIpS6xhgTb++r1AnD8PpCGCQo4yQUzXsRyS6A+ACirUuYYhDJXgCOhWfOQt48hSa5Fx5WKmP3lmmyUrAzbK/ScWuAzGKMqUoyEZW2lMZr+3IdLVNmIX05vkMdhiGzlCGmH9ZjLMpyJJCUYVC0v9kWgkxl1XAiAUpyIkJzMFrMHOTkaQiae8U0PVlkEZUcPHa7l5hbEo5ZRORYAJcAOArAbgDWADgawCoKqJ6seXfIMuWWRA3DkBlCCPpjHT6JSrI3PKy1Tva2FFBzTEuTcR1i6Ye1mIJ+5lbk5fHN1jRCDgT6WXuznmSgpGwzxlDNKvrqhv+zIcMsVwL4htUqDrSfe01Qbu1FhI71nQAGWROI9/E+Y8x1FG59KdhqGIb04GO9uQxhshc8FQQ9iAtsVfgwqKi5uA6XoL9Zi5w8D0Hj5miadwG4pwuGoUZZISJ/AvA9Y8wPKB13ME1HOCIVkZMAXGtvhNPG1M69ZpYakEjfB6Al8/mSLWESZbjBg0Eb2s15qCQHwWD1dsAsDmkkjwqiDaPRH19NmWjTzUdKvoHd8P8QAAcCGCUi9wMY05VpYX0iaquqWuzMfKjnP9WaK318jDrjmevVnEFXJlLt+bPHZv0Ie9wnrPChJM5K3tcy0owSp8OS1zt/N74lB6B0p5QMbQSIYd0+h+V0A4MyIuyJkpwCg/XbEbNsYBqDEiLZDSVzmvW5NlmQceH5ojR0f9eC3/HFG3MmgP+xRNfBhCPxWEmrDEKzwL7UAeZ39YiPxJJ91Z689vt6xNXdMZl5cU5R5sX/U2NuNDeHevOz10pfhNfprpVzPzQrKAC8DOBgAAcZY1ZxTHt8l9dsj+tubai5sq9Nvvk9geX61Hep4Ggk0qJ+QV9qTc8AnmdAQZJYaWL4meFngiTpq6wOtWQZFTkKDXhgc7VMVhvwb5pfK+xiDrZEQKShxNQUONMY89OMKVK1m0WkAcC+gGom+j6vGWNednZ1xtbnuQZYAiNx8f/txhhGOKqwUaYsMZDgKeGyxzBcSLveMVxojGlz2o7ntv7aO+31cG6UyH8B8JgxRq+31tQUESa9GFVx8+M750h1zu/3t+d9AcAu1h+s8hqAZ+waHC4iC/k7EeE183rcmGVjTAftYOfN6FqH44BqJOotg2UYJiSbEJpDAdksU6YuPHtb20uCUjmG7xsUcqkgjhNBuSL6WUujhyAwiOPe5rI4dgUxdkVs9kVO/ri5AQCnXSixPmuM+bm7QBEZD+C79v9psgr4MICfksgzTMPY9xUAPghgz4wEKonIcwBmAbjFGBPaqBvH+SGAwzNmxV0AJotIzh43HMCTgMbPqeU4v3+IyNFkrEwI93sAjtfFSBnnswBupdlgxxkL4N8BjKhz45aJCI/9sjGmaImVoWGe73wA386cm9d/pDXFvgXgvdYHnAdgpp0n4cyxcwB9EVyTvwN4BACvi8KEx/G3l9k1ceYhGfVRAMMyx91pjJnajanW5whSQRYiMUMRyyAYnXfvQ8eBb7CuPVbtceh+DTjpyGYcsX8jhg9J166tmGDhS2U8vrAdv3m6DavWRhjQQgeeWqh318mob2Tehhye6t1AKZosQdC/qRhj7hARMgLNDRIRp7x3VYym0vtsALfZqI0KX8sEPJYah+FVvi4QkQsALLWm0LMATrb2PcUNgxDu98Q7LHFlsROAAwA8S/NGROj4UnNkfbEnrbYgc15vGVnlliVAB55zKIDPA3iPiJDZGSYlY/JYzj07Lj87BcAXLTET1A5kUmqOajTRguYo14Kfu7tMrc0xnYZhlLIWXLeeHLfFoQxDJollCBJpVD+gN+YYTS2+VqyJcOzBTfj0x4bglKOakQ82ZsIT39GMSecNwl/+UcGt97yJWfev1t825j3VQJsPQSS79gnj20Gcc0xupxnmTIYOk6QvICLvBvADS2Q8lhfO35HhHPGTcPjisfdZ4qRZ9QsAn7TfKSOKyBBnIgE4LkNwHNNJZTIImY3YxxIXiZnzppn1vGXISy2zcF78ztn8WXBeHJdz+//GGAY36hE8z89z3GAZiWviyi2cRqm96c6UzEbKOBcnUPj7WiZz6OlxWxQZWzhrum8eSOxc27VtCT5x/mDcd92eOOPYFmUWmltkAmocvmK+4vT/+78tj2um7Io7W3fHzjsFqn383rpsG8qWeovV1ikuWXOGUp7aJWvHL1ZOEGGUhqaIK4kg4fC1zJpsCywD8XvHfDTB/sM6778HquFJju+0hwMTgLxRbnXcTaP55UCnmt87U+ER6ytQQn8po704BzLpfwE4A8BEAIvsbx0zniciJzofxcKdk+80lah1CJqJJHj6Lv8A8LA1CQmX6Weo99cAHqT/kTGnsmN2Zt7UHtN7M2gz0KdJFmNSM+zLl+6CSR8ZpMxDxiDx01fZGOlnVCZJIjjt6Bb8+Jo9MOrz/8Bry0M0Foz+fisgKz0+LiLvsYRKYhhlicOJXR5L34Ng1OwgK3mdViJxXGSMecMy1akAvm9NFhItr/ASEfmGMYb+A5nmNKvJaNocRjufmqYm4JBlnGOcnwPgiJr1IoESZwHY2TJSWs4BnGqM+Z07XkTuoDayWsqZTwybk9HrwQmNVwD8LwBe44vGmAdE5CHLOBQiZF4y1w+NMdSgCs55KxUlbjb6jGHos6xcE+PTFw5WZolige+ZHmkKjaL5BmEs2He3POZM2x3vv2IxopjRtVRrbQU4Dv9onXM7G5w3/CfWrCJOr8k70L79OJnFEgeFyoMi8lUAX88wFgn5GAAMLpDQyDDuqo+05z/EmloEnXk6zG+3x+1n/SiaX45hSKA8P51lgv4Qx3Q5EeZCCiLi5kzmZf0TQ7+M6jmhcUQniVmOQ8b7LYAPGGOYB3GMwN/Sl6qVknnnD9ZG/7YX9NbwUTBkvLYtxvGHNeKq8TurqUVmoYm2Kcj5Rhlt5D4FfGniLljXnmjoeRuE80l+DGB0Zn70H1zkjO8vMIRso1eU/nTKueYP2N84DUNCdoEDJ82dz0MNQ7D2yoHEzmgVQeblsTTtCBf54vkZEicDEIww8TOtg7Pn+431m34J4GdWk5BZyQwaf7EOOc2tWjiGvo7MwvIUhqr5suZlPdvAJW23jt3QB+gVw5CWfR8IPOZUgKvGDVVNwy82l85putGvGXPmTjhmRCPWF5NqeHoroY2ZfOtbMD/BHANNqg8bY841xjCK5Lja2fMO66yd7ojLEQwlf9YHctEz4o/WlHGEvZ+tlcoyzJ9tYMGFlomjRFhSDkY7XBnKQ5nE5qZYE6QLHs93aop6Ot7Nb4m9RuZ6yLy9LUjVUqMuGHSrYlMWsQqXdCyHCUoVUe1y+jEtOP6wJvVHeuOwq1iTVENN+OBAXH7Na8gFHsIoDRC8RSCBOGKkM8wSGOfIV4svMzfWEZRmrzMMxMpcNW1IBSRCESFRuRCek+TEm/pDY9aLCHMTNAU5B4Znaa5lcya/N8YsFZEXATBZSNAUc0GBtCgQ+FVmvXT8zHUxFzQlE9niPDk3Zq2z4GeamOwEmivpw3xIsx1Pk5SZkD59oa2OTWYY+hT0Lda0R9hj1zyOP7QJI/Yu4Ixj0/B5XdEgnfshLrmZhaG6AnDiEc1objR4bXmk780Nnq0WeEvXjfs2WFhXRW15v0uyWRPoQxlzhmbWh4wxNN0IlxG/3P7fETbhwsIEAwVkGPc9/ybzOTxmCfTxDMOwvu1cewDvK5m36tDbLDsdeGcykmkfz/oSdkwmH7MBDZp0W0pUkRldiN5ZO8cxl5StXrChekb5sgJmq2CTGIZSv72coKng4erLd8EFp+2EwQOcZk5RzxRzuZmewvILdhkU4NbP74Ynnivisefa8cTCIvI5o+fvXZ5mk0Ct4Gx/NTfqlIs7gvoRgKtq6qe+KyJMzDFaxfKOqQDOq6mIphn2p0ymnr6Fy7GQeOknuUpcMu9TVgrT32HWnvNitpzjOmf8SWPMm9an4FisRGCggYTJYxh1YzkPtcyrNoJ2iw1cZHGxMYbBhL6Eag6baH3JJl5dQIK+1vdFhOHu11lJAGgVwVsrJjtBjxmGzMKQ8d7D87jjv3bHyL0Z8UzDxrQ26Pg7QndgqJifP7GoHTfMXoOmIK/mFlOljIgN3iXGV6cMVSagFqplNmofai6+yCA//e06XDNnBf78SlmrAhggeAugRX+2hr/uCe2NZ/3YH0SEpR0sIaE2YaSKezSY9aff4nwcjuMIhBLnC66+y5puNLUY3mVkjMRNRnO+wTMuRA3giZoQNuu8yBxkChdOdsWWL4jIHAAs7eHceAwd/Ketz0SGI1O6wlLOlaUSczNM15dwjHuvDcdzPVytGOvz+KL2yQYcXCBiq6FHDEPCpWbZc1ge869+G/Yalq8JG9czxDaYYUsWe7gzXID8qYuQFAswfoIwFLz9Z2fhy+WhG3LgdUBGITMxmHD2e/rjpCNbMOHLS/Dgk20Y2N/vg/qzDnC+S9Zx7SlXugjYZOtvMIHIcVw+gwTosuhZp/ortnCTEpeVAowy8Z1ahn4LGcCVphBMCLpSekp+mkw0/Zy54hiR4Wk9NBOd+7Qtr3FlPZwffQPnBzlG4lypySbYuZDx3ViuWtvd9K7Wxx3r3rOmHUuIOMZcW33A8h6e30UOuUZOwPD3TuC4cqRaMzF7LseMfY4eRclIsNQeMz47rMosJOCeRsLykkPDO15H4+l/QOOHnkXjWc+g4exn0X9oCKNr1vmaU7Np5I2UEwsGNHuYM313nHB4E9a1xb0KMNQBw7O8Ya4dDf924d0uYaNR1EaMpFFyu/IY/t4RHNebf1NQraR5Zoz5T1uwWUsA9GN4fqpyHs93/p95D0ILMm1Uzc3Thbs5NiuDCVfAyLnRr3EFku46s3Bzo9ZhUvMZ63S7ufF7NydXVtOZ0OVNY6UCjyNT8r2qLex6sXKaUciPAPibXRt3La58hkGIi20wInvuWs3D4Ai/J5N1OFdfolsNwzDvm2sijP/AQLxzZBOiSLSyeFMgEMTFHJKkCcm6RpggQRIK4mjTxiHjxDHUh7nhyuE4dcrLKIeMqPVZcnO5NWWyuwNpRzvp2i3TWNucGW+WlbBCgMTAchoSj0s4UvrPs5EuVwns4M7NSBkTmSRS55cwschKAMIdd3emdoxQprKVxtUGFJmdoZzbOSJCpubcqG1IbBz7r9bX+b4tp3F+hrtRTJbS1MuGs11ApFbqkZmZ26H/5jZ1ucCGHmtNWZ5joYgwEshaNyZSWQBKRmJQYwZ9KFvQmt2CTL/PgVqYa5X93gmMnloIPUK3DCOJoJD3cMGpA1I/o9ZR6Slo/ntJ5rV518G8D6N0ew3L4YPv7ofbf7oagwb0jWlmjOFNYPXtRuhpkwVLBBpKNsbQrOJro70l9rON9pu7vAnLZGyNV124vgLcJm21WbdzzoZ/Wb7iEqi1nV3s3LLM5oIdLH/hq965HBO4d/ofZMh6x1ZN3gzTUPt9ja86nWa4TgxodHZelvl09n1v80Id0KVJRpOrHAmGDQ5w0N4Fm3/pKYdsQdgiz/e/q18alu6j2hna1Hb3IHdLutcmX7HdlUifhjsX6ciT+JSQMp912aerk7lwTh3m09lxna2+2zFZMw81uep9lkW9c3V1l3u6lk7IZNaKa5f9P/2d7D2ptw5dft9X6FLDkGFogg0bEmBgvzR83FO/ZUvCFhNo/mfIgADFcqKap7d84/yQvpp7Nvzs6rF62sGkp3Pp6XG12Jy5beq5eqqVU7pSgaKl/ZnatWqpf3djdfd9X6FHTv+2Cu7eDIJtJEDfDbpqLLG1sa3NbVubTxZdahgN5wYGS1dEWLUuVi1TL1+ytUCHnxpwW9B6/4qgS4tp0zpmrhmVa23dUpUBWxwybVotT3S4nm4ZpkCGWRnh+ZfLeNchtlZsk636vgWTn2x38fzism4pGNDCzH/vz6EEMGpU11p3xDJ79Sdt14TRF6AridbWznZIbpcw3VxPt1EyRsXKlRjfe3ANjju0CcLs+uZGyvoIabQO+N/H1qeMoiqm966HEsD8+T2MqiyAjBrlY968Lvt4/TPC+Rgy9eKdkSSTbalZgnzeQxjeb26c/TuZNs3bXjTNhuu5qD9ifwqMycMkMQoNPtrLC8zNs3/trqdbhuHelp36+Zj3wBpc+N4BaS4mlmoyMQtXJpPuBUzYWk+bucaM7NUJI4uXsJsAInsck5gmMUr6ne2n4TmYj3nl9RD3PrwW/Zo9LcHpC8iksSMR+F9EHEU0pDcaM5EyjHkNvnkaZXnY3DL7VTIrGcf0mNH+CTB9eiqhkvKuaGyZllbEJkBTI7CqwkTj74CHtli2vc/hrifKDUDOfAX5HPfPA40NQLHCzp3MPen1dMswBEmHNDnpG0vxg692LI3JklVa1m/pTHy4/Gb/ig8UN96NGrQ1oaW6raJme1MdOEZlVGzqda9hzfoY/Zr8vivENMlwNDZ/GOVKJ1WkdpKSAPl4tUwdfzfaSl8yt939Wk+ZRs0+C9Vo2yjcPLucY+BHKJaiNDyp2xYYgum242Rv1qA3v80iO04VSZIgkjWI42aIhDAmB2hzkip6xDAqPAoeXlla0f329YovwwiYec9KrF7hIzjmRVSOWggpNiKXS/DnAwT+bi9DwnxV05C5lp35a1xl/oxcSE2UouneE7BmaQ6nv6sZ7zmiWbUHmZJaRVs3tSWY8JUl2pppUP+gjwsw/RClSoyokqRGH0HusEWXqjCF/wbwvJ1QyF8Ggw/JxIvGmpl3PtiZGcLPVeK2LoizBNjZ53pW/U0Gra1MwFQZzDrcG2nBWjOodhz3/UbjU161tib1zEyZdmJQO3dFkhgYxild7bUJYOpHXt21mtYFrO/YcB00a4n585OumFN/P3KRMedvMJn1s0WLDLV7Z9dTK4/c+bIWgSxdGsi0acDrLMvjNRgyPgnPbaLbNIYhWARJaf73N0J84NOv4LOjB2fK+0nMwB675PEfN7wK/+cG67/+CPD2JUBbA7BfgmavAVLKKe1pbZpnsPy03+LqYgQUPaB/G3K3nQXznTYceoiH/zducNo8w/pLZNr7H1uHr81ajkWLyxjUfwtUKye0CeGrHeluvB/4VZ/N7VMIQyCWGMUS64SGoyH/U5k0+iTT2vpErabR/7e2uiJMyKRRLYgG+igUSqa1lRnqNGlYY/N3Z/9bh7tbDdXZOPU+t7Z8rGbmhAn9EASemTlzDYlc57iZj6bYaA3s2No1c+ZMls1UhUTdeW1Yw3TPzqfGD0AQh6a1leUzG61dZ7BrrD6qTJ1agLe2EcVCm5uDTBzj19/RtRkM45iGnVxYmv/5m9/Ad360Cscd0oQj9m/APrvldf/KWSc14ZFHGrDztZfizWtuBppLkFKA2IurgtqBJtkA8SH921B44BT0v/tclHdtw5j3DcKzfytpZ0zu6HzupZJqlCcWFXXf/4DmLcAsWTCJJpIgl+NWzy9A8Ag8NV8HA+Z4GHMh8sEgVBjXjmPkgwYYb65MmnQEZsxoszsVxN0gufRjb0dDw3hE8SkQ2QNBqQAp06RjCf89KK/4H9Pa2s6QJqM0MvWi3ZH4t+sjCcTEyOd8lMMvqfM5cWKON1imjD0Gvv81RFECMYIGPebn5qbZX5cTTwzMggWRfHZCP7RFs+GZAZAkgedz4SaZm+c8L5PG3oGcvweiKEShkEO5/BtjzHSZPPZieP5YJNEBQJiTKWOXwHg/AcJruR1bd2dM75QmN4KuBTXApHGHIzDjkMgJkHA3SJSDZ1bK1PF/gpHvY+CsearhagSHE0AyafR+CIKpmDqea7grIq8kn7j4OcTJraa19Qcyecz1yOUPR1gJEeRziCoLzU1ztDOmlgTZcWXSRaciyE1Esu5IhMlAFCor5BMXP4pKeB365V5BW9RllLRHJlkWlPSU/AP7BVixOsLdv1yDu36xWjUBxZ22fd0pQbx4CBqv/zDWTZsFTc3XScPzo7C5DcELu6PhxrNRKRTh+cDVd6zQHIvrc8bAQyFv0L+ZVZapttviINOoRkmeMDPmVveWALhbpoy+HlE8H/nckaiEBpUwQmPDfii1XWKA/ybhy6JFQs0ik8ZdCd9rRRA063hpZIQqlip0XxjvAzA7f0omfuzjprX1sdRkGLQcsnoEmhqHoxICjQUgDLn35ddYtSrtZ5bg/WhpPBnFkm0VGADlcLgA12Do0HSBSuF+KBTO0fPxphXLReS9pfqdkVOQz79N/6aTW6pEMnnMDDQ1XI6K21JDV9cMQS53OMpyjkyecAbMbUsxrQcO/dIDjEw7yaMpKZPHfhW++QxyOdrQzNRk1sDfHwYfwcrxn5SJ5YtNa+ufq8SdEnksl150LoLgduRyAxBFG1qjemZ35PNnyOQxV2u3z0L+OLWgCzkgrHCHJujQy6hR6TicRy74XGptU4CrNTgIQbA/EhmF9vA/tVeb8Ro78y43K9Of9hsT5AKjycxBAwLNhfClQYDYgwxoR+HRQ9B0xxmQpnYgqTkVFy0fwlvdjH7XfBSmnAeCGJIYZY6dOF6zh51afAzZKUBzI6NhvW8ju+nwWkjEMmpU3r2bG+e+DC/5MOJ4jdqWjKgxIiEyViUwmUWl6uhpaCpciyRpVuc4DMNq5peaoVIJUSpF8MxINDb8QiaPOYq/MzfcwEe+3YMkiRFH7dqYWnR/DTBwYJr3MDgG5XKMMKqgEkVoK/KYPTBpwh5V+zy2e3LCSruOBdxvvjVrtZo1YtagEsaqYbhPAvIeeP7laC+lESI6j/xNGCVoL5ZRKByCJGTfsp5h1Sqj5tXlY29BU+PnECe+rkGUWYM4jlEphyiVI+SDY1Eo/Eouv3AfZTJqUmqcT4w/GoX8PAgGoFQKVaPHSaSSk8xXLEfwfLa2PRzr22KEcUWva0NvAk/vxeVjP4PGhs8hjGKUKxGiOEJss3flMl3VJhjvm1pdnXbHr5tt3CyGcXCMk3a1TCOLVUQekgHr0TjvFBR+eTSkX5sykoLuK60eL0HL9efDf2UXSGO5ylSuAaB2x0xo9bylDTA6QiSxBBgrMc+fX9Gb+e05f0cUz0M+T3GZIFZ/fgSmjt4rvUFjTkQ+Pz2NImnkwkc+n0MibUjiV+F57MCe7r+hhjJeCwRz5MrR3DVJz2aBNonmfhwSGzBSpo3KqzlGP0hwBOKYFXR0tFPHuZBrhKmwZ7NdZxyh52VIlO+iW5pV6lZbxYrd12JMwTaBK0GSV1XCBqzQ0yfxFlAs0TQ8HVPGHed8mq6g63T5mAvQVPg42tudoAh0DSRZjThZCs/z4ds1KJdD5HLD4Pm3KgG88IKaUYjib8P3AsRxBJhcuo65AHGyHJK8jsC3xVGG+2PYnNvu00mDNmriXjpuL/j4kiYUNTwsPnJ+AN9nxpstq9Ygp9t+naPfKXrFMN2CgqyxjJYbz0WwaE9IcyllCuZamotovuP9yD96sPowVWbaHjCMu32VkB623ZLYGypBLiggNnvoJRhcBeO58F+6iSisfAt+/kB4yQhIchyi5Bm9UbyJlQrNugNR9NlZk+v0BMphEcbLqcQ32B1v5G3vssJI+N4wlSZkPGo4jeCRFjz2X05hcFgqxUwOlTCBH+hWA0rwDsus/lpAzfIj5IOROj9fjkSc/EHNCH7P8X1ej3DrcLegRtY10H3khnNMf1+u/Bf88EA0BwdA4tORyGJdGzIuNWYudzKmjDmNPhiWv3QcguBYlCuJMgofLstHe4ThBEh8ALzkAITxKBgsh6drXd9W92UcCoUGley8c7ymOHkecXIi/PggiDkQYTTN5kW6rBnZZB9mk0BN4scwpQL6feNjWHPtzZCmsjIRtU7j906GDCCz1JYjbeNYNFT00TZTzArrm6Xqm3sNjBeolijiBIRh+jk3FFXCn5mb5nwqc2WPySWjz4WHZ+F5jJ+nZpARPg7iDtwy6xVMGvtHBP671JSjZC7JSO2LJt6xSuCMiiRS0m7yBukYEGUYnUMJByiz+R6d/b8iKrB3stsdYZnKkOn4/TIk7WPNf89nmyc6yk/LlNH/BjFPang19UGpRdmssAvYcPzQ5oNh5GD1OUikDQUfpfKtZsYc9nd2eEAmj7kQCB5OE8XCJnQexOPjQ34JmFORC1gwmG6/zgUc41Pm5rm3Z8b4vkweU0IQ3KuZ8ioy2yBMcnLq+NqHEiXJehj5oJkxm70TCPaW+6JMGjsEDfmpmlroBFtWwxCJpwzi/2MoWq67ANJYRO75PdFyw7nKPNtu6q5r6OrH2ny8IzxZh3ZvX+RyDWkJgo2ZJbiLJgbNKn6iZt2tc19GHD+iEo8ylnkN4O36nf5QHtJ9C/RQyYyeSbtb+jheM8kBWyjiMQD32rIUmhQHa9i2ZHaDMcPVD0lTJb9Vc26ezXtsIKxEcwKJPG1mzF+vOZfpxqg5NHjfhYjiV3XbbRrT4axqmxV2hNg8gMhBqXYCtULaJNuTu9QPnDgxp2vAcPFNcx5DFD1vr4Xz4BqwPzVXeF/Q3+IoZOpyuBKBzNcxuJYckUGSm+bch0r0InK697aDhpCpZxQg3h5pzshpF3nI3DD7xeo8GKThOF7yXW2Ax5SCu97a25tZuD6px6oLBgH6tyP/xEFovulcNN90Dky5oNqnD7vsd0T9Bi99g4EvkSpInCNSgSokirTboARLABmoJkL6fPo0WmFkhTrBi5AmL1et0hAqjLe0Wi6ht0CfY5/2EfDwK3VsySLKe8IuMiSqI1VzkNC5o1NwX7pPGyHyuRY0RQdBvH2QL/C2s/KIg7FHALDQFY86cKHoU6KofywaKmgFI3wsLmWJEAMQGlbbpMUzST9b46eVTnodxqxSf3DYsHQNRoywDQDN0jTXxXPodXLLNJH6c/xcv5flGLRfu46RJnITJjztWr2W3gs7T+eytw2nadhYjdJqF0os0bUf9oJLBqd+asWsQhyX6pZFWegqM3HtmxXwDLd1byHzyDJN473vhr94GKTR+jNbBAaB4Vb8TbvHdcGdfySkZcv0XSXwsA+oYQ4jHwV9URpotM+T5FXcdNtS+H6CJKbRpnFpqx0G6E0aODAVUiNGpFEkwZCaaRYx7IW006Tv/R5huEL9GAa5DPaRy8ccBGP2SJ8VojN6HD5+hwp/Ip5qpMQcCySHWCLLoVwpA75tnnFSZza62kQbrUEn0aJuwcfuVa04ajH1tTXiiIc0LA3N0qcbx/hwIhcNoiZNy2vEldmIsU/ZGozlyxt0jGmW0xkyViI2O6fKpWaHbByHAM1WV7KlAmfXNEHKhzyn89AxC0ELPD+vJmQnSBMbrPSQN+GbN5V5+oTQ6oHOPs2wQIms2zXfXPDpcoE+oqRPLM5UGi5Iy1q0tIOLPWXcNcjnR6JC+1qgzrsx9+qxsXkVYVRWe1wlpi7p2Sq1aRalmetILhs9FJ45XntOkTDJdDAv8Rxqln1r1moYPJE65DyN2QUG58H3Wb5hUCmXEJnn8HpxMcL4NXgaTSJF8Clm79S/2WeXTcln3PZ3jQFt6b0qxibJ4uRv6r+4tknKyPGHVJKftEBLcDSaeNnog+F7I3VjE+ExfKrNOCggFqfhVDCoEiOf3xlYc6aOsWiUbsVII5Kjj4PvHYCIi2R9KEvyZtYsJqqWpOMao2vteyfKpHFkmkgZZcR8TQMgic5HPmClB72hrsLKNNnakdMnxrFJSR9I5s6gSastxSycdx4+XocvL0K0M1EvN8oYr6BlFFeObpLJYwbLlPGnyNSxP0IQfEabS/NSmLUthwzHfpN3BUP34I1+CoGfJj8Z5fG982XK2CvkilGNNkezHwL/bgQ+4/6WWNTuYIdKoFxOVb2YB9PqV00O8JmK/6bahUwELMR3Zr+mN9szTyKXg1YfpKLz5DQy5tPSf0gZefpGm722ANjphH1fmv6IJF6MQE1T7hFhiftUmTRmDDAtJfQpow9D4N8Jz6RSnduc0rKke9Jr9x5Kw/X2c30sRO4G+eT499Gc0zGmjjsWvj8njRRm6TZjQop5OH1AkX0Qke8PZHWBfHLCAWnKYFQgU8aNh+9/Lo3IdW5mucSIms15PAlPH8jbJ5J5K4AWTgF583t4+tj2zTQvXWtYSkiDmxCveR4lbyEEf4FnHkSQOwcVFmiqQ5+gUPCRRP9uZsz9G6adrwk3eN619iZxcen0cj/19Sg3LpRJYxl5egaBT6ImQZEB2JxgCaKGOWru7bU4TVD68pBKRRIEq2c9b0+VgCyJgHlEA8opfqsmmH7n7QTPY8sh+8g32wVz5KItKAkd0gCTaZ3ZDvG+qcEIzolIpIBcbjZWvPycTBr7ByTeH+B7h6rvR8lWyDO0/BSWFe9TyR8VfoMwfBb5nDqKuoZswZTgZ1jx0rPCKGIij8GYfRBFXJ/6hJuLZmmy0iWZuea5gJr9Gb0XKxoXwvdvR5xQwqoj1BnxVhmGhBbgFTSYX0G0Y+j2tpGOzNKAwLyKBnkAor3jNku7pAScEhudzaEIvL2VUEmEzBCX1WFINLJTyAcoFq82M+Z+W29y6/xQSzpuvOOHaC/dgaamHA0KsGs/M/IcKxccBeM1pQlLRPB9mgE85mIWO+quz9YFKZG9XlqIJHm5Gi2L7UPaaa9L2gUzJcbkUS0KpR9DbSTCIkqGs1cjitKm5AtHbGAYd43OYOzMrEgZcsNr4+hR+t2G41LlMHFiDjsvnoH20s/R3JBXpkmSCFHEx2kfgFzwDpXkIfceIUqTkfFaiLmYSU/6emlRpMdunTTVaN6m2XlqmiDg3iU+Oye25J3mitJcjJuPbjk237rzBUhyDRobmOhlICPRjL9nCnovPG8/hGHqa6bMnf5ejcGOwY4MR6YE1yj3Ie89D9F2vtsL05AxmNcyaDZz4emjGzdDu7AuJ5VCvr5TjadOYlr7RNOIGeKGQh4NBdpEL6JUudDcNOcqZRJWAnCxWdpBB//k0iUolm7W/AGPD+hjJLASlX5PgIaGHARLEYbnmJvnPOBse622mqd2fgWCR7UBNS/KZ4WAH2hZTSQbuvMH8hyiZKUWjKrvZHytMTLmKTPzrhU6n2zCko/LS03A9D11Xuugi+NoLmlTbY6j2o/vG2hKmb7lPBTL89CQD1S4MDxM38o1Y3BrEMd/Ral8hrl59rO6lvT1+D5j1oOolC/TQEqhEOj1p6VIKR83NXI8tpt9HA28XqT3TiS9nkWLRAXZkH2+gGLpdl1v3g+tfCCJR2mdHX29OL4WkLVpp0rDc6VrnkGNCkuL0lrkO8h5i5FoQ0Q7sW0W9M/yer/6mVuRk0W90C4SIklWIUnetO+rILLhlSTLEMd/QhjdjTAci/UrjzAzZmtuIetMO6bh3g1z46xJiCqn6m8SYedI9ghm0dw6xPHTCMPpaC8eYW6e+5ONNqG5ELCR+xDHbHS3ArGsBLzVEPOImTnn72nkbppnbrhzreZt2A42kZUQYVJ1FSB8SjOfBJgabBuQXiPHTN+ZvNsYYjo/LudHmXWy4yQMtQKnrVL1bmbMWG9unHUBypWzESf3QLQUpZw61loi8zjCymeA6Cgz867HstXKbn+OmXHnLSgWT0AU/Rgi7E4aqtMtWIj29ivNTXP4GI8VSHi9WK5zMrYj54gR3HaeYHqrmBtnTUC5PAaJPAoR7gylzb0WiTyMcnwmUGrVDqBca65fwjXvuCHOHHb2mTV2LZmmDDH90IaxKMuRAHfmVp+ps6Uc9k2BsxACZQ7frESLmYOcPA3R0H3nptgz99zf6QVox5Blf+2HfE60CrkWLQ0RvnHb+toNUJ1tT3abvKqbtq64ohHJm7ugHBXgBWvMjFmuDW2X25xVOyz7a5qb4NyIYqFiZs7ssLtRxo1rQFNTI/Lt6TG8hkWvrtMykxoI969Hwrqs9FqbvIq5bq7uL8miq+NSyZ2jKZLOi+MEg9u1eNRC10DDc7aRIbcchLIzwiiAF6wyN9xOBlDUlvbX+1w+d/lArF47FPnmIgYOW1Jd29rrKTdE5rbbOjwcKp1GKjRk8keHwxT6oxKtMTPv1Apuvf+rF7fodej1NBm0txfTSFuKOgxDkGnIxAnKOAFF815EfBqc1gJy7TfLN+gjkI6pbfl4jXXIm6fQJPfCw0qI9qfuem5dMUxPkYYil5m6uxDroN4uvw3EwMz6gjjjvP9TIl2zEZoQ7cCQ2qrpRL+7tXQ7Kjf6/Sb2U9B51OzudN2CetKXoROGUV6yvk9JCTE0IxHhQEQyHLEmo9+CgMtGoEleQWDeQIDFyMkz8LEUoolxvrpn5O4Ypu5e7xp0tZW2K3TYVjx9uj53pssfZFBvXrXz6MkxVUatEwmqd13dHVf7fXdr03ENWrUmr6drQHT4fWbbdnfzrIVucWDVds196DBOGt/scE1dMIxD6tcY7fechm23eK6mSzBMTg3JubinUjgTrXt0xzA7sANdoQfVymmhaGruWB7fqtGz2rl0r1V2YAf6Cj1gGIcsYW5tx38Hk+zA1sH2mtLfgR3YKvg/izVnIlgFBQkAAAAASUVORK5CYII="}
LOGOS[26] = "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"

def bar(ratio):
    full = int(ratio * 10)
    return "█" * full + "░" * (10 - full) + f"  {ratio * 100:.1f}%"


CATEGORIES = {"برامج": "exe msi apk", "مضغوطة": "zip rar 7z gz iso",
              "مستندات": "pdf doc docx xls xlsx ppt pptx txt",
              "فيديو": "mp4 mkv avi mov webm", "صوت": "mp3 wav flac m4a ogg"}


def category(name):
    ext = os.path.splitext(name)[1][1:].lower()
    return next((c for c, e in CATEGORIES.items() if ext in e.split()), "أخرى")


VERSION = engine.app = "5.6.1"
ERROR_LOG = os.path.join(os.path.expanduser("~"), ".powerful_download_error.log")
UPDATE_REPO = "Max6630705/Powerful-Download"  # مستودع المشروع على GitHub
SORT_FOLDERS = False
SIDE, PAD = ("right", (6, 0)) if RTL else ("left", (0, 6))

def expand(url, limit=500):
    """يحول file[01-03].zip إلى ثلاثة روابط."""
    m = re.search(r"\[(\d+)-(\d+)\]", url)
    if not m:
        return [url]
    first, last, width = int(m[1]), int(m[2]), len(m[1])
    last = min(last, first + limit - 1)
    return [url[:m.start()] + str(i).zfill(width) + url[m.end():] for i in range(first, last + 1)]


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        self.links += [v for k, v in attrs if k in ("href", "src") and v]


def page_links(html, base):
    parser = LinkParser()
    parser.feed(html)
    wanted = {"." + e for group in CATEGORIES.values() for e in group.split()}
    found = []
    for link in parser.links:
        url = urljoin(base, link.strip())
        parts = urlsplit(url)
        if (parts.scheme in ("http", "https") and os.path.splitext(parts.path)[1].lower() in wanted
                and url not in found):
            found.append(url)
    return found


def numbers(version):
    return tuple(int(n) for n in re.findall(r"\d+", version))


class Extras:
    DEFAULTS = {"progress_window": True, "popup": True, "sound": True, "watch": False, "sort_folders": False, "ask_info": True, "confirm_delete": True,
                "proxy": "", "small": False, "font": 10, **SETTINGS}
    SORTS = {"added": "تاريخ الإضافة", "name": "الملف", "size": "الحجم", "status": "الحالة",
             "progress": "التقدم", "speed": "السرعة"}

    def init_extras(self):
        if self.cfg.get("proxy") and "proxy_mode" not in self.cfg:
            self.cfg["proxy_mode"] = "manual"
        for key, value in self.DEFAULTS.items():
            self.cfg.setdefault(key, value)
        self.events = queue.Queue()
        self.drops, self.watching, self.away = [], None, 0
        self.sort_key, self.sort_reverse = "added", False
        self.query, self.shutdown = "", tk.BooleanVar(value=False)
        try:
            self.last_clip = self.clipboard_get()
        except tk.TclError:
            self.last_clip = ""

    def bar_item(self, title, menu):
        item = tk.Label(self.menubar, text=title, bg="#2f333a", fg="white", padx=self.px(10), pady=self.px(3))
        item.pack(side="left")
        for event in ("<Enter>", "<Button-1>"):
            item.bind(event, lambda e: self.open_drop(item, menu))

    # قوائم خاصة: قوائم ويندوز لا تُفتح بمرور السهم
    def open_drop(self, item, menu):
        if self.drops and self.drops[0][1] is item:
            return
        self.close_drops()
        item.config(bg="#56606e")
        self.show_drop(menu, item, item.winfo_rootx(), item.winfo_rooty() + item.winfo_height())
        self.away = 0
        self.watch_drops()

    def close_drops(self, level=0):
        while len(self.drops) > level:
            window, owner = self.drops.pop()
            window.destroy()
            if not self.drops and owner and owner.winfo_exists():  # قائمة الزر الأيمن بلا زر أصل
                owner.config(bg="#2f333a")

    def watch_drops(self):
        """تُغلق القائمة حين يبتعد السهم عنها قليلاً."""
        if self.watching:
            self.after_cancel(self.watching)
            self.watching = None
        if not self.drops:
            return
        x, y = self.winfo_pointerxy()
        inside = any(w.winfo_rootx() <= x < w.winfo_rootx() + w.winfo_width()
                     and w.winfo_rooty() <= y < w.winfo_rooty() + w.winfo_height()
                     for w in [d[0] for d in self.drops] + [self.drops[0][1]] if w)
        self.away = 0 if inside else self.away + 1
        if self.away >= 4:
            self.close_drops()
        else:
            self.watching = self.after(100, self.watch_drops)

    def show_drop(self, menu, owner, x, y):
        post = str(menu.cget("postcommand"))
        if post:
            self.tk.call(post)
        back, field, text = self.palette()
        line = "#4a5059" if self.cfg["dark"] else "#c9cdd2"
        level = len(self.drops)
        window = tk.Toplevel(self)
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        frame = tk.Frame(window, bg=field, highlightthickness=1, highlightbackground=line)
        frame.pack()
        last = menu.index("end")
        for i in range(0 if last is None else last + 1):
            kind = menu.type(i)
            if kind == "separator":
                tk.Frame(frame, height=1, bg=line).pack(fill="x", pady=2)
                continue
            label = menu.entrycget(i, "label")
            off = str(menu.entrycget(i, "state")) == "disabled"
            if kind in ("checkbutton", "radiobutton"):
                value = str(self.getvar(str(menu.entrycget(i, "variable"))))
                on = value == str(menu.entrycget(i, "value")) if kind == "radiobutton" else value in ("1", "True")
                label = ("✓ " if on else "    ") + label
            elif kind == "cascade":
                label += "  ◂" if RTL else "  ▸"
            row = tk.Label(frame, text=label, anchor="e" if RTL else "w", bg=field,
                           fg="#8b9096" if off else text, padx=self.px(14), pady=self.px(3))
            row.pack(fill="x")

            def enter(event, i=i, row=row, kind=kind, off=off):
                self.close_drops(level + 1)
                if off:
                    return
                row.config(bg="#56606e", fg="white")
                if kind == "cascade":
                    sub = self.nametowidget(str(menu.entrycget(i, "menu")))
                    right = window.winfo_rootx() + window.winfo_width()
                    self.show_drop(sub, row, right, row.winfo_rooty())
                    child = self.drops[-1][0]
                    if right + child.winfo_reqwidth() > self.winfo_screenwidth():
                        child.geometry(f"+{window.winfo_rootx() - child.winfo_reqwidth()}+{row.winfo_rooty()}")

            def leave(event, row=row, off=off):
                row.config(bg=field, fg="#8b9096" if off else text)

            def click(event, i=i, kind=kind, off=off):
                if not off and kind != "cascade":
                    self.close_drops()
                    self.after(10, lambda: menu.invoke(i))

            row.bind("<Enter>", enter)
            row.bind("<Leave>", leave)
            row.bind("<ButtonRelease-1>", click)
        window.update_idletasks()
        x = max(0, min(x, self.winfo_screenwidth() - window.winfo_reqwidth()))
        y = max(0, min(y, self.winfo_screenheight() - window.winfo_reqheight()))
        window.geometry(f"+{x}+{y}")
        self.drops.append((window, owner))

    def build_menus(self):
        self.close_drops()
        if "menu_top" in self.__dict__:
            self.menu_top.destroy()
        for child in self.menubar.winfo_children():
            child.destroy()
        top = self.menu_top = tk.Menu(self, tearoff=0)  # حاوية مخفية للقوائم

        def menu(title, items, parent=top):
            m = tk.Menu(parent, tearoff=0)
            for item in items:
                if item is None:
                    m.add_separator()
                elif len(item) == 3:  # خيار بعلامة ✓
                    m.add_checkbutton(label=T(item[0]), variable=item[1], command=item[2])
                elif isinstance(item[1], tk.Menu):
                    m.add_cascade(label=T(item[0]), menu=item[1])
                else:
                    m.add_command(label=T(item[0]), command=item[1])
            if parent is top:
                self.bar_item(T(title), m)
            return m

        def radios(variable, choices, command):
            m = tk.Menu(top, tearoff=0)
            for label, value in choices:
                m.add_radiobutton(label=T(label), value=value, variable=variable, command=command)
            return m

        def check(m, label, key):
            var = self.check_vars[key] = tk.BooleanVar(value=self.cfg[key])

            def changed():
                self.cfg[key] = var.get()
                self.store()
                self.apply()
                if key == "autostart":
                    self.autostart()

            m.add_checkbutton(label=T(label), variable=var, command=changed)

        self.limit_var = tk.IntVar(value=self.cfg["limit"])
        self.sort_var = tk.StringVar(value=self.sort_key)
        self.small_var = tk.BooleanVar(value=self.cfg["small"])
        self.dark_var = tk.BooleanVar(value=self.cfg["dark"])

        menu("المهام", [("إضافة رابط", self.add), ("إضافة فيديو", self.add_video),
                        ("إضافة ملف تورنت", self.add_torrent),
                        ("إضافة تحميل جماعي", self.add_batch), ("إضافة من الحافظة", self.add_clipboard),
                        ("التقاط روابط من صفحة", self.grab), None, ("استيراد روابط", self.import_links),
                        ("تصدير الروابط", self.export_links), None, ("خروج", self.close)])
        menu("ملف", [("فتح الملف", self.open_file), ("فتح المجلد", self.open_folder),
                     ("نقل / إعادة تسمية", self.move_file), ("خصائص", self.properties), None,
                     ("نسخ الرابط", self.copy_link), ("إعادة التحميل", self.redownload), None,
                     ("حذف", self.remove), ("حذف مع الملف", self.delete_file)])
        speeds = radios(self.limit_var, [("بلا حد", 0), ("100 KB/s", 100), ("500 KB/s", 500),
                                         ("1 MB/s", 1024), ("5 MB/s", 5120)], self.set_limit)
        downloads = menu("التحميل", [
            ("استئناف", self.resume), ("إيقاف", self.pause), ("إيقاف الكل", self.pause_all),
            ("بدء الكل", self.start_all), ("حذف المكتمل", self.clear_done), None,
            ("بحث", self.find), ("بحث عن التالي", self.find_next), None,
            ("الجدولة", self.schedule), ("محدد السرعة", speeds), ("الخيارات", self.options)])
        downloads.config(postcommand=lambda: self.limit_var.set(self.cfg["limit"]))
        downloads.add_checkbutton(label=T("إيقاف تشغيل الجهاز عند الاكتمال"), variable=self.shutdown)

        sorts = radios(self.sort_var, [(label, key) for key, label in self.SORTS.items()],
                       lambda: self.sort_by(self.sort_var.get(), False))
        toolbar = radios(self.small_var, [("أزرار كبيرة", False), ("أزرار صغيرة", True)], self.set_toolbar)
        language = tk.Menu(top, tearoff=0)
        for code, name in LANGS.items():
            language.add_command(label=name, command=lambda c=code: self.set_lang(c))
        menu("عرض", [("إظهار التصنيفات", self.toggle_side), ("ترتيب الملفات", sorts),
                     ("شريط الأدوات", toolbar), ("الخط", self.choose_font),
                     ("الوضع الداكن", self.dark_var, self.toggle_dark), None, ("اللغة", language)])

        settings = menu("إعدادات", [])
        check(settings, "التشغيل مع Windows", "autostart")
        check(settings, "تحديث أداة الفيديو تلقائياً", "engine_update")
        check(settings, "نافذة اكتمال التنزيل", "popup")
        check(settings, "نافذة معلومات التحميل قبل البدء", "ask_info")
        check(settings, "تأكيد قبل الحذف", "confirm_delete")
        check(settings, "صوت عند الاكتمال", "sound")
        check(settings, "مراقبة الحافظة", "watch")
        check(settings, "فرز الملفات في مجلدات حسب النوع", "sort_folders")
        menu("مساعدة", [("طريقة الاستخدام", self.help), ("إضافة المتصفح", self.extension_guide), ("أدوات الفيديو", self.video_tools),
                        ("التحقق من التحديثات", self.check_updates),
                        None, ("حول البرنامج", self.about)])

        for keys, command in (("<Control-n>", self.add), ("<Control-f>", self.find), ("<F3>", self.find_next),
                              ("<F1>", self.help), ("<Delete>", self.remove), ("<Return>", self.open_file)):
            (self.tree if keys in ("<Delete>", "<Return>") else self).bind(keys, lambda e, c=command: c())

    def set_limit(self):
        self.cfg["limit"] = self.limit_var.get()
        self.apply()
        self.store()

    def set_toolbar(self):
        self.cfg["small"] = self.small_var.get()
        for button, symbol, text in self.buttons:
            button.config(text=symbol if self.cfg["small"] else f"{symbol}\n{T(text)}")
        self.reflow()
        self.store()

    def sort_by(self, key, toggle=True):
        self.sort_reverse = not self.sort_reverse if toggle and key == self.sort_key else False
        self.sort_key = key
        self.sort_var.set(key)
        self.filter()

    def ordered(self):
        keys = {"added": lambda t: t.added, "name": lambda t: t.name.lower(), "size": lambda t: t.size,
                "status": lambda t: t.status, "progress": lambda t: t.done / t.size if t.size else 0,
                "speed": lambda t: getattr(t, "speed", 0)}
        return sorted(self.tasks.values(), key=keys[self.sort_key], reverse=self.sort_reverse)

    def find(self):
        text = simpledialog.askstring(T("بحث"), T("اسم الملف:"), parent=self)
        if text:
            self.query = text.lower()
            self.find_next()

    def find_next(self):
        if not self.query:
            return self.find()
        rows = self.tree.get_children()
        current = self.tree.selection()
        start = rows.index(current[0]) + 1 if current and current[0] in rows else 0
        for row in rows[start:] + rows[:start]:
            if self.query in self.tasks[row].name.lower():
                self.tree.selection_set(row)
                self.tree.see(row)
                return

    def ask_web(self, title, prompt):
        url = simpledialog.askstring(T(title), T(prompt), parent=self)
        url = (url or "").strip()
        return url if url.lower().startswith(("http://", "https://")) else ""

    def add_batch(self):
        url = self.ask_web("إضافة تحميل جماعي", "رابط فيه نطاق مثل file[01-20].zip")
        if url:
            urls = expand(url)
            if messagebox.askyesno(T("إضافة تحميل جماعي"), f"{T('عدد الروابط')}: {len(urls)}"):
                for u in urls:
                    self.new_task(u)

    def background(self, work, done):
        """ينفذ work في خيط جانبي ثم done في خيط الواجهة."""
        def run():
            try:
                result = work()
                self.events.put(lambda: done(result))
            except Exception as e:
                message = str(e)
                self.events.put(lambda: messagebox.showerror(T("خطأ"), message))

        threading.Thread(target=run, daemon=True).start()

    def grab(self):
        url = self.ask_web("التقاط روابط من صفحة", "رابط الصفحة:")
        if not url:
            return

        def work():
            with request(url) as r:
                charset = r.headers.get_content_charset() or "utf-8"
                return page_links(r.read(5_000_000).decode(charset, "ignore"), r.url)

        self.background(work, self.pick_links)

    def pick_links(self, links):
        if not links:
            return messagebox.showinfo(T("التقاط روابط من صفحة"), T("لم يُعثر على ملفات"))
        win = tk.Toplevel(self)
        win.title(T("التقاط روابط من صفحة"))
        box = tk.Listbox(win, selectmode="extended", width=90, height=18)
        box.insert("end", *links)
        box.pack(fill="both", expand=True, padx=8, pady=8)

        def download():
            for i in box.curselection():
                self.new_task(links[i])
            win.destroy()

        ttk.Button(win, text=T("تحميل المحدد"), command=download).pack(side="right", padx=8, pady=8)
        ttk.Button(win, text=T("تحديد الكل"),
                  command=lambda: box.selection_set(0, "end")).pack(side="right", pady=8)

    def watch_clipboard(self):
        if not self.cfg["watch"]:
            return
        try:
            text = self.clipboard_get().strip()
        except tk.TclError:
            return
        if text != self.last_clip:
            self.last_clip = text
            if (text.startswith("magnet:?") and torrent.magnet_hash(text)
                    or re.fullmatch(r"https?://\S+", text) and category(urlsplit(text).path) != "أخرى"):
                if self.new_task(text):
                    self.notify()

    def shutdown_now(self):
        self.shutdown.set(False)
        if os.name != "nt":
            return
        subprocess.Popen(["shutdown", "/s", "/t", "60"])
        win = tk.Toplevel(self)
        win.attributes("-topmost", True)
        tk.Label(win, text=T("سيتوقف الجهاز خلال 60 ثانية"), padx=30, pady=15).pack()
        ttk.Button(win, text=T("إلغاء إيقاف التشغيل"),
                  command=lambda: (subprocess.Popen(["shutdown", "/a"]), win.destroy())).pack(pady=10)

    def help(self):
        messagebox.showinfo(T("طريقة الاستخدام"), HELP[LANG])

    def check_updates(self):
        def latest(url):
            with request(url) as r:
                return json.load(r)

        def work():
            lines, asset = [], None
            if UPDATE_REPO:
                release = latest(f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest")
                tag = release["tag_name"]
                if numbers(tag) > numbers(VERSION):
                    asset = next((a for a in release.get("assets", []) if a["name"] == "PowerfulDownload.exe"), None)
                state = T("يتوفر إصدار أحدث" if numbers(tag) > numbers(VERSION) else "محدّث")
                lines.append(f"Powerful Download {VERSION}: {state} ({tag})")
            else:
                lines.append(f"Powerful Download {VERSION}: {T('لم يُنشر على GitHub بعد')}")
            try:
                current, fresh = engine.update()
            except ImportError:
                lines.append(f"yt-dlp: {T('غير مثبت')}")
            else:
                if fresh:
                    lines.append(f"yt-dlp {current}: {T('تم تنزيل التحديث. أغلق البرنامج من «خروج» ثم افتحه.')}")
                else:
                    lines.append(f"yt-dlp: {T('محدّث')} ({current})")
            return "\n\n".join(lines), asset

        def show(result):
            text, asset = result
            title = T("التحقق من التحديثات")
            if not (asset and os.name == "nt" and getattr(sys, "frozen", False)):
                messagebox.showinfo(title, text)
            elif messagebox.askyesno(title, text + "\n\n" + T("تحديث الآن؟ سيُغلق البرنامج لبدء التثبيت.")):
                self.update_now(asset)

        self.background(work, show)


class App(Installer, Tools, Guide, Panels, Dialogs, Extras, tk.Tk):
    version = VERSION
    LABELS = {"queued": "في الانتظار", "downloading": "جارٍ التحميل",
              "paused": "متوقف", "done": "اكتمل", "error": "خطأ"}

    def __init__(self):
        super().__init__()
        self.panels, self.check_vars, self.human = {}, {}, human
        self.logo_data, self.mini_logo, self.asking = LOGOS[26], None, None
        self.title(T("Powerful Download - مدير التحميل"))
        self.scale = max(1.0, float(self.winfo_fpixels("1i")) / 96)
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        width, height = min(self.px(880), int(screen_w * 0.78)), min(self.px(500), int(screen_h * 0.72))
        self.geometry(f"{width}x{height}+{(screen_w - width) // 2}+{max(0, (screen_h - height) // 2 - 20)}")
        self.minsize(min(self.px(640), screen_w), min(self.px(440), screen_h - 80))
        self.icon = tk.PhotoImage(data=ICON)
        self.iconphoto(True, self.icon)
        self.cfg = {"folder": os.path.join(os.path.expanduser("~"), "Downloads"),
                    "connections": 8, "active": 3, "limit": 0, "start": "", "stop": "", "dark": False, "lang": LANG, "autostart": True, "engine_update": True}
        try:
            with open(CONFIG, encoding="utf-8") as f:
                self.cfg.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.init_extras()
        self.apply()
        self.minute = ""
        self.style()
        self.build()
        self.tasks = {}
        try:
            with open(STATE, encoding="utf-8") as f:
                for d in json.load(f):
                    t = Task(**d)
                    if t.status == "downloading":
                        t.status = "queued"
                    self.tasks[t.id] = t
        except FileNotFoundError:
            pass
        except Exception as e:
            messagebox.showwarning(T("تنبيه"), f"{T('تعذرت قراءة القائمة')}: {e}")
        self.server, self.restart, self.closing = None, False, False
        try:
            self.server = Server(("127.0.0.1", PORT), Receiver)
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        except OSError:
            messagebox.showwarning(T("تنبيه"), T("تعذر استقبال روابط المتصفح. هل البرنامج مفتوح مرتين؟"))
        self.protocol("WM_DELETE_WINDOW", self.withdraw)
        # شريط العنوان الداكن للنافذة الرئيسية يُطبّق بعد ظهورها
        self.bind("<Map>", lambda e: e.widget is self and self.after(100, lambda: self.title_bar(self)), add="+")
        self.autostart()
        self.after(5000, self.auto_engine)
        if "--hidden" in sys.argv:
            self.withdraw()
        elif "--installed" in sys.argv:  # أول تشغيل بعد التثبيت: الدليل دائماً
            self.after(1200, self.prepare_tools, self.show_guide)
        elif needs_install() and self.cfg.get("install_skipped") != VERSION:
            self.withdraw()  # نافذة التثبيت أولاً، قبل فتح البرنامج
            self.after(200, self.offer_install, self.skip_install)
        else:
            self.after(1200, self.prepare_tools, self.first_guide)
        self.tick()

    def skip_install(self):
        self.cfg["install_skipped"] = VERSION
        self.store()
        self.show()
        self.after(600, self.prepare_tools, self.first_guide)

    def auto_engine(self):
        """يحدّث أداة الفيديو بصمت عند التشغيل ثم مرة كل يوم."""
        def work():
            try:
                engine.update()
            except Exception:
                pass  # بلا اتصال أو تعذر التنزيل: تبقى النسخة الحالية

        if self.cfg["engine_update"]:
            threading.Thread(target=work, daemon=True).start()
        self.after(24 * 3600 * 1000, self.auto_engine)

    def first_guide(self):
        """دليل الإضافة مرة واحدة بعد كل تثبيت أو إصدار جديد."""
        if self.cfg.get("guide_version") != VERSION:
            self.show_guide()

    def show_guide(self):
        self.cfg["guide_version"] = VERSION
        self.store()
        self.extension_guide()

    def px(self, value):
        return int(value * self.scale)

    def reflow(self, width=None):
        """يرتب أزرار الشريط بحجم الخط المختار نفسه، مهما كانت اللغة."""
        self.update_idletasks()
        width = width or self.toolbar.winfo_width()
        measure = tkfont.nametofont("TkDefaultFont").measure
        size = max(8, self.cfg["font"])
        style, points = ("Compact.Tool.TButton", max(8, size - 1)) if self.cfg["small"] else ("Tool.TButton", size)
        logo, count = self.logo_image.width() + 16, len(self.buttons)
        for split in (False, True):
            labels = [T(text).replace(" ", "\n", 1) if split else T(text) for _, _, text in self.buttons]
            cells = [max(self.px(34), max(measure(line) for line in label.split("\n")) * points // size + self.px(14))
                     for label in labels]
            if sum(cells) <= width - logo:
                break
        show_logo = sum(cells) <= width - logo or width >= self.px(760)
        if show_logo:
            self.logo.pack(side="right", padx=8)
            width -= logo
        else:
            self.logo.pack_forget()
        per = count  # أزرار كل سطر
        while per > 1 and sum(max(cells[column::per]) for column in range(per)) > width:
            per -= 1
        for i, (button, symbol, _) in enumerate(self.buttons):
            button.config(text=f"{symbol}\n{labels[i]}", style=style)
            row, column = divmod(i, per)
            button.grid(row=row, column=column, padx=1, pady=2, sticky="nsew")

    def fit_columns(self, width):
        """يوزع الأعمدة على عرض القائمة، ويخفي الأقل أهمية إذا ضاقت."""
        width = int(width)
        if width < 50 or width == self.columns_width:
            return
        self.columns_width = width
        measure = tkfont.nametofont("TkDefaultFont").measure
        pad = self.px(18)
        samples = {"name": "", "size": "999.9 MB", "status": bar(1), "speed": "99.9 MB/s",
                   "eta": "0:00:00", "added": "2026-12-26 00:00"}
        titles = {"name": "الملف", "size": "الحجم", "speed": "السرعة",
                  "eta": "الوقت المتبقي", "status": "الحالة", "added": "تاريخ الإضافة"}
        need = {k: max(measure(v), measure(T(titles[k]))) + pad for k, v in samples.items()}
        need["name"] = self.px(190)
        shown = list(samples)
        for optional in ("eta", "speed"):  # تاريخ التحميل يبقى ظاهراً
            if sum(need[k] for k in shown) > width:
                shown.remove(optional)
        extra = max(0, width - sum(need[k] for k in shown) - 4)
        need["name"] += extra * 8 // 10
        need["status"] += extra * 2 // 10
        self.shown_columns, self.grid_state = shown, None
        self.tree.configure(displaycolumns=shown)
        for key in shown:
            self.tree.column(key, width=need[key], minwidth=min(need[key], self.px(65)), stretch=False)

    def fit_progress(self):
        measure = tkfont.nametofont("TkDefaultFont").measure
        need = max(measure(bar(1)), measure(T("جارٍ جلب معلومات الفيديو…"))) + self.px(24)
        width = max(need, int(self.tree.column("status", "width")))
        self.tree.column("status", width=width, minwidth=need)

    def grid_lines(self):
        tree = self.tree
        width, height = tree.winfo_width(), tree.winfo_height()
        top = self.heading_bottom()
        if not top or width < 2:
            return
        row = self.row_height
        widths = [int(tree.column(c, "width")) for c in self.shown_columns]
        offset = int(float(tree.xview()[0]) * sum(widths))
        color = "#4a5059" if self.cfg["dark"] else "#d1d5db"
        state = (width, height, top, row, offset, color, tuple(widths))
        if state == self.grid_state:
            return
        self.grid_state = state
        xs, ys = line_positions(widths, offset, width, top, height, row)
        places = [{"x": x, "y": top, "width": 1, "height": height - top} for x in xs]
        places += [{"x": 0, "y": y, "width": width, "height": 1} for y in ys]
        while len(self.lines) < len(places):
            self.lines.append(tk.Frame(tree, borderwidth=0))
        for line, where in zip(self.lines, places):
            line.configure(bg=color)
            line.place(**where)
        for line in self.lines[len(places):]:
            line.place_forget()

    def heading_bottom(self):
        """أول سطر بكسل تحت عناوين الأعمدة."""
        inside = False
        for y in range(0, self.px(90)):
            heading = self.tree.identify_region(5, y) in ("heading", "separator")
            if inside and not heading:
                return y
            inside = inside or heading
        return 0

    def apply(self):
        global CONNECTIONS, MAX_ACTIVE, SORT_FOLDERS
        SORT_FOLDERS = self.cfg["sort_folders"]
        set_network(self.cfg)
        CONNECTIONS, MAX_ACTIVE = self.cfg["connections"], self.cfg["active"]
        limiter.rate = self.cfg["limit"] * 1024

    def title_bar(self, win):
        """شريط عنوان داكن في ويندوز 10 و11."""
        try:
            import ctypes
            win.update_idletasks()
            handle = ctypes.windll.user32.GetParent(win.winfo_id())
            value = ctypes.c_int(1 if self.cfg["dark"] else 0)
            for attribute in (20, 19):  # 19 لإصدارات ويندوز 10 الأقدم
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, attribute, ctypes.byref(value), 4) == 0:
                    break
            # يعيد ويندوز 10 رسم الشريط فوراً (WM_NCACTIVATE)
            active = ctypes.windll.user32.GetForegroundWindow() == handle
            for state in (not active, active):
                ctypes.windll.user32.SendMessageW(handle, 0x86, int(state), 0)
        except (AttributeError, OSError, tk.TclError):
            pass

    def style(self):
        dark = self.cfg["dark"]
        back, field, text, head = (("#202327", "#2a2e34", "#e6e8eb", "#3c4149") if dark
                                   else ("#f3f4f6", "white", "#111827", "#e2e5e9"))
        self.configure(bg=back)
        for option, color in (("background", field), ("foreground", text), ("activeBackground", "#56606e"),
                              ("activeForeground", "white"), ("selectColor", text), ("disabledForeground", "#8b9096")):
            self.option_add(f"*Menu.{option}", color)
        s = ttk.Style(self)
        s.theme_use("clam")
        font = self.apply_fonts()
        size = font[1]
        s.configure(".", font=font, background=back, foreground=text)
        s.configure("TNotebook.Tab", background=head, foreground=text, padding=(10, 4))
        s.map("TNotebook.Tab", background=[("selected", field)])
        for widget in ("TCombobox", "TSpinbox"):
            s.configure(widget, fieldbackground=field, background=head, foreground=text, arrowcolor=text)
            s.map(widget, fieldbackground=[("readonly", field)], foreground=[("readonly", text)])
        for widget in ("TCheckbutton", "TRadiobutton"):
            s.configure(widget, indicatorbackground=field, indicatorforeground=text)
            s.map(widget, background=[("active", back)])
        s.configure("TEntry", fieldbackground=field, foreground=text)
        # حدود هادئة بدل الحدود البيضاء الافتراضية
        line = "#4a5059" if dark else "#c9cdd2"
        s.configure(".", bordercolor=line, lightcolor=back, darkcolor=back, focuscolor="#8a94a3")
        for widget in ("TEntry", "TCombobox", "TSpinbox"):
            s.configure(widget, bordercolor=line, lightcolor=field, darkcolor=field, arrowcolor=text)
            s.map(widget, bordercolor=[("focus", "#8a94a3")], lightcolor=[("focus", field)])
        for widget in ("TButton", "TNotebook.Tab", "Treeview.Heading", "TScrollbar"):
            s.configure(widget, bordercolor=line, lightcolor=head, darkcolor=head)
        s.map("TEntry", fieldbackground=[("readonly", field)], foreground=[("readonly", text)])
        # لون المرور فوق الأزرار، حتى لا تتحول إلى أبيض ويختفي نصها
        hover = "#56606e" if dark else "#d3d7dc"
        s.configure("TButton", background=head, foreground=text)
        s.map("TButton", background=[("disabled", back), ("pressed", "#4a5563"), ("active", hover)],
              foreground=[("disabled", "#8b9096"), ("pressed", "white"), ("active", "white" if dark else text)])
        for edge in ("lightcolor", "darkcolor"):
            s.map("TButton", **{edge: [("pressed", "#4a5563"), ("active", hover)]})
        for widget in ("TCombobox", "TSpinbox"):
            s.map(widget, background=[("active", hover)])
        s.configure("TScrollbar", background=head, troughcolor=field, arrowcolor=text)
        s.map("TScrollbar", background=[("active", hover)])
        s.map("TNotebook.Tab", background=[("selected", field), ("active", hover)])
        # قائمة الاختيار المنسدلة
        for option, color in (("background", field), ("foreground", text),
                              ("selectBackground", "#56606e"), ("selectForeground", "white")):
            self.option_add(f"*TCombobox*Listbox.{option}", color)
        s.configure("Tool.TButton", background="#3c4149", foreground="white",
                    padding=(4, 6), borderwidth=0, anchor="center", justify="center")
        # أيقونات الشريط: لون واضح عند المرور وعند النقر
        shades = [("pressed", "#4a535f"), ("active", "#66717f")]
        s.configure("Tool.TButton", bordercolor="#3c4149", lightcolor="#3c4149", darkcolor="#3c4149")
        s.map("Tool.TButton", background=shades, lightcolor=shades, darkcolor=shades,
              foreground=[("disabled", "#8b9096"), ("pressed", "white"), ("active", "white")])
        s.configure("Tool.TButton", width=0, font=font)
        compact = max(8, size - 1)
        s.configure("Compact.Tool.TButton", padding=(2, 4), font=(font[0], compact, font[2]))
        s.configure("Tiny.Tool.TButton", padding=(1, 3), font=(font[0], 8, "normal"))
        coral = [("pressed", "#a84439"), ("active", "#dd6a5f")]
        for mini in ("Mini.TButton", "Mini.Accent.TButton"):  # أزرار النوافذ الصغيرة
            s.configure(mini, padding=(8, 2), font=(font[0], compact), width=-9)
        s.configure("Accent.TButton", background="#c4564b", foreground="white",
                    bordercolor="#c4564b", lightcolor="#c4564b", darkcolor="#c4564b")
        s.map("Accent.TButton", background=[("disabled", head)] + coral, lightcolor=coral, darkcolor=coral,
              foreground=[("disabled", "#8b9096"), ("pressed", "white"), ("active", "white")])
        s.configure("App.Horizontal.TProgressbar", background="#5cc48d",
                    troughcolor="#17191c" if dark else "#e1e4e8", bordercolor="#4a5059" if dark else "#c9cdd2",
                    lightcolor="#5cc48d", darkcolor="#5cc48d")
        self.after_idle(self.title_bar, self)
        self.row_height = tkfont.nametofont("TkDefaultFont").metrics("linespace") + self.px(12)
        s.configure("Treeview", rowheight=self.row_height, font=font, background=field, fieldbackground=field, foreground=text)
        s.map("Treeview", background=[("selected", "#1c74d0")], foreground=[("selected", "white")])
        s.configure("Treeview.Heading", background=head, foreground=text, font=(font[0], size, "bold"))
        s.map("Treeview.Heading", background=[("active", hover)])
        s.configure("Small.Treeview", rowheight=self.row_height - self.px(8))
        if "tree" in self.__dict__:
            self.color_rows()
            self.fit_progress()
            self.columns_width = 0
            self.fit_columns(self.tree.winfo_width())

    def build(self):
        self.menubar = tk.Frame(self, bg="#2f333a")
        self.menubar.pack(fill="x")
        self.toolbar = tk.Frame(self, bg="#3c4149")
        self.toolbar.pack(fill="x")
        height = 60 if self.scale >= 1.45 else 50 if self.scale >= 1.2 else 40
        self.logo_image = tk.PhotoImage(data=LOGOS[height])
        self.logo = tk.Label(self.toolbar, image=self.logo_image, bg="#3c4149", borderwidth=0)
        self.logo.pack(side="right", padx=8)
        bar_ = tk.Frame(self.toolbar, bg="#3c4149")
        bar_.pack(side="left")
        tk.Frame(self, bg="#e0655a", height=max(2, self.px(2))).pack(fill="x")
        self.buttons = []
        for symbol, text, cmd in (
                ("➕", "إضافة رابط", self.add), ("🎬", "إضافة فيديو", self.add_video), ("▶", "استئناف", self.resume),
                ("⏸", "إيقاف", self.pause), ("⏹", "إيقاف الكل", self.pause_all),
                ("⏩", "بدء الكل", self.start_all), ("✖", "حذف", self.remove),
                ("✔", "حذف المكتمل", self.clear_done), ("⚙", "الخيارات", self.options),
                ("⏰", "الجدولة", self.schedule)):
            button = ttk.Button(bar_, text=symbol if self.cfg["small"] else f"{symbol}\n{T(text)}",
                                style="Tool.TButton", command=cmd)
            self.buttons.append((button, symbol, text))
        self.reflow(self.px(1100))
        self.toolbar.bind("<Configure>", lambda e: self.reflow(e.width))

        # شريط الحالة يُحجز أولاً حتى لا يختفي عند التصغير
        status = ttk.Frame(self, padding=4)
        status.pack(side="bottom", fill="x")
        mark = "\u200f" if RTL else ""

        def part(text):
            label = ttk.Label(status, text=text)
            label.pack(side=SIDE, padx=3)
            return label

        part(T("الملفات") + ":" + mark)
        self.count_label = part("0")
        part("|")
        part(T("السرعة الكلية") + ":" + mark)
        self.speed_label = part("")

        body = ttk.Frame(self, padding=6)
        body.pack(fill="both", expand=True)
        self.side = ttk.Treeview(body, show="tree", selectmode="browse")
        self.side.column("#0", width=self.px(140))
        for name in ["الكل", *CATEGORIES, "أخرى", "غير مكتمل", "مكتمل"]:
            self.side.insert("", "end", iid=name, text=T(name))
        self.side.selection_set("الكل")
        self.side.pack(side=SIDE, fill="y", padx=PAD)
        self.side.bind("<<TreeviewSelect>>", lambda e: self.filter())

        cols = {"name": ("الملف", 220), "size": ("الحجم", 80), "status": ("الحالة", 160),
                "speed": ("السرعة", 80), "eta": ("الوقت المتبقي", 95), "added": ("تاريخ الإضافة", 125)}
        self.tree = ttk.Treeview(body, columns=list(cols), show="headings")
        for key, (text, width) in cols.items():
            self.tree.heading(key, text=T(text), command=lambda k=key: self.sort_by("status" if k == "eta" else k))
            self.tree.column(key, width=self.px(width), minwidth=self.px(65), anchor="center")
        self.fit_progress()
        scroll = ttk.Scrollbar(body, orient="horizontal", command=self.tree.xview)
        scroll.pack(side="bottom", fill="x")

        self.lines, self.grid_state = [], None

        def redraw(event=None):
            self.after_idle(self.grid_lines)

        for event in ("<Configure>", "<B1-Motion>", "<ButtonRelease-1>"):
            self.tree.bind(event, redraw, add="+")

        def autoscroll(first, last):
            redraw()
            scroll.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                scroll.pack_forget()
            elif not scroll.winfo_manager():
                scroll.pack(side="bottom", fill="x", before=self.tree)

        self.shown_columns, self.columns_width = list(cols), 0
        self.tree.bind("<Configure>", lambda e: self.fit_columns(e.width), add="+")
        self.tree.configure(xscrollcommand=autoscroll)
        self.tree.pack(fill="both", expand=True)
        self.color_rows()
        self.tree.bind("<Double-1>", lambda e: self.open_file())
        self.tree.bind("<Button-3>", self.context_menu)
        self.tree.bind("<Button-1>", lambda e: self.close_drops(), add="+")
        self.bind("<Escape>", lambda e: self.close_drops(), add="+")
        self.build_menus()

    def store(self):
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(self.cfg, f, ensure_ascii=False)

    def set_lang(self, code):
        if code != LANG:
            self.apply_language(code)

    def apply_language(self, code):
        if messagebox.askokcancel(T("اللغة"), T("سيُعاد تشغيل البرنامج لتطبيق اللغة")):
            self.cfg["lang"] = code
            self.store()
            self.restart = True
            self.close()
        else:
            self.cfg["lang"] = LANG
            self.store()

    def color_rows(self):
        done = "#ffffff" if self.cfg["dark"] else "#000000"
        for tag, color in (("done", done), ("error", "#b91c1c"), ("paused", "#b45309")):
            self.tree.tag_configure(tag, foreground=color)
        self.tree.tag_configure("bar", foreground=self.bar_color())

    def green_progress(self, t, running):
        """شريط التقدم وحده بالأخضر. تلوين خلية واحدة يحتاج Tk 9."""
        try:
            self.tree.tk.call(str(self.tree), "tag", "cell", "add" if running else "remove",
                              "bar", ((t.id, "status"),))
        except tk.TclError:  # Tk أقدم: يُلوَّن السطر كله أثناء التحميل
            if running:
                self.tree.tag_configure("downloading", foreground=self.bar_color())

    def bar_color(self):
        return "#5cc48d" if self.cfg["dark"] else "#15803d"

    def toggle_dark(self):
        self.cfg["dark"] = not self.cfg["dark"]
        self.style()
        self.store()
        self.build_menus()

    def toggle_side(self):
        if self.side.winfo_ismapped():
            self.side.pack_forget()
        else:
            self.side.pack(side=SIDE, fill="y", padx=PAD, before=self.tree)

    def autostart(self):
        if os.name != "nt" or not getattr(sys, "frozen", False):
            return
        import winreg
        key = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
            if self.cfg["autostart"]:
                winreg.SetValueEx(k, "Sahab", 0, winreg.REG_SZ, f'"{installed_target() or sys.executable}" --hidden')
            else:
                try:
                    winreg.DeleteValue(k, "Sahab")
                except FileNotFoundError:
                    pass

    def toggle_autostart(self):
        self.cfg["autostart"] = not self.cfg["autostart"]
        self.store()
        self.autostart()
        state = "ON" if self.cfg["autostart"] else "OFF"
        messagebox.showinfo(T("التشغيل مع Windows"), f"{T('التشغيل مع Windows')}: {state}")

    def show(self):
        self.deiconify()
        self.attributes("-topmost", True)  # وإلا قد تظهر خلف النوافذ الأخرى
        self.lift()
        self.focus_force()
        self.after(300, lambda: self.attributes("-topmost", False))

    def report_callback_exception(self, *error):
        """البرنامج بلا نافذة أوامر، فنكتب الأخطاء في ملف."""
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S\n"))
            traceback.print_exception(*error, file=f)

    def notify(self):
        note = tk.Toplevel(self)
        note.overrideredirect(True)
        note.attributes("-topmost", True)
        text = T("✓ تمت إضافة التحميل إلى Powerful Download")
        label = tk.Label(note, text=text, bg="#4a5563", fg="white", font=(self.cfg["family"], 11), padx=20, pady=14)
        label.pack()
        label.bind("<Button-1>", lambda e: (note.destroy(), self.show()))
        note.update_idletasks()
        x = note.winfo_screenwidth() - note.winfo_reqwidth() - 20
        y = note.winfo_screenheight() - note.winfo_reqheight() - 70
        note.geometry(f"+{x}+{y}")
        note.after(4000, note.destroy)

    def reveal(self, path):
        if os.path.exists(path):
            subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')

    def offer_download(self, url):
        """نافذة معلومات الملف قبل تحميله، مثل IDM."""
        if not self.cfg["ask_info"] or VIDEO_PAGES.match(url) or torrent.is_torrent(url):
            self.new_task(url)
            return
        known = any(t.url == url and t.kind == "file" for t in self.tasks.values())
        if known and self.cfg["duplicate"] == "skip":
            return
        win, body = self.popup_window(T("معلومات ملف التحميل"))
        back = self.palette()[0]
        guess = os.path.basename(unquote(urlsplit(url).path)) or "download"
        name, folder, kind, desc = tk.StringVar(), tk.StringVar(), tk.StringVar(), tk.StringVar()
        size, keep = tk.StringVar(value="؟"), tk.BooleanVar(value=False)
        kinds = [*CATEGORIES, "أخرى"]
        link = ttk.Entry(body, width=44)
        link.insert(0, url)
        link.config(state="readonly")
        box = ttk.Combobox(body, textvariable=kind, state="readonly", width=18, values=[T(k) for k in kinds])

        def chosen():
            return kinds[max(box.current(), 0)]

        def placed(event=None):
            probe = Task("", self.cfg["folder"])
            probe.sort_folder(chosen())
            folder.set(probe.folder)

        def named(value):
            name.set(value)
            box.current(kinds.index(category(value)))
            placed()

        named(guess)
        box.bind("<<ComboboxSelected>>", placed)
        place = tk.Frame(body, bg=back)
        ttk.Entry(place, textvariable=folder, width=34).pack(side="right")
        ttk.Button(place, text="…", width=3, command=lambda: folder.set(
            filedialog.askdirectory(initialdir=folder.get(), parent=win) or folder.get())).pack(side="right", padx=4)
        rows = (("الرابط", link), ("الفئة", box), ("الحفظ باسم", ttk.Entry(body, textvariable=name, width=44)),
                ("مجلد الحفظ", place), ("الوصف", ttk.Entry(body, textvariable=desc, width=44)),
                ("الحجم", ttk.Label(body, textvariable=size)))
        for row, (text, widget) in enumerate(rows):
            ttk.Label(body, text=T(text)).grid(row=row, column=1, sticky="e", pady=2, padx=(8, 0))
            widget.grid(row=row, column=0, sticky="e", pady=2)
        ttk.Checkbutton(body, text=T("تذكر هذا المجلد لهذه الفئة"), variable=keep).grid(
            row=len(rows), column=0, sticky="e")
        warn = self.warning(body, len(rows) + 1)

        def check(*_):
            warn(self.downloaded(url=url, path=os.path.join(folder.get(), name.get())), known)

        name.trace_add("write", check)
        folder.trace_add("write", check)
        check()

        def start(later):
            target = folder.get().strip() or self.cfg["folder"]
            try:
                os.makedirs(target, exist_ok=True)
            except OSError as e:
                messagebox.showerror(T("خطأ"), str(e), parent=win)
                return
            if keep.get():
                self.cfg["folders"] = {**self.cfg["folders"], chosen(): target}
                self.apply()
                self.store()
            wanted = name.get().strip()
            self.new_task(url, force=True, later=later, folder=target, fixed=True, wanted=wanted,
                          name=wanted, desc=desc.get().strip())
            win.destroy()

        row = tk.Frame(body, bg=back)
        row.grid(row=len(rows) + 2, column=0, columnspan=2, pady=(6, 0))
        for text, command, style in (("بدء التحميل", lambda: start(False), "Mini.Accent.TButton"),
                                     ("التحميل لاحقاً", lambda: start(True), "Mini.TButton"),
                                     ("إلغاء", win.destroy, "Mini.TButton")):
            ttk.Button(row, text=T(text), command=command, style=style).pack(side="right", padx=5)

        def work():  # الاسم الحقيقي والحجم من الخادم
            try:
                with request(url, {"Range": "bytes=0-0"}, timeout=10) as r:
                    total = re.search(r"/(\d+)$", r.headers.get("Content-Range", ""))
                    length = int(total[1]) if total else int(r.headers.get("Content-Length", 0))
                    real = r.headers.get_filename() or unquote(urlsplit(r.url).path)
                return os.path.basename(real.replace("\\", "/")), length
            except Exception:
                return "", 0

        def done(result):
            real, length = result
            if not win.winfo_exists():
                return
            if real and name.get() == guess:  # لم يعدله المستخدم
                named(real)
            if length:
                size.set(self.human(length))

        self.background(work, done)

    def downloaded(self, url="", video_id="", path=""):
        """مسار تحميل سابق لنفس الملف إن وجد على القرص."""
        if path and os.path.isfile(path):
            return path
        for t in self.tasks.values():
            same = (url and t.url == url) or (video_id and f"[{video_id}]" in t.name)
            if same and t.status == "done" and os.path.isfile(t.path):
                return t.path
        return ""

    def warning(self, body, at):
        """سطر تنبيه أحمر مع زر لفتح مكان الملف. يعيد دالة تحديثه."""
        back = self.palette()[0]
        line = tk.Frame(body, bg=back)
        line.grid(row=at, column=0, columnspan=2)
        label = tk.Label(line, bg=back, fg="#ff6b5e", wraplength=self.px(380))
        label.pack()
        found = [""]
        button = ttk.Button(line, text=T("فتح المجلد"), style="Mini.TButton", command=lambda: self.reveal(found[0]))

        def show(path, listed=False):
            found[0] = path
            if path:
                label.config(text=T("⚠ هذا الملف محمل سابقاً") + "\n" + path)
                button.pack(pady=2)
            else:
                label.config(text=T("هذا الرابط موجود في القائمة") if listed else "")
                button.pack_forget()

        return show

    def center(self, win):
        if not win.winfo_exists():
            return
        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        if self.state() in ("normal", "zoomed"):
            x = self.winfo_rootx() + (self.winfo_width() - w) // 2
            y = self.winfo_rooty() + (self.winfo_height() - h) // 2
        else:
            x, y = (screen_w - w) // 2, (screen_h - h) // 2
        x, y = max(0, min(x, screen_w - w)), max(0, min(y, screen_h - h - self.px(60)))
        win.geometry(f"+{x}+{y}")

    def open_with(self, path):
        if os.name == "nt" and os.path.exists(path):
            # هذا الأمر يأخذ بقية السطر كمسار، فلا توضع حوله علامات تنصيص
            subprocess.Popen(f"rundll32.exe shell32.dll,OpenAs_RunDLL {os.path.normpath(path)}")

    def drag_source(self, widget, path):
        """يجعل العنصر يُسحب منه الملف إلى سطح المكتب أو أي برنامج (نسخة منه)."""
        try:
            from tkinterdnd2 import TkinterDnD, DND_FILES, COPY
            if not getattr(self, "dnd_ready", False):
                require = getattr(TkinterDnD, "require", None) or TkinterDnD._require
                require(self)
                self.dnd_ready = True
            widget.drag_source_register(1, DND_FILES)
            widget.dnd_bind("<<DragInitCmd>>", lambda e: (COPY, DND_FILES, (os.path.normpath(path),)))
            return True
        except Exception:
            self.report_callback_exception(*sys.exc_info())
            return False

    def tip(self, widget, text):
        """تلميح صغير يظهر عند المرور فوق العنصر."""
        note = []

        def hide(event=None):
            while note:
                note.pop().destroy()

        def show(event):
            hide()
            box = tk.Toplevel(widget)
            box.overrideredirect(True)
            box.attributes("-topmost", True)
            tk.Label(box, text=text, bg="#ffffe1", fg="black", relief="solid", bd=1, padx=4).pack()
            box.geometry(f"+{event.x_root + 8}+{event.y_root + 18}")
            note.append(box)

        widget.bind("<Enter>", show)
        widget.bind("<Leave>", hide)
        widget.bind("<ButtonPress-1>", hide, add="+")

    def finished(self, t):
        if self.cfg["sound"]:
            play("sound_done")
        if not self.cfg["popup"]:
            return
        win, body = self.popup_window(T("اكتمل التنزيل"))
        back, _, text = self.palette()
        family, small = self.cfg["family"], max(8, self.cfg["font"] - 1)
        tk.Label(body, text=t.name, wraplength=self.px(330), font=(family, small, "bold"),
                 bg=back, fg=text).pack()
        tk.Label(body, text=t.path, wraplength=self.px(330), font=(family, max(8, small - 1)),
                 bg=back, fg=text).pack(pady=(2, 6))
        row = tk.Frame(body, bg=back)
        row.pack()

        def open_file():
            if os.path.exists(t.path):
                os.startfile(t.path)
            win.destroy()

        def open_folder():
            self.reveal(t.path)
            win.destroy()

        def with_app():
            self.open_with(t.path)
            win.destroy()

        for text, cmd in (("فتح الملف", open_file), ("فتح بواسطة", with_app), ("فتح المجلد", open_folder),
                          ("إغلاق", win.destroy)):
            if cmd is with_app and os.path.isdir(t.path):  # تورنت من عدة ملفات
                continue
            ttk.Button(row, text=T(text), command=cmd, style="Mini.TButton").pack(side="right", padx=5)
        if os.path.isfile(t.path):  # مربع صغير في الزاوية لسحب الملف، مثل IDM
            side = self.px(24)
            handle = tk.Canvas(body, width=side, height=side, bg="#4a5563", highlightthickness=0, cursor="hand2")
            handle.create_text(side // 2, side // 2, text="✥", fill="white", font=(family, small + 2))
            if self.drag_source(handle, t.path):
                handle.pack(anchor="w", pady=(8, 0))  # تحت الأزرار، وحده في الزاوية
                self.tip(handle, T("سحب وإفلات الملف"))
        win.update_idletasks()
        x = (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2
        y = (win.winfo_screenheight() - win.winfo_reqheight()) // 2
        win.geometry(f"+{x}+{y}")
        win.lift()
        win.focus_force()

    def context_menu(self, event):
        row = self.tree.identify_row(event.y)
        if not row:
            return
        if row not in self.tree.selection():
            self.tree.selection_set(row)
        t = self.tasks[row]
        done = t.status == "done" and os.path.isfile(t.path)
        whole = done or (t.kind == "torrent" and t.status == "done" and bool(t.name) and os.path.isdir(t.path))
        self.close_drops()
        if "popup" in self.__dict__:
            self.popup.destroy()
        menu = self.popup = tk.Menu(self, tearoff=0)  # تُعرض بقوائمنا: ويندوز يشوّه المعطّل على الداكن
        items = (("فتح الملف", self.open_file, done), ("فتح المجلد", self.open_folder, True),
                 ("فتح بواسطة", lambda: self.open_with(t.path), done), None,
                 ("نقل / إعادة تسمية", self.move_file, done), ("إعادة التحميل", self.redownload, True), None,
                 ("استئناف", self.resume, t.status in ("paused", "error")),
                 ("إيقاف", self.pause, t.status in ("queued", "downloading")), None,
                 ("نسخ الرابط", self.copy_link, True), ("حذف", self.remove, True),
                 ("حذف مع الملف", self.delete_file, whole), None,
                 ("خصائص", self.properties, True))
        for item in items:
            if item is None:
                menu.add_separator()
            else:
                text, command, enabled = item
                menu.add_command(label=T(text), command=command, state="normal" if enabled else "disabled")
        self.show_drop(menu, None, event.x_root, event.y_root)
        self.away = 0
        self.watch_drops()

    def move_file(self):
        if not self.selected() or self.selected()[0].status != "done":
            return
        t = self.selected()[0]
        extension = os.path.splitext(t.name)[1]
        path = filedialog.asksaveasfilename(initialdir=t.folder, initialfile=t.name,
                                            defaultextension=extension)
        if path and os.path.abspath(path) != os.path.abspath(t.path):
            try:
                shutil.move(t.path, path)
                t.folder, t.name = os.path.split(os.path.normpath(path))
            except OSError as e:
                messagebox.showerror(T("خطأ"), str(e))

    def delete_file(self):
        chosen = [t for t in self.selected() if t.status == "done"]
        names = "\n".join(t.name for t in chosen)
        if chosen:
            self.ask(T("حذف مع الملف"), T("حذف الملف من القرص نهائياً؟") + "\n\n" + names,
                     lambda: self.delete_chosen(chosen))

    def delete_chosen(self, chosen):
        for t in chosen:
            if t.id not in self.tasks or t.status != "done":
                continue
            try:
                if t.kind == "torrent":
                    torrent.delete_files(t)
                elif os.path.isfile(t.path):
                    os.remove(t.path)
                self.drop(t)
            except OSError as e:
                messagebox.showerror(T("خطأ"), str(e))

    def properties(self):
        if not self.selected():
            return
        t = self.selected()[0]
        lines = [(T("الملف"), t.name), (T("الحجم"), human(t.size) if t.size else "?"),
                 (T("الحالة"), T(self.LABELS[t.status])), (T("مجلد الحفظ"), t.folder),
                 (T("الرابط"), t.url), (T("تاريخ الإضافة"), t.added)]
        messagebox.showinfo(T("خصائص"), "\n\n".join(f"{k}:\n{v}" for k, v in lines))

    def about(self):
        messagebox.showinfo(T("حول البرنامج"), f"Powerful Download {VERSION}\n© 2026 Max6630705 - MIT License\nyt-dlp (Unlicense)")

    def default_video_folder(self):
        t = Task("", self.cfg["folder"])
        t.sort_folder("فيديو")
        return t.folder

    def add_video(self):
        url = simpledialog.askstring(T("إضافة فيديو"), T("رابط صفحة الفيديو:"), parent=self)
        if url and url.strip().lower().startswith(("http://", "https://")):
            self.ask_video(url.strip())

    def add_torrent(self):
        path = filedialog.askopenfilename(filetypes=[("Torrent", "*.torrent")])
        if path:
            try:
                self.new_task(torrent.keep_copy(path))
            except OSError as e:
                messagebox.showerror(T("خطأ"), str(e))

    def add_links(self, text):
        for url in re.findall(r"(?:https?://|magnet:\?)\S+", text):
            self.new_task(url)

    def add_clipboard(self):
        try:
            self.add_links(self.clipboard_get())
        except tk.TclError:
            pass

    def import_links(self):
        path = filedialog.askopenfilename(filetypes=[("Text", "*.txt")])
        if path:
            with open(path, encoding="utf-8", errors="ignore") as f:
                self.add_links(f.read())

    def export_links(self):
        path = filedialog.asksaveasfilename(defaultextension=".txt")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(t.url for t in self.tasks.values()))

    def redownload(self):
        for t in self.selected():
            self.new_task(("video " if t.kind == "video" else "") + t.url, force=True)

    def copy_link(self):
        if self.selected():
            self.clipboard_clear()
            self.clipboard_append("\n".join(t.url for t in self.selected()))

    def new_task(self, url, force=False, later=False, **extra):
        video = url.startswith("video ")
        if not video and VIDEO_PAGES.match(url):  # رابط YouTube في "إضافة رابط" وغيرها
            self.ask_video(url)
            return
        known = any(t.url == url.removeprefix("video ") and (t.kind == "video") == video
                    for t in self.tasks.values())
        if known and not force and self.cfg["duplicate"] != "add":
            if self.cfg["duplicate"] == "skip":
                return
            # لا نسأل والنافذة مخفية. السؤال يُطرح خارج دورة التحديث
            if self.state() != "withdrawn":
                self.after(10, lambda: messagebox.askyesno(
                    T("إضافة رابط"), T("هذا الرابط موجود في القائمة. أتضيفه مرة أخرى؟") + "\n\n" + url)
                    and self.new_task(url, force=True))
                return
        os.makedirs(self.cfg["folder"], exist_ok=True)
        t = Task(url, self.cfg["folder"])
        t.__dict__.update(extra)
        t.show_progress = not later
        if later:
            t.status = "paused"
        self.tasks[t.id] = t
        return True

    def add(self):
        try:
            clip = self.clipboard_get().strip()
        except tk.TclError:
            clip = ""
        web = ("http://", "https://", "magnet:?")
        url = simpledialog.askstring(T("إضافة رابط"), T("رابط الملف:"), parent=self,
                                     initialvalue=clip if clip.lower().startswith(web) else "")
        if url and url.strip().lower().startswith(web):
            self.offer_download(url.strip())
        elif url:
            messagebox.showerror(T("خطأ"), T("الرابط يجب أن يبدأ بـ http أو https أو magnet"))

    def selected(self):
        visible = self.tree.get_children()
        return [self.tasks[i] for i in self.tree.selection() if i in visible]

    def queue_tasks(self, tasks):
        for t in tasks:
            if t.status in ("paused", "error") and not t.busy():
                t.status = "queued"

    def resume(self):
        self.queue_tasks(self.selected())

    def start_all(self):
        self.queue_tasks(self.tasks.values())

    def pause(self):
        for t in self.selected():
            t.pause()

    def pause_all(self):
        for t in self.tasks.values():
            t.pause()

    def drop(self, t):
        del self.tasks[t.id]
        if self.tree.exists(t.id):
            self.tree.delete(t.id)

    def remove(self):
        chosen = self.selected()
        if not chosen:
            return
        if not self.cfg["confirm_delete"]:
            self.remove_chosen(chosen)  # من القائمة فقط، ولا نحذف ملفاً دون سؤال
            return
        win, body = self.popup_window(T("تأكيد الحذف"))
        back, _, text = self.palette()
        names = "\n".join(t.name or t.url for t in chosen[:5]) + ("\n…" if len(chosen) > 5 else "")
        tk.Label(body, text=T("حذف المحدد من القائمة؟"), bg=back, fg=text).pack()
        tk.Label(body, text=names, bg=back, fg=text, wraplength=self.px(360)).pack(pady=4)
        disk, never = tk.BooleanVar(value=False), tk.BooleanVar(value=False)
        side = "e" if RTL else "w"
        ttk.Checkbutton(body, text=T("حذف الملفات من القرص أيضاً"), variable=disk).pack(anchor=side)
        ttk.Checkbutton(body, text=T("عدم إظهار هذه النافذة ثانية"), variable=never).pack(anchor=side)

        def yes():
            if never.get():
                self.cfg["confirm_delete"] = False
                if "confirm_delete" in self.check_vars:
                    self.check_vars["confirm_delete"].set(False)
                self.store()
            from_disk = disk.get()
            win.destroy()
            self.remove_chosen(chosen, from_disk)

        row = tk.Frame(body, bg=back)
        row.pack(pady=(8, 0))
        ttk.Button(row, text=T("نعم"), command=yes, style="Mini.Accent.TButton").pack(side="right", padx=5)
        ttk.Button(row, text=T("لا"), command=win.destroy, style="Mini.TButton").pack(side="right", padx=5)

    def remove_chosen(self, chosen, disk=False):
        for t in chosen:
            if t.id not in self.tasks:
                continue
            t.pause()
            if t.busy():
                t.thread.join(2)
            if t.busy():
                continue
            if t.status != "done" and t.kind == "file" and t.parts and os.path.exists(t.temp):
                os.remove(t.temp)
            if t.kind == "torrent" and (t.status != "done" or disk):
                try:
                    self.delete_torrent(t)
                except OSError as e:
                    messagebox.showerror(T("خطأ"), str(e))
                    continue
            elif disk and t.status == "done" and os.path.isfile(t.path):
                try:
                    os.remove(t.path)
                except OSError as e:
                    messagebox.showerror(T("خطأ"), str(e))
                    continue
            self.drop(t)

    def delete_torrent(self, t):
        if not any(o is not t and (o.folder, o.name) == (t.folder, t.name) for o in self.tasks.values()):
            torrent.delete_files(t, partial=t.status != "done")

    def clear_done(self):
        for t in [t for t in self.tasks.values() if t.status == "done"]:
            self.drop(t)

    def open_file(self):
        for t in self.selected()[:1]:
            if t.status != "done":
                self.open_progress(t)
            elif os.path.exists(t.path):
                os.startfile(t.path)

    def open_folder(self):
        chosen = self.selected()
        folder = chosen[0].folder if chosen else self.cfg["folder"]
        if chosen and os.path.exists(chosen[0].path):
            self.reveal(chosen[0].path)
        elif os.path.isdir(folder):
            os.startfile(folder)

    def dialog(self, title, fields):
        win = tk.Toplevel(self, bg=self.palette()[0], padx=12, pady=12)
        win.title(T(title))
        win.transient(self)
        win.grab_set()
        values = {}
        for row, (key, text) in enumerate(fields):
            ttk.Label(win, text=T(text)).grid(row=row, column=1, sticky="e", pady=4, padx=6)
            values[key] = tk.StringVar(value=str(self.cfg[key]))
            ttk.Entry(win, textvariable=values[key], width=40).grid(row=row, column=0)

        def save():
            new = {k: v.get().strip() for k, v in values.items()}
            try:
                for key in ("start", "stop"):
                    if new.get(key):
                        new[key] = time.strftime("%H:%M", time.strptime(new[key], "%H:%M"))
            except ValueError:
                return messagebox.showerror(T("خطأ"), T("قيمة غير صحيحة"), parent=win)
            self.cfg.update(new)
            self.apply()
            self.store()
            win.destroy()

        ttk.Button(win, text=T("حفظ"), style="Tool.TButton", command=save).grid(
            row=len(fields), column=0, columnspan=2, pady=8)

    def schedule(self):
        self.dialog("الجدولة (والبرنامج مفتوح)", [("start", "بدء الكل عند (مثل 02:00)"),
                                                  ("stop", "إيقاف الكل عند (مثل 07:00)")])

    def filter(self):
        chosen = (self.side.selection() or ("الكل",))[0]
        index = 0
        for t in self.ordered():
            if not self.tree.exists(t.id):
                continue
            if (chosen == "الكل" or (chosen == "مكتمل" and t.status == "done")
                    or (chosen == "غير مكتمل" and t.status != "done")
                    or chosen == category(t.name)):
                self.tree.move(t.id, "", index)
                index += 1
            else:
                self.tree.detach(t.id)

    def save(self):
        data = [{k: getattr(t, k) for k in Task.FIELDS} for t in self.tasks.values()]
        with open(STATE + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(STATE + ".tmp", STATE)

    def tick(self):
        try:
            self.step()
        except Exception:
            self.report_callback_exception(*sys.exc_info())
        finally:
            if not self.closing:
                self.after(1000, self.tick)

    def step(self):
        now = time.strftime("%H:%M")
        if now != self.minute:
            self.minute = now
            if now == self.cfg["start"]:
                self.start_all()
            if now == self.cfg["stop"]:
                self.pause_all()
        while not self.events.empty():
            self.events.get()()
        self.watch_clipboard()
        finished_now = False
        while not incoming.empty():
            url = incoming.get()
            if url == "quit":
                self.close()
                return
            if url == "show":
                self.show()
            elif url.startswith("video "):
                self.ask_video(url[6:])
            elif self.cfg["ask_info"]:
                self.offer_download(url)
            elif self.new_task(url):
                self.notify()
        active = sum(t.busy() for t in self.tasks.values())
        total = 0
        for t in self.tasks.values():
            if t.status == "queued" and not t.busy() and active < MAX_ACTIVE:
                t.start()
                active += 1
            if t.status == "downloading" and t.__dict__.pop("show_progress", False) and self.cfg["progress_window"]:
                self.open_progress(t)
            done = t.done
            running = t.status == "downloading"
            if "samples" not in t.__dict__ or not running:
                t.samples = []
            if running:
                t.speed = average_speed(t.samples, time.monotonic(), done)
            else:
                t.speed = 0
            total += t.speed if running else 0
            eta = ""
            if running and t.speed and t.size:
                left = int(max(0, t.size - done) / t.speed)
                eta = f"{left // 3600}:{left % 3600 // 60:02}:{left % 60:02}"
            ratio = min(done / t.size, 1) if t.size else 0
            if t.kind == "video":
                # لا تتراجع النسبة، ولا تبلغ 100 قبل انتهاء الدمج
                ratio = t.shown = max(t.shown, min(ratio, 0.999))
            if running and t.stage:
                pct = T(STAGES[t.stage])
            else:
                pct = bar(ratio) if t.size or not done else human(done)
            if running:
                state = pct
            else:
                state = T(self.LABELS[t.status]) + (f": {t.error}" if t.error else "")
                if t.status == "paused" and done and t.size:
                    state += f"  \u200e{ratio * 100:.1f}%"
            row = (t.name or t.url, human(t.size) if t.size else "؟", state,
                   human(t.speed) + "/s" if running else "", eta, t.added)
            if t.status == "done" and getattr(t, "prev", None) == "downloading":
                finished_now = True
                self.finished(t)
            if t.status == "error" and getattr(t, "prev", None) == "downloading" and self.cfg["sound"]:
                play("sound_error")
            t.prev = t.status
            if self.tree.exists(t.id):
                self.tree.item(t.id, values=row, tags=(t.status,))
            else:
                self.tree.insert("", "end", iid=t.id, values=row, tags=(t.status,))
            self.green_progress(t, running)
        if (finished_now and self.shutdown.get()
                and not any(t.status in ("queued", "downloading") for t in self.tasks.values())):
            self.shutdown_now()
        self.refresh_panels()
        self.filter()
        self.count_label.config(text=str(len(self.tasks)))
        self.speed_label.config(text=f"{human(total)}/s")
        self.save()
        self.grid_lines()  # بعد تغيير الخط أو الوضع الداكن
    def relaunch(self):
        command = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, os.path.abspath(__file__)]
        if self.install_path:  # بعد التثبيت تُفتح النسخة المثبتة
            command = [self.install_path, "--installed"]
        # مطلوب لملف exe المبني بـ PyInstaller حتى يبدأ كنسخة مستقلة
        subprocess.Popen(command, env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})

    def close(self):
        self.closing = True
        for t in self.tasks.values():
            t.stop.set()
        deadline = time.time() + 3
        for t in self.tasks.values():
            if t.busy():
                t.thread.join(max(0, deadline - time.time()))
        self.withdraw()  # إغلاق أداة التورنت قد يستغرق ثواني
        torrent.shutdown()
        self.save()
        if self.server:  # تحرير المنفذ حتى لا تظن النسخة الجديدة أن البرنامج مفتوح
            self.server.shutdown()
            self.server.server_close()
        self.destroy()


def sharp_text():
    """يمنع Windows من تمديد النافذة كصورة فتظهر الكتابة ضبابية."""
    if os.name != "nt":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        ctypes.windll.user32.SetProcessDPIAware()


def line_positions(widths, offset, width, top, height, row):
    """مواضع الخطوط العمودية والأفقية داخل الجدول."""
    xs, x = [], 1 - offset
    for w in widths:
        x += w
        if 0 < x < width - 1:
            xs.append(x - 1)
    ys = list(range(top + row - 1, height - 1, row)) if row > 0 else []
    return xs, ys


def send(command):
    if os.name == "nt":  # نسمح للنسخة العاملة بالظهور في المقدمة
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    try:
        headers = {"Origin": "chrome-extension://sahab"}
        urlopen(Request(f"http://127.0.0.1:{PORT}/", data=command.encode(), headers=headers), timeout=2).close()
        return True
    except OSError:
        return False


def already_running():
    return send("show")


def close_running():
    """يطلب من النسخة العاملة أن تغلق، وينتظرها. صحيح إن لم تعد تعمل."""
    if not send("quit"):
        return True
    for _ in range(20):
        time.sleep(0.5)
        if not send("quit"):
            return True
    return False


if __name__ == "__main__":
    if sys.argv[1:2] == ["--copy-to"] and len(sys.argv) == 3:  # خطوة المسؤول: نسخ فقط ثم خروج
        sys.exit(0 if copy_program(sys.argv[2]) else 1)
    if sys.argv[1:] == ["--uninstall"]:
        sharp_text()
        sys.exit(0 if uninstall(close_running) else 1)
    add_to_path()
    if sys.argv[1:] == ["--update"]:  # النسخة الجديدة: ننتظر إغلاق القديمة
        close_running()
    if not already_running():
        sharp_text()
        app = App()
        app.mainloop()
        if app.restart:
            app.relaunch()
