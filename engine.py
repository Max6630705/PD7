# Powerful Download - MIT License - Copyright (c) 2026 Max6630705
"""أداة الفيديو yt-dlp: تحديثها من PyPI دون إعادة بناء البرنامج.

النسخة الجديدة تُحفظ في مجلد المستخدم وتُقدَّم على المدمجة. إن تعذر
استيرادها نعود إلى المدمجة، وعند تحديث البرنامج نفسه تُهمل المنزّلة.
"""
import hashlib, importlib, importlib.machinery, importlib.util, json, os, re, sys, threading

from settings import request

PACKAGES = ("yt_dlp", "yt_dlp_ejs")
lock, updating = threading.RLock(), threading.Lock()
finder, ready = None, False
app = ""  # إصدار البرنامج، يضبطه عند التشغيل


def folder():
    root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(root, "PowerfulDownload", "ytdlp")


def numbers(version):
    return tuple(int(n) for n in re.findall(r"\d+", version))


def read_state():
    try:
        with open(os.path.join(folder(), "current.json"), encoding="utf-8") as f:
            state = json.load(f)
        return state if state["app"] == app else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def write_state(state):
    os.makedirs(folder(), exist_ok=True)
    path = os.path.join(folder(), "current.json")
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(path + ".part", path)


class Wheels:
    """يسبق مستورد PyInstaller، وإلا حُمّلت النسخة المدمجة دائماً."""

    def __init__(self, files):
        self.files = files

    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] not in PACKAGES:
            return None
        return importlib.machinery.PathFinder.find_spec(name, self.files if path is None else path)


def forget():
    for name in [n for n in sys.modules if n.split(".")[0] in PACKAGES]:
        del sys.modules[name]


def load():
    """يعيد وحدة yt_dlp: المنزّلة إن صلحت، وإلا المدمجة."""
    global finder, ready
    with lock:
        if not ready:
            state = read_state()
            files = [os.path.join(folder(), name) for name in state.get("files", [])]
            if files and all(map(os.path.isfile, files)):
                finder = Wheels(files)
                sys.meta_path.insert(0, finder)
                try:
                    importlib.import_module("yt_dlp")
                    importlib.import_module("yt_dlp.version")
                except Exception:
                    sys.meta_path.remove(finder)
                    finder = None
                    forget()
                    write_state({"app": app, "bad": state.get("version")})
            ready = True
        return importlib.import_module("yt_dlp")


def bundled_version():
    """تُقرأ من الملف دون استيراد، حتى يُطبّق التحديث فوراً إن لم تُستعمل الأداة بعد."""
    try:
        spec = importlib.util.find_spec("yt_dlp")
        with open(os.path.join(os.path.dirname(spec.origin), "version.py"), encoding="utf-8") as f:
            return re.search(r"^__version__\s*=\s*['\"]([\d.]+)", f.read(), re.M).group(1)
    except Exception:
        return None


def active_version():
    """النسخة المستعملة الآن، أو التي ستُستعمل عند أول تحميل فيديو."""
    with lock:
        if "yt_dlp" not in sys.modules:
            found = read_state().get("version") or bundled_version()
            if found:
                return found
        load()
        return importlib.import_module("yt_dlp.version").__version__


def fetch(release):
    """ينزّل ملف wheel من PyPI ويتحقق من بصمته."""
    item = next(u for u in release["urls"] if u["filename"].endswith("-none-any.whl"))
    name, url = os.path.basename(item["filename"]), item["url"]
    if not url.startswith("https://files.pythonhosted.org/"):
        raise OSError("unexpected download address")
    with request(url) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != item["digests"]["sha256"]:
        raise OSError("checksum mismatch")
    os.makedirs(folder(), exist_ok=True)
    path = os.path.join(folder(), name)
    if not os.path.isfile(path):
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.replace(path + ".part", path)
    return name


def info(package):
    with request(f"https://pypi.org/pypi/{package}/json") as response:
        return json.load(response)


def update():
    """ينزّل أحدث إصدار إن وُجد. يعيد (الإصدار، هل نُزّل الآن). يرمي استثناء عند الفشل."""
    with updating:  # ليس lock: التنزيل لا يعطل تحميل فيديو
        release = info("yt-dlp")
        newest = release["info"]["version"]
        current = active_version()
        state = read_state()
        if numbers(newest) <= numbers(state.get("version") or current):
            return current, False
        needs = re.search(r">=\s*3\.(\d+)", release["info"].get("requires_python") or "")
        if state.get("bad") == newest or (needs and sys.version_info[:2] < (3, int(needs.group(1)))):
            return current, False
        files = [fetch(release)]
        for line in release["info"].get("requires_dist") or []:
            pinned = re.match(r"yt-dlp-ejs\s*==\s*([\d.]+)", line)
            if pinned:  # حلّ تحديات YouTube: يجب أن يطابق إصدار الأداة
                files.append(fetch(info("yt-dlp-ejs/" + pinned.group(1))))
                break
        write_state({"app": app, "version": newest, "files": files})
        for name in os.listdir(folder()):
            if name.endswith((".whl", ".part")) and name not in files:
                try:
                    os.remove(os.path.join(folder(), name))
                except OSError:
                    pass
        return newest, True
