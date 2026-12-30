#!/usr/bin/env python3
# PD7 Downloader - MIT License - Copyright (c) 2026 Max6630705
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


class Task:
    FIELDS = ("id", "url", "folder", "name", "size", "parts",
              "ranged", "tag", "status", "error", "added", "kind",
              "fmt", "container", "base", "fixed")

    def __init__(self, url="", folder="", **saved):
        self.id, self.url, self.folder = uuid.uuid4().hex, url, folder
        self.name, self.size, self.parts = "", 0, []
        self.ranged, self.tag, self.status, self.error = False, "", "queued", ""
        self.kind = "file"
        self.fmt, self.container, self.base, self.fixed, self.streams = "", "mp4", "", False, []
        self.stage, self.shown = "", 0  # لا يُحفظان: مرحلة الفيديو وأعلى نسبة ظهرت
        if url.startswith("video "):
            self.url, self.kind = url[6:], "video"
        self.added = time.strftime("%Y-%m-%d %H:%M")
        self.__dict__.update(saved)
        self.stop, self.thread = threading.Event(), None
        self.speed, self.last = 0, self.done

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
            name = r.headers.get_filename() or unquote(urlsplit(r.url).path)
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
        import yt_dlp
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
LOGOS = {40: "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", 50: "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", 60: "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"}


def bar(ratio):
    full = int(ratio * 10)
    return "█" * full + "░" * (10 - full) + f"  {ratio * 100:.1f}%"


CATEGORIES = {"برامج": "exe msi apk", "مضغوطة": "zip rar 7z gz iso",
              "مستندات": "pdf doc docx xls xlsx ppt pptx txt",
              "فيديو": "mp4 mkv avi mov webm", "صوت": "mp3 wav flac m4a ogg"}


def category(name):
    ext = os.path.splitext(name)[1][1:].lower()
    return next((c for c, e in CATEGORIES.items() if ext in e.split()), "أخرى")


VERSION = "4.7"
ERROR_LOG = os.path.join(os.path.expanduser("~"), ".pd7_error.log")
UPDATE_REPO = "Max6630705/PD7"  # مستودع المشروع على GitHub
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
    DEFAULTS = {"progress_window": True, "popup": True, "sound": True, "watch": False, "sort_folders": False,
                "proxy": "", "small": False, "font": 10, **SETTINGS}
    SORTS = {"added": "تاريخ الإضافة", "name": "الملف", "size": "الحجم", "status": "الحالة",
             "progress": "التقدم", "speed": "السرعة"}

    def init_extras(self):
        if self.cfg.get("proxy") and "proxy_mode" not in self.cfg:
            self.cfg["proxy_mode"] = "manual"
        for key, value in self.DEFAULTS.items():
            self.cfg.setdefault(key, value)
        self.events = queue.Queue()
        self.sort_key, self.sort_reverse = "added", False
        self.query, self.shutdown = "", tk.BooleanVar(value=False)
        try:
            self.last_clip = self.clipboard_get()
        except tk.TclError:
            self.last_clip = ""

    def bar_item(self, title, menu):
        item = tk.Label(self.menubar, text=title, bg="#24403b", fg="white", padx=self.px(10), pady=self.px(3))
        item.pack(side="left")

        def open_menu(event):
            item.config(bg="#3f7a6b")
            try:
                menu.tk_popup(item.winfo_rootx(), item.winfo_rooty() + item.winfo_height())
            finally:
                item.config(bg="#24403b")

        item.bind("<Button-1>", open_menu)
        item.bind("<Enter>", lambda e: item.config(bg="#4a8c7b"))
        item.bind("<Leave>", lambda e: item.config(bg="#24403b"))

    def build_menus(self):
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

        menu("المهام", [("إضافة رابط", self.add), ("إضافة فيديو", self.add_video),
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
                     ("الوضع الداكن", self.toggle_dark), None, ("اللغة", language)])

        settings = menu("إعدادات", [])
        check(settings, "التشغيل مع Windows", "autostart")
        check(settings, "نافذة اكتمال التنزيل", "popup")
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
            if re.fullmatch(r"https?://\S+", text) and category(urlsplit(text).path) != "أخرى":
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
                    asset = next((a for a in release.get("assets", []) if a["name"] == "PD7.exe"), None)
                state = T("يتوفر إصدار أحدث" if numbers(tag) > numbers(VERSION) else "محدّث")
                lines.append(f"PD7 {VERSION}: {state} ({tag})")
            else:
                lines.append(f"PD7 {VERSION}: {T('لم يُنشر على GitHub بعد')}")
            try:
                from yt_dlp.version import __version__ as current
            except ImportError:
                lines.append(f"yt-dlp: {T('غير مثبت')}")
            else:
                newest = latest("https://pypi.org/pypi/yt-dlp/json")["info"]["version"]
                if numbers(newest) > numbers(current):
                    lines.append(f"yt-dlp: {T('يتوفر إصدار أحدث')} ({newest})\n{T('للتحديث: اخرج من البرنامج وشغّل build من جديد.')}")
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
        self.logo_data, self.mini_logo, self.asking = LOGOS[40], None, None
        self.title(T("Powerful Download (PD7) - مدير التحميل"))
        self.scale = max(1.0, float(self.winfo_fpixels("1i")) / 96)
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        width, height = min(self.px(880), int(screen_w * 0.78)), min(self.px(500), int(screen_h * 0.72))
        self.geometry(f"{width}x{height}+{(screen_w - width) // 2}+{max(0, (screen_h - height) // 2 - 20)}")
        self.minsize(min(self.px(640), screen_w), min(self.px(440), screen_h - 80))
        if os.name == "nt":
            self.state("zoomed")
        self.icon = tk.PhotoImage(data=ICON)
        self.iconphoto(True, self.icon)
        self.cfg = {"folder": os.path.join(os.path.expanduser("~"), "Downloads"),
                    "connections": 8, "active": 3, "limit": 0, "start": "", "stop": "", "dark": False, "lang": LANG, "autostart": True}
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
        samples = {"name": "", "size": "999.9 MB", "progress": bar(1), "speed": "99.9 MB/s",
                   "eta": "0:00:00", "status": T("جارٍ التحميل"), "added": "2026-12-26 00:00"}
        titles = {"name": "الملف", "size": "الحجم", "progress": "التقدم", "speed": "السرعة",
                  "eta": "الوقت المتبقي", "status": "الحالة", "added": "تاريخ الإضافة"}
        need = {k: max(measure(v), measure(T(titles[k]))) + pad for k, v in samples.items()}
        need["name"] = self.px(220)
        shown = list(samples)
        for optional in ("added", "speed", "eta"):
            if sum(need[k] for k in shown) > width:
                shown.remove(optional)
        extra = max(0, width - sum(need[k] for k in shown) - 4)
        need["name"] += extra * 8 // 10
        need["progress"] += extra * 2 // 10
        self.shown_columns, self.grid_state = shown, None
        self.tree.configure(displaycolumns=shown)
        for key in shown:
            self.tree.column(key, width=need[key], minwidth=min(need[key], self.px(65)), stretch=False)

    def fit_progress(self):
        measure = tkfont.nametofont("TkDefaultFont").measure
        need = max(measure(bar(1)), measure(T("جارٍ جلب معلومات الفيديو…"))) + self.px(24)
        width = max(need, int(self.tree.column("progress", "width")))
        self.tree.column("progress", width=width, minwidth=need)

    def grid_lines(self):
        tree = self.tree
        width, height = tree.winfo_width(), tree.winfo_height()
        top = self.heading_bottom()
        if not top or width < 2:
            return
        row = self.row_height
        widths = [int(tree.column(c, "width")) for c in self.shown_columns]
        offset = int(float(tree.xview()[0]) * sum(widths))
        color = "#3a544f" if self.cfg["dark"] else "#cbd5d1"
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
        back, field, text, head = (("#172624", "#1f332f", "#e3ece9", "#2f4f4a") if dark
                                   else ("#f2f4f1", "white", "#111827", "#e0e9e5"))
        self.configure(bg=back)
        for option, color in (("background", field), ("foreground", text), ("activeBackground", "#3f7a6b"),
                              ("activeForeground", "white"), ("selectColor", text), ("disabledForeground", "#8a9995")):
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
        line = "#3a544f" if dark else "#c3d3cd"
        s.configure(".", bordercolor=line, lightcolor=back, darkcolor=back, focuscolor="#5f9e8c")
        for widget in ("TEntry", "TCombobox", "TSpinbox"):
            s.configure(widget, bordercolor=line, lightcolor=field, darkcolor=field, arrowcolor=text)
            s.map(widget, bordercolor=[("focus", "#5f9e8c")], lightcolor=[("focus", field)])
        for widget in ("TButton", "TNotebook.Tab", "Treeview.Heading", "TScrollbar"):
            s.configure(widget, bordercolor=line, lightcolor=head, darkcolor=head)
        s.map("TEntry", fieldbackground=[("readonly", field)], foreground=[("readonly", text)])
        # لون المرور فوق الأزرار، حتى لا تتحول إلى أبيض ويختفي نصها
        hover = "#3f7a6b" if dark else "#c5ddd4"
        s.configure("TButton", background=head, foreground=text)
        s.map("TButton", background=[("disabled", back), ("pressed", "#2f6f5e"), ("active", hover)],
              foreground=[("disabled", "#8a9995"), ("pressed", "white"), ("active", "white" if dark else text)])
        for edge in ("lightcolor", "darkcolor"):
            s.map("TButton", **{edge: [("pressed", "#2f6f5e"), ("active", hover)]})
        for widget in ("TCombobox", "TSpinbox"):
            s.map(widget, background=[("active", hover)])
        s.configure("TScrollbar", background=head, troughcolor=field, arrowcolor=text)
        s.map("TScrollbar", background=[("active", hover)])
        s.map("TNotebook.Tab", background=[("selected", field), ("active", hover)])
        # قائمة الاختيار المنسدلة
        for option, color in (("background", field), ("foreground", text),
                              ("selectBackground", "#3f7a6b"), ("selectForeground", "white")):
            self.option_add(f"*TCombobox*Listbox.{option}", color)
        s.configure("Tool.TButton", background="#2f4f4a", foreground="white",
                    padding=(4, 6), borderwidth=0, anchor="center", justify="center")
        # أيقونات الشريط: لون واضح عند المرور وعند النقر
        shades = [("pressed", "#2a5f50"), ("active", "#4a8c7b")]
        s.configure("Tool.TButton", bordercolor="#2f4f4a", lightcolor="#2f4f4a", darkcolor="#2f4f4a")
        s.map("Tool.TButton", background=shades, lightcolor=shades, darkcolor=shades,
              foreground=[("disabled", "#8a9995"), ("pressed", "white"), ("active", "white")])
        s.configure("Tool.TButton", width=0, font=font)
        compact = max(8, size - 1)
        s.configure("Compact.Tool.TButton", padding=(2, 4), font=(font[0], compact, font[2]))
        s.configure("Tiny.Tool.TButton", padding=(1, 3), font=(font[0], 8, "normal"))
        coral = [("pressed", "#a84439"), ("active", "#dd6a5f")]
        s.configure("Accent.TButton", background="#c4564b", foreground="white",
                    bordercolor="#c4564b", lightcolor="#c4564b", darkcolor="#c4564b")
        s.map("Accent.TButton", background=[("disabled", head)] + coral, lightcolor=coral, darkcolor=coral,
              foreground=[("disabled", "#8a9995"), ("pressed", "white"), ("active", "white")])
        s.configure("PD7.Horizontal.TProgressbar", background="#5cc48d",
                    troughcolor="#10201d" if dark else "#dde8e4", bordercolor="#3a544f" if dark else "#c3d3cd",
                    lightcolor="#5cc48d", darkcolor="#5cc48d")
        self.after_idle(self.title_bar, self)
        self.row_height = tkfont.nametofont("TkDefaultFont").metrics("linespace") + self.px(12)
        s.configure("Treeview", rowheight=self.row_height, font=font, background=field, fieldbackground=field, foreground=text)
        s.map("Treeview", background=[("selected", "#3f7a6b")], foreground=[("selected", "white")])
        s.configure("Treeview.Heading", background=head, foreground=text, font=(font[0], size, "bold"))
        s.map("Treeview.Heading", background=[("active", hover)])
        s.configure("Small.Treeview", rowheight=self.row_height - self.px(8))
        if "tree" in self.__dict__:
            self.fit_progress()
            self.columns_width = 0
            self.fit_columns(self.tree.winfo_width())

    def build(self):
        self.menubar = tk.Frame(self, bg="#24403b")
        self.menubar.pack(fill="x")
        self.toolbar = tk.Frame(self, bg="#2f4f4a")
        self.toolbar.pack(fill="x")
        height = 60 if self.scale >= 1.45 else 50 if self.scale >= 1.2 else 40
        self.logo_image = tk.PhotoImage(data=LOGOS[height])
        self.logo = tk.Label(self.toolbar, image=self.logo_image, bg="#2f4f4a", borderwidth=0)
        self.logo.pack(side="right", padx=8)
        bar_ = tk.Frame(self.toolbar, bg="#2f4f4a")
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

        cols = {"name": ("الملف", 220), "size": ("الحجم", 80), "progress": ("التقدم", 180),
                "speed": ("السرعة", 80), "eta": ("الوقت المتبقي", 95),
                "status": ("الحالة", 90), "added": ("تاريخ الإضافة", 125)}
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
        for tag, color in (("done", "#22a355"), ("error", "#b91c1c"), ("paused", "#b45309")):
            self.tree.tag_configure(tag, foreground=color)
        self.tree.bind("<Double-1>", lambda e: self.open_file())
        self.tree.bind("<Button-3>", self.context_menu)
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
        if os.name == "nt":
            self.state("zoomed")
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
        text = T("✓ تمت إضافة التحميل إلى PD7")
        label = tk.Label(note, text=text, bg="#2f6f5e", fg="white", font=(self.cfg["family"], 11), padx=20, pady=14)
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

    def finished(self, t):
        if self.cfg["sound"]:
            play("sound_done")
        if not self.cfg["popup"]:
            return
        win, body = self.popup_window(T("اكتمل التنزيل"))
        back, _, text = self.palette()
        tk.Label(body, text=t.name, wraplength=self.px(420), font=(self.cfg["family"], 10, "bold"),
                 bg=back, fg=text).pack()
        tk.Label(body, text=t.path, wraplength=self.px(420), bg=back, fg=text).pack(pady=8)
        row = tk.Frame(body, bg=back)
        row.pack()

        def open_file():
            if os.path.exists(t.path):
                os.startfile(t.path)
            win.destroy()

        def open_folder():
            self.reveal(t.path)
            win.destroy()

        for text, cmd in (("فتح الملف", open_file), ("فتح المجلد", open_folder), ("إغلاق", win.destroy)):
            ttk.Button(row, text=T(text), command=cmd, width=12).pack(side="right", padx=4)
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
        menu = tk.Menu(self, tearoff=0)
        items = (("فتح الملف", self.open_file, done), ("فتح المجلد", self.open_folder, True), None,
                 ("نقل / إعادة تسمية", self.move_file, done), ("إعادة التحميل", self.redownload, True), None,
                 ("استئناف", self.resume, t.status in ("paused", "error")),
                 ("إيقاف", self.pause, t.status in ("queued", "downloading")), None,
                 ("نسخ الرابط", self.copy_link, True), ("حذف", self.remove, True),
                 ("حذف مع الملف", self.delete_file, done), None,
                 ("خصائص", self.properties, True))
        for item in items:
            if item is None:
                menu.add_separator()
            else:
                text, command, enabled = item
                menu.add_command(label=T(text), command=command, state="normal" if enabled else "disabled")
        menu.tk_popup(event.x_root, event.y_root)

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
                if os.path.isfile(t.path):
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
        messagebox.showinfo(T("حول البرنامج"), f"Powerful Download (PD7) {VERSION}\n© 2026 Max6630705 - MIT License\nyt-dlp (Unlicense)")

    def default_video_folder(self):
        t = Task("", self.cfg["folder"])
        t.sort_folder("فيديو")
        return t.folder

    def add_video(self):
        url = simpledialog.askstring(T("إضافة فيديو"), T("رابط صفحة الفيديو:"), parent=self)
        if url and url.strip().lower().startswith(("http://", "https://")):
            self.ask_video(url.strip())

    def add_links(self, text):
        for url in re.findall(r"https?://\S+", text):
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
        web = ("http://", "https://")
        url = simpledialog.askstring(T("إضافة رابط"), T("رابط الملف:"), parent=self,
                                     initialvalue=clip if clip.lower().startswith(web) else "")
        if url and url.strip().lower().startswith(web):
            self.new_task(url.strip())
        elif url:
            messagebox.showerror(T("خطأ"), T("الرابط يجب أن يبدأ بـ http أو https"))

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
        if chosen:
            self.ask(T("حذف"), T("حذف المحدد من القائمة؟ الملفات المكتملة تبقى."),
                     lambda: self.remove_chosen(chosen))

    def remove_chosen(self, chosen):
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
            self.drop(t)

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
            t.speed, t.last = max(0, done - t.last), done
            running = t.status == "downloading"
            total += t.speed if running else 0
            eta = ""
            if running and t.speed and t.size:
                left = int(max(0, t.size - done) / t.speed)
                eta = f"{left // 3600}:{left % 3600 // 60:02}:{left % 60:02}"
            ratio = min(done / t.size, 1) if t.size else 0
            if t.kind == "video":
                # لا تتراجع النسبة، ولا تبلغ 100 قبل انتهاء الدمج
                ratio = t.shown = max(t.shown, min(ratio, 0.999))
            if running and t.stage == "info":
                pct = T("جارٍ جلب معلومات الفيديو…")
            else:
                pct = bar(ratio) if t.size or not done else human(done)
            row = (t.name or t.url, human(t.size) if t.size else "؟",
                   bar(1) if t.status == "done" else pct,
                   human(t.speed) + "/s" if running else "", eta,
                   T(self.LABELS[t.status]) + (f": {t.error}" if t.error else ""), t.added)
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
