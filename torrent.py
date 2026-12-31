"""التورنت عبر aria2 (‏GPL-2.0): تُنزَّل الأداة عند أول استخدام، ونتحكم بها من داخل الجهاز فقط."""
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
import zipfile
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from lang import T
from settings import request
from tools import folder as tools_folder

# إصدار مثبت وبصمته: لا يُشغَّل ملف لا يطابقها
URL = "https://github.com/aria2/aria2/releases/download/release-1.37.0/aria2-1.37.0-win-64bit-build1.zip"
SHA256 = "67d015301eef0b612191212d564c5bb0a14b5b9c4796b76454276a4d28d9b288"

_lock, _installing = threading.Lock(), threading.Lock()
_engine = None
_owned = set()  # التحميلات التي يتابعها خيط الآن
BUSY_LIMIT = 300  # ثوانٍ ننتظرها إن انشغلت الأداة (مثلاً أثناء كتابة ملف كبير على القرص)


class Stopped(Exception):
    """أوقف المستخدم التحميل."""


def data_folder():
    path = os.path.join(os.path.dirname(tools_folder()), "torrents")
    os.makedirs(path, exist_ok=True)
    return path


def is_torrent(url):
    return url.lower().startswith("magnet:?") or (url.lower().endswith(".torrent") and os.path.isfile(url))


def keep_copy(path):
    """نحتفظ بنسخة من ملف التورنت، فقد يحذف المستخدم الأصل قبل اكتمال التحميل."""
    with open(path, "rb") as f:
        data = f.read(20_000_000)
    target = os.path.join(data_folder(), hashlib.sha1(data).hexdigest() + ".torrent")
    with open(target, "wb") as f:
        f.write(data)
    return target


def magnet_hash(link):
    """بصمة التورنت (40 حرفاً) من رابط magnet، أو نص فارغ."""
    found = re.search(r"[?&]xt=urn:btih:([0-9a-zA-Z]+)", link)
    value = found.group(1) if found else ""
    if re.fullmatch(r"[0-9a-fA-F]{40}", value):
        return value.lower()
    if len(value) == 32:
        try:
            return base64.b32decode(value.upper()).hex()
        except ValueError:
            pass
    return ""


def magnet_name(link):
    from urllib.parse import parse_qs, urlsplit
    return (parse_qs(urlsplit(link).query).get("dn") or [""])[0]


def program():
    local = os.path.join(tools_folder(), "aria2c.exe")
    if os.path.isfile(local):
        return local
    return shutil.which("aria2c")


def install(stop):
    """ينزّل aria2 ويتحقق من بصمته ثم يستخرجه."""
    with _installing:
        if program():
            return
        os.makedirs(tools_folder(), exist_ok=True)
        archive = os.path.join(tools_folder(), "aria2.zip.part")
        digest = hashlib.sha256()
        try:
            with request(URL, timeout=30) as response, open(archive, "wb") as out:
                while block := response.read(65536):
                    if stop.is_set():
                        raise Stopped
                    out.write(block)
                    digest.update(block)
            if digest.hexdigest() != SHA256:
                raise OSError("aria2: checksum mismatch")
            with zipfile.ZipFile(archive) as packed:
                members = {os.path.basename(m).lower(): m for m in packed.namelist()}
                for name, target in (("copying", "aria2-LICENSE.txt"), ("aria2c.exe", "aria2c.exe")):
                    path = os.path.join(tools_folder(), target)
                    with packed.open(members[name]) as source, open(path + ".part", "wb") as out:
                        shutil.copyfileobj(source, out)
                    os.replace(path + ".part", path)
        finally:
            try:
                os.remove(archive)
            except OSError:
                pass


class Engine:
    """عملية aria2 واحدة تعمل في الخلفية، وتُغلق مع البرنامج."""

    def __init__(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.secret = secrets.token_hex(16)
        self.limit = 0
        self.opener = build_opener(ProxyHandler({}))  # الاتصال محلي، دون وكيل
        command = [program(), "--no-conf", "--enable-rpc", f"--rpc-listen-port={self.port}",
                   "--rpc-listen-all=false", f"--rpc-secret={self.secret}", f"--stop-with-process={os.getpid()}",
                   "--quiet=true", "--seed-time=0", "--file-allocation=none", "--follow-torrent=false",
                   "--rpc-save-upload-metadata=false", "--allow-overwrite=false", "--auto-file-renaming=false", "--auto-save-interval=10",
                   "--rpc-max-request-size=30M", "--enable-dht=true",
                   "--dht-file-path=" + os.path.join(data_folder(), "dht.dat")]
        self.process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(100):
            try:
                self.call("getVersion")
                return
            except OSError:
                if self.process.poll() is not None:
                    break
                time.sleep(0.1)
        self.process.kill()
        raise OSError("aria2: " + T("تعذر تشغيل أداة التورنت"))

    def call(self, method, *params):
        body = {"jsonrpc": "2.0", "id": "p", "method": "aria2." + method,
                "params": ["token:" + self.secret, *params]}
        query = Request(f"http://127.0.0.1:{self.port}/jsonrpc", data=json.dumps(body).encode())
        try:
            with self.opener.open(query, timeout=10) as response:
                return json.load(response)["result"]
        except HTTPError as e:
            try:
                message = json.load(e)["error"]["message"]
            except (ValueError, KeyError):
                message = str(e)
            raise OSError("aria2: " + message) from None

    def close(self):
        try:
            self.call("forceShutdown")  # يحفظ ملفات الاستئناف دون انتظار المتعقبات
            self.process.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            self.process.kill()
            self.process.wait(5)


def engine():
    global _engine
    with _lock:
        if _engine is None or _engine.process.poll() is not None:
            _engine = Engine()
        return _engine


def shutdown():
    global _engine
    with _lock:
        if _engine is not None:
            _engine.close()
            _engine = None


def ask(aria, stop, method, *params):
    """مثل call، لكن لا يستسلم إذا تأخر رد الأداة وهي ما زالت تعمل."""
    deadline = time.time() + BUSY_LIMIT
    while True:
        try:
            return aria.call(method, *params)
        except (URLError, TimeoutError, ConnectionError):
            if aria.process.poll() is not None or time.time() > deadline:
                raise
            if stop.wait(1) and method == "tellStatus":
                deadline = min(deadline, time.time() + 30)


def forget(aria, gid):
    """يزيل تحميلاً من الأداة وينتظر حفظ ملف الاستئناف، حتى يمكن إضافته من جديد."""
    stop = threading.Event()
    try:
        ask(aria, stop, "forceRemove", gid)
    except OSError:
        pass  # انتهى من نفسه
    for _ in range(100):
        if ask(aria, stop, "tellStatus", gid, ["status"])["status"] in ("removed", "complete", "error"):
            return
        time.sleep(0.1)


def clear_leftover(aria, digest):
    """تحميل بقي في الأداة دون خيط يتابعه يمنع إضافة التورنت نفسه."""
    keys = ["gid", "infoHash"]
    for entry in aria.call("tellActive", keys) + aria.call("tellWaiting", 0, 1000, keys):
        if entry.get("infoHash") == digest and entry["gid"] not in _owned:
            forget(aria, entry["gid"])


def info_hash(data):
    """بصمة التورنت: SHA-1 لقسم info كما هو في الملف."""
    def end(i):
        kind = data[i:i + 1]
        if kind == b"i":
            return data.index(b"e", i) + 1
        if kind in (b"l", b"d"):
            i += 1
            while data[i:i + 1] != b"e":
                i = end(i)
            return i + 1
        colon = data.index(b":", i)
        size = int(data[i:colon])
        if size < 0 or colon + 1 + size > len(data):
            raise ValueError("bad torrent")
        return colon + 1 + size

    try:
        i = 1
        while data[i:i + 1] != b"e":
            value = end(i)
            if data[i:value] == b"4:info":
                return hashlib.sha1(data[value:end(value)]).hexdigest()
            i = end(value)
    except (ValueError, RecursionError):
        pass  # ملف تالف: سترفضه الأداة برسالتها
    return ""


def follow(aria, gid, stop, report):
    """يتابع تحميلاً حتى يكتمل. عند الإيقاف أو أي خطأ لا يبقى شيء منه في الأداة."""
    _owned.add(gid)
    try:
        return watch(aria, gid, stop, report)
    except BaseException:
        try:
            forget(aria, gid)
        except (OSError, KeyError):
            pass
        raise
    finally:
        _owned.discard(gid)


def watch(aria, gid, stop, report):
    """يتابع تحميلاً حتى يكتمل، أو يوقفه عند طلب المستخدم."""
    while True:
        status = ask(aria, stop, "tellStatus", gid)
        state = status["status"]
        if state == "error":
            if status.get("errorCode") == "12":
                raise OSError(T("هذا التورنت قيد التحميل بالفعل"))
            if status.get("errorCode") == "13":
                raise OSError(T("يوجد ملف بالاسم نفسه"))
            raise OSError(status.get("errorMessage") or "aria2 " + str(status.get("errorCode")))
        if state == "removed":
            raise OSError("aria2: removed")
        report(aria, status)
        if state == "complete":
            return status
        if stop.wait(0.5):
            raise Stopped


def torrent_file(task, aria, options):
    """ملف التورنت للمهمة. رابط magnet لا يحمل إلا البصمة، فنجلب الملف أولاً."""
    if not task.url.lower().startswith("magnet:"):
        return task.url
    digest = magnet_hash(task.url)
    if not digest:
        raise OSError(T("رابط magnet غير صالح"))
    saved = os.path.join(data_folder(), digest + ".torrent")
    if not os.path.isfile(saved):
        task.stage = "peers"
        clear_leftover(aria, digest)
        gid = aria.call("addUri", [task.url], dict(options, **{
            "dir": data_folder(), "bt-metadata-only": "true", "bt-save-metadata": "true"}))
        follow(aria, gid, task.stop, lambda *a: None)
        if not os.path.isfile(saved):
            raise OSError(T("رابط magnet غير صالح"))
    return saved


def download(task, proxy, rate):
    """ينفذ مهمة تورنت في خيطها. rate دالة تعيد حد السرعة الحالي (0 = بلا حد)."""
    try:
        if not program():
            task.stage = "tool"
            install(task.stop)
        if task.stop.is_set():
            return
        aria = engine()
        options = {"all-proxy": proxy} if proxy else {}
        source = torrent_file(task, aria, options)
        with open(source, "rb") as f:
            data = f.read()
        content = base64.b64encode(data).decode()
        clear_leftover(aria, info_hash(data))
        os.makedirs(task.folder, exist_ok=True)
        gid = aria.call("addTorrent", content, [], dict(options, dir=task.folder))

        def report(aria, status):
            info = status.get("bittorrent", {}).get("info", {})
            root = os.path.abspath(task.folder)
            files = [os.path.relpath(os.path.abspath(f["path"]), root) for f in status.get("files", []) if f.get("path")]
            if files and not any(f == ".." or f.startswith(".." + os.sep) for f in files):
                task.files = files
            if info.get("name"):
                task.name = os.path.basename(info["name"].replace("\\", "/"))
            total, done = int(status.get("totalLength", 0)), int(status.get("completedLength", 0))
            task.size = total
            task.parts = [[0, total - 1, done]] if total else []
            task.stage = "" if done or int(status.get("numSeeders", 0) or 0) else "peers"
            limit = int(rate() or 0)
            if limit != aria.limit:
                aria.call("changeGlobalOption", {"max-overall-download-limit": str(limit)})
                aria.limit = limit

        follow(aria, gid, task.stop, report)
        task.status, task.stage = "done", ""
    except Stopped:
        task.stage = ""


def delete_files(task, partial=False):
    """يحذف ملفات هذا التورنت فقط. في الناقص: فقط إن وُجد ملف استئناف، أي أننا من أنشأها."""
    if not task.name or not task.files:
        return
    root = os.path.abspath(task.folder)
    control = os.path.join(root, task.name + ".aria2")
    if partial and not os.path.isfile(control):
        return
    folders = set()
    for relative in task.files:
        path = os.path.abspath(os.path.join(root, relative))
        if not path.startswith(os.path.join(root, "")):
            continue
        if os.path.isfile(path):
            os.remove(path)
        parent = os.path.dirname(path)
        while len(parent) > len(root):
            folders.add(parent)
            parent = os.path.dirname(parent)
    if os.path.isfile(control):
        os.remove(control)
    for path in sorted(folders, key=len, reverse=True):
        try:
            os.rmdir(path)  # لا يُحذف إلا الفارغ
        except OSError:
            pass
