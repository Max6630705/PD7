"""أدوات الفيديو (FFmpeg و Deno): تُنزَّل من مصادرها الرسمية عند أول تشغيل إن لم تكن موجودة."""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import threading
import tkinter as tk
import zipfile
from tkinter import ttk

from lang import T
from settings import request

TOOLS = (
    # الاسم، البرامج المطلوبة، رابط الملف المضغوط، رابط بصمته
    ("FFmpeg", ("ffmpeg.exe", "ffprobe.exe"),
     "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
     "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip.sha256"),
    ("Deno", ("deno.exe",),
     "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip",
     "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip.sha256sum"),
)


def folder(name="PowerfulDownload"):
    root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(root, name, "tools")


def move_old_tools():
    """ينقل الأدوات المنزّلة من مجلد الاسم القديم حتى لا تُنزّل من جديد."""
    old, new = folder("PD7"), folder()
    if os.path.isdir(old) and not os.path.exists(new):
        try:
            os.makedirs(os.path.dirname(new), exist_ok=True)
            os.rename(old, new)
        except OSError:
            pass  # تبقى مكانها، ويُعاد تنزيلها في المجلد الجديد


def add_to_path():
    """حتى يجد البرنامج و yt-dlp الأدوات التي نزّلناها."""
    move_old_tools()
    paths = os.environ.get("PATH", "").split(os.pathsep)
    if folder() not in paths:
        os.environ["PATH"] = os.pathsep.join([folder()] + paths)


def missing():
    return [tool for tool in TOOLS
            if not all(shutil.which(name[:-4]) or os.path.isfile(os.path.join(folder(), name)) for name in tool[1])]


def fetch_tool(tool, progress):
    """ينزّل أداة ويتحقق من بصمتها ثم يستخرج برامجها. يرمي استثناء عند الفشل."""
    name, programs, url, checksum_url = tool
    with request(checksum_url) as response:
        found = re.search(rb"\b[0-9a-fA-F]{64}\b", response.read(4096))
    if not found:
        raise OSError("no checksum")
    os.makedirs(folder(), exist_ok=True)
    archive = os.path.join(folder(), name + ".zip.part")
    digest = hashlib.sha256()
    try:
        with request(url) as response, open(archive, "wb") as out:
            total, done = int(response.headers.get("Content-Length") or 0), 0
            while True:
                block = response.read(262144)
                if not block:
                    break
                out.write(block)
                digest.update(block)
                done += len(block)
                progress(done, total)
        if digest.hexdigest() != found.group().decode().lower():
            raise OSError("checksum mismatch")
        with zipfile.ZipFile(archive) as packed:
            members = {os.path.basename(m).lower(): m for m in packed.namelist()}
            for program in programs:
                target = os.path.join(folder(), program)
                with packed.open(members[program]) as source, open(target + ".part", "wb") as out:
                    shutil.copyfileobj(source, out)
                os.replace(target + ".part", target)
            if "license" in members:  # رخصة FFmpeg ترافقه
                with packed.open(members["license"]) as source, open(os.path.join(folder(), name + "-LICENSE.txt"), "wb") as out:
                    shutil.copyfileobj(source, out)
    finally:
        try:
            os.remove(archive)
        except OSError:
            pass


def download_update(asset, job):
    """ينزل البرنامج من الإصدار ويتحقق من بصمته قبل تشغيله."""
    try:
        digest = str(asset.get("digest") or "")
        url = asset["browser_download_url"]
        if not digest.startswith("sha256:") or not url.startswith("https://github.com/"):
            raise ValueError("no checksum")
        path = os.path.join(tempfile.mkdtemp(prefix="PowerfulDownload-update-"), "PowerfulDownload.exe")
        check = hashlib.sha256()
        with request(url, timeout=30) as r, open(path, "wb") as f:
            while chunk := r.read(262144):
                if job["cancel"]:
                    raise ValueError("cancelled")
                f.write(chunk)
                check.update(chunk)
                job["done"] += len(chunk)
        if check.hexdigest() != digest[7:].lower():
            raise ValueError("checksum mismatch")
        job.update(path=path, state="done")
    except Exception:
        job["state"] = "failed"


def start_update(path):
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    subprocess.Popen([path, "--update"], env=env, close_fds=True)


class Tools:
    """يُضاف إلى App."""
    tools_job = None
    tools_window = None

    def prepare_tools(self, then=None):
        """يعرض تنزيل الأدوات الناقصة، ثم ينفذ then عند إغلاق النافذة."""
        if os.name == "nt" and missing():
            self.video_tools(then)
        elif then:
            then()

    def download_tools(self):
        """يبدأ التنزيل في الخلفية (مرة واحدة في كل وقت) ويعيد حالته."""
        job = self.tools_job
        if job and job["state"] == "running":
            return job
        job = self.tools_job = {"state": "running", "name": "", "done": 0, "total": 0}

        def work():
            try:
                for tool in missing():
                    job.update(name=tool[0], done=0, total=0)
                    fetch_tool(tool, lambda done, total: job.update(done=done, total=total))
                job["state"] = "done"
            except Exception:  # أي خطأ في الشبكة أو الملف: نعرض زر إعادة المحاولة
                job["state"] = "failed"

        threading.Thread(target=work, daemon=True).start()
        return job

    def update_now(self, asset):
        win, body = self.popup_window(T("تحديث البرنامج"))
        win.attributes("-topmost", False)
        win.transient(self)
        back, field, text = self.palette()
        status, detail = tk.StringVar(value=T("جاري تنزيل التحديث")), tk.StringVar(value="")
        tk.Label(body, textvariable=status, bg=back, fg=text, wraplength=self.px(430)).pack(pady=4)
        meter = ttk.Progressbar(body, style="App.Horizontal.TProgressbar", length=self.px(380), maximum=100)
        meter.pack(pady=6)
        tk.Label(body, textvariable=detail, bg=back, fg=text).pack()
        job = {"state": "running", "done": 0, "total": int(asset.get("size") or 0), "cancel": False}

        def close():
            job["cancel"] = True
            win.destroy()

        button = ttk.Button(body, text=T("إلغاء"), command=close)
        button.pack(pady=8)
        win.protocol("WM_DELETE_WINDOW", close)
        threading.Thread(target=download_update, args=(asset, job), daemon=True).start()

        def poll():
            if job["cancel"] or not win.winfo_exists():
                return
            if job["state"] == "running":
                percent = job["done"] * 100 / job["total"] if job["total"] else 0
                meter.config(value=percent)
                detail.set(f"{job['done'] / 1048576:.0f} MB   {percent:.0f}%")
                self.after(200, poll)
                return
            if job["state"] == "done":
                try:
                    start_update(job["path"])
                except OSError:
                    job["state"] = "failed"
                else:
                    self.close()
                    return
            status.set(T("تعذر تنزيل التحديث. حاول لاحقاً أو نزّله من صفحة الإصدارات."))
            detail.set("")
            button.config(text=T("إغلاق"))

        poll()
        win.update_idletasks()
        x = max(0, (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2)
        win.geometry(f"+{x}+{self.px(120)}")

    def video_tools(self, then=None):
        if self.tools_window and self.tools_window.winfo_exists():
            self.tools_window.lift()
            return
        win, body = self.popup_window(T("أدوات الفيديو"))
        self.tools_window = win
        win.attributes("-topmost", False)
        win.transient(self)
        back, field, text = self.palette()
        status, detail = tk.StringVar(value=""), tk.StringVar(value="")
        tk.Label(body, textvariable=status, bg=back, fg=text, wraplength=self.px(430)).pack(pady=4)
        meter = ttk.Progressbar(body, style="App.Horizontal.TProgressbar", length=self.px(380), maximum=100)
        meter.pack(pady=6)
        tk.Label(body, textvariable=detail, bg=back, fg=text).pack()
        row = tk.Frame(body, bg=back)
        row.pack(pady=8)

        def close():
            win.destroy()
            if then:
                then()

        def start():
            job = self.download_tools() if missing() else {"state": "done", "name": "", "done": 0, "total": 0}
            retry.pack_forget()
            poll(job)

        def poll(job):
            if not win.winfo_exists():
                return
            percent = job["done"] * 100 / job["total"] if job["total"] else 0
            if job["state"] == "running":
                status.set(T("جاري تنزيل أدوات الفيديو، لمرة واحدة فقط"))
                detail.set(f"{job['name']}   {job['done'] / 1048576:.0f} MB   {percent:.0f}%")
                meter.config(value=percent)
                hide.config(text=T("إخفاء"))
                self.after(200, poll, job)
                return
            hide.config(text=T("إغلاق"))
            detail.set("")
            if job["state"] == "done":
                status.set(T("أدوات الفيديو جاهزة"))
                meter.config(value=100)
            else:
                status.set(T("تعذر تنزيل أدوات الفيديو. تحقق من الإنترنت"))
                retry.pack(side="left", padx=4)

        retry = ttk.Button(row, text=T("إعادة المحاولة"), style="Accent.TButton", command=start)
        hide = ttk.Button(row, text=T("إخفاء"), command=close)
        hide.pack(side="right", padx=4)
        win.protocol("WM_DELETE_WINDOW", close)
        start()
        win.update_idletasks()
        x = max(0, (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2)
        win.geometry(f"+{x}+{self.px(120)}")
