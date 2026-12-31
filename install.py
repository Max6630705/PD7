"""تثبيت البرنامج (افتراضياً داخل Program Files) مع اختيار المجلد واختصارات اختيارية."""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from lang import T, RTL

REGISTRY = r"Software\Powerful Download"  # يحفظ مكان التثبيت للمستخدم الحالي
APPS = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\PowerfulDownload"  # قائمة برامج Windows
OLD_KEYS = (r"Software\Microsoft\Windows\CurrentVersion\Uninstall\PD7", r"Software\PD7")  # حتى 5.0
NAME, EXE = "Powerful Download", "PowerfulDownload.exe"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def default_target():
    root = os.environ.get("ProgramFiles") or r"C:\Program Files"
    return os.path.join(root, NAME, EXE)


def legacy_targets():
    """أماكن التثبيت بالاسم القديم (حتى 5.0)."""
    program = os.environ.get("ProgramFiles") or r"C:\Program Files"
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    found = [saved_target(OLD_KEYS[1]), os.path.join(program, "PD7", "PD7.exe"),
             os.path.join(local, "Programs", "PD7", "PD7.exe")]
    return [p for p in dict.fromkeys(found) if p]


def upgraded(path):
    """المكان الجديد المقابل لتثبيت قديم."""
    folder = os.path.dirname(path)
    parent = os.path.dirname(folder)
    if os.path.basename(folder).lower() != "pd7":
        parent = folder
    if os.path.basename(parent).lower() == "programs":  # تثبيت 3.4 و 3.5 في AppData
        return default_target()
    return os.path.join(parent, NAME, EXE)


def target_in(folder):
    folder = os.path.normpath(folder)
    if os.path.basename(folder).lower() != NAME.lower():
        folder = os.path.join(folder, NAME)
    return os.path.join(folder, EXE)


def saved_target(where=REGISTRY):
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, where) as key:
            return winreg.QueryValueEx(key, "InstallPath")[0]
    except (ImportError, OSError):
        return None


def remember_target(path):
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGISTRY) as key:
            winreg.SetValueEx(key, "InstallPath", 0, winreg.REG_SZ, path)
    except (ImportError, OSError):
        pass


def installed_target():
    """مسار النسخة المثبتة إن وجدت."""
    for path in (saved_target(), default_target(), *legacy_targets()):
        if path and os.path.isfile(path):
            return path
    return None


def same_file(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def needs_install():
    """صحيح عند تشغيل ملف exe ليس هو النسخة المثبتة."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return False
    installed = installed_target()
    return not (installed and same_file(sys.executable, installed))


def copy_program(target):
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(sys.executable, target)
        return True
    except OSError:
        return False


def copy_as_admin(target):
    """يشغّل نسخة من البرنامج بصلاحية المسؤول لتنسخ نفسها فقط، وينتظرها."""
    try:
        import ctypes
        from ctypes import wintypes

        class Info(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
                        ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
                        ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                        ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                        ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                        ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

        info = Info()
        info.cbSize = ctypes.sizeof(info)
        info.fMask = 0x40  # أعد مقبض العملية
        info.lpVerb, info.lpFile = "runas", sys.executable
        info.lpParameters = subprocess.list2cmdline(["--copy-to", target])
        os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)) or not info.hProcess:
            return False  # رفض المستخدم طلب الصلاحية
        kernel = ctypes.windll.kernel32
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.WaitForSingleObject(info.hProcess, 120000)
        code = wintypes.DWORD(1)
        kernel.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        kernel.CloseHandle(info.hProcess)
        return code.value == 0
    except (ImportError, AttributeError, OSError):
        return False


def install_program(target):
    return copy_program(target) or copy_as_admin(target)


def make_shortcut(place, target):
    """place: ‏Desktop أو Programs (قائمة ابدأ). المسارات تمر عبر متغيرات البيئة."""
    # Remove-Item لملف غير موجود يجعل PowerShell يخرج برمز 1، لذا ننهي بـ exit 0
    script = ("$ErrorActionPreference = 'Stop'; "
              "$folder = [Environment]::GetFolderPath($env:APP_PLACE); "
              "$link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $folder 'Powerful Download.lnk')); "
              "$link.TargetPath = $env:APP_TARGET; "
              "$link.WorkingDirectory = Split-Path $env:APP_TARGET; "
              "$link.Save(); "
              "Remove-Item -LiteralPath (Join-Path $folder 'Powerful Download PD7.lnk') -ErrorAction SilentlyContinue; "
              "exit 0")
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                              env={**os.environ, "APP_PLACE": place, "APP_TARGET": target},
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30,
                              capture_output=True)
        return done.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def register_uninstall(target, version):
    """يُظهر البرنامج في قائمة البرامج المثبتة مع زر إلغاء التثبيت."""
    values = {"DisplayName": "Powerful Download", "DisplayVersion": version, "DisplayIcon": target,
              "InstallLocation": os.path.dirname(target), "UninstallString": f'"{target}" --uninstall'}
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, APPS) as key:
            for name, value in values.items():
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
            for name in ("NoModify", "NoRepair"):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, "EstimatedSize", 0, winreg.REG_DWORD, os.path.getsize(target) // 1024)
    except (ImportError, OSError):
        pass


def forget_old_keys():
    try:
        import winreg
    except ImportError:
        return
    for key in OLD_KEYS:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
        except OSError:
            pass


def forget_registry():
    try:
        import winreg
    except ImportError:
        return
    for key in (APPS, REGISTRY, *OLD_KEYS):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
        except OSError:
            pass
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, "Sahab")  # التشغيل مع Windows
    except OSError:
        pass


def remove_shortcuts():
    script = ("foreach ($place in 'Desktop','Programs') { "
              "Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath($place)) 'Powerful Download.lnk'),"
              "(Join-Path ([Environment]::GetFolderPath($place)) 'Powerful Download PD7.lnk') -ErrorAction SilentlyContinue }")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30, capture_output=True)
    except (OSError, subprocess.SubprocessError):
        pass


def delete_command(exe):
    """أمر يحذف ملف البرنامج بعد خروجه، ثم المجلد فقط إن كان فارغاً."""
    return (f'/d /c "(for /l %i in (1,1,30) do @if exist "{exe}" '
            f'(ping -n 2 127.0.0.1 >nul & del /f /q "{exe}" >nul 2>&1)) & rmdir "{os.path.dirname(exe)}" 2>nul"')


def writable(folder):
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def delete_later(exe):
    """يطلق أمر الحذف، بصلاحية المسؤول إن لزم. يعيد False إن رفض المستخدم."""
    if "%" in exe:  # قد يفسرها cmd كمتغير فيحذف شيئاً آخر
        return False
    command = os.environ.get("ComSpec") or "cmd.exe"
    try:
        if writable(os.path.dirname(exe)):
            subprocess.Popen(f'"{command}" {delete_command(exe)}', cwd=tempfile.gettempdir(),
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return True
        import ctypes
        run = ctypes.windll.shell32.ShellExecuteW
        return run(None, "runas", command, delete_command(exe), tempfile.gettempdir(), 0) > 32
    except (ImportError, AttributeError, OSError):
        return False


def delete_user_data():
    """الإعدادات وقائمة التحميلات ونسخة الإضافة. لا يمس الملفات المحمّلة."""
    home = os.path.expanduser("~")
    for name in (".sahab_downloads.json", ".sahab_config.json", ".powerful_download_error.log", ".pd7_error.log"):
        try:
            os.remove(os.path.join(home, name))
        except OSError:
            pass
    local = os.environ.get("LOCALAPPDATA")
    if local:
        for name in ("PowerfulDownload", "PD7"):
            shutil.rmtree(os.path.join(local, name), ignore_errors=True)


def uninstall(close_running):
    """يُستدعى من قائمة البرامج في Windows. يعيد True إذا أُلغي التثبيت."""
    root = tk.Tk()
    root.withdraw()
    title = T("إلغاء التثبيت")
    exe, installed = sys.executable, installed_target()
    try:
        # لا نحذف إلا النسخة المثبتة، وليس ملف البناء أو Python
        if not (getattr(sys, "frozen", False) and installed and same_file(exe, installed)):
            return False
        if not messagebox.askyesno(title, T("هل تريد إلغاء تثبيت البرنامج؟"), parent=root):
            return False
        data = messagebox.askyesno(title, T("هل تريد حذف الإعدادات وقائمة التحميلات أيضاً؟ الملفات المحمّلة تبقى"),
                                   default="no", parent=root)
        if not (close_running() and delete_later(exe)):
            messagebox.showerror(title, T("تعذر إلغاء التثبيت. أغلق البرنامج ثم وافق على طلب Windows"), parent=root)
            return False
        remove_shortcuts()
        local = os.environ.get("LOCALAPPDATA")
        if local:  # أدوات الفيديو التي نزّلها البرنامج
            for name in ("PowerfulDownload", "PD7"):
                shutil.rmtree(os.path.join(local, name, "tools"), ignore_errors=True)
                shutil.rmtree(os.path.join(local, name, "ytdlp"), ignore_errors=True)
                shutil.rmtree(os.path.join(local, name, "torrents"), ignore_errors=True)
        forget_registry()
        if data:
            delete_user_data()
        messagebox.showinfo(title, T("تم إلغاء التثبيت. احذف الإضافة من المتصفح أيضاً"), parent=root)
        return True
    finally:
        root.destroy()


class Installer:
    """يُضاف إلى App."""
    install_path = None

    def offer_install(self, skipped):
        """skipped: ما يُنفذ إذا اختار المستخدم عدم التثبيت."""
        win, body = self.popup_window(T("تثبيت البرنامج"))
        back, field, text = self.palette()
        installed = installed_target()
        # التثبيت بالاسم القديم يُنقل إلى الاسم الجديد
        first = installed or default_target()
        if installed and any(same_file(installed, p) for p in legacy_targets()):
            first = upgraded(installed)  # ننتقل إلى الاسم الجديد
        chosen = tk.StringVar(value=first)

        def label(parent, **options):
            widget = tk.Label(parent, bg=back, fg=text, wraplength=self.px(430), **options)
            widget.pack(pady=3)
            return widget

        if installed:
            tk.Label(body, text=T("البرنامج مثبت بالفعل"), bg=back, fg="#ff6b5e").pack(pady=3)
            label(body, text=installed)
        label(body, text=T("مكان التثبيت"))
        label(body, textvariable=chosen)

        def browse():
            folder = filedialog.askdirectory(parent=win, title=T("اختيار مجلد آخر"))
            if folder:
                chosen.set(target_in(folder))

        pick = tk.Frame(body, bg=back)
        pick.pack(pady=2)
        ttk.Button(pick, text=T("اختيار مجلد آخر"), command=browse).pack(side="left", padx=4)
        ttk.Button(pick, text=T("المسار التلقائي"), command=lambda: chosen.set(default_target())).pack(side="left", padx=4)
        desktop, menu = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        for variable, value in ((desktop, "إنشاء اختصار على سطح المكتب"), (menu, "إضافة إلى قائمة ابدأ")):
            ttk.Checkbutton(body, text=T(value), variable=variable).pack(anchor="e" if RTL else "w", pady=2)

        def install():
            target = chosen.get()
            steps = [("جاري نسخ ملفات البرنامج", lambda: install_program(target))]
            if desktop.get():
                steps.append(("جاري إنشاء اختصار على سطح المكتب", lambda: make_shortcut("Desktop", target)))
            if menu.get():
                steps.append(("جاري الإضافة إلى قائمة ابدأ", lambda: make_shortcut("Programs", target)))
            self.run_install(win, body, target, steps, later)

        def later():
            win.destroy()
            skipped()

        def open_installed():
            self.install_path, self.restart = installed, True
            win.destroy()
            self.close()

        # دون أسماء لاتينية ولا نقاط ختامية: Tk يخلط ترتيبها في السطر العربي
        label(body, text=T("يتصل البرنامج بالإنترنت للتحديثات وأدوات الفيديو، ولا يجمع بياناتك"))
        label(body, text=T("يمكن إيقاف التحديث التلقائي من الإعدادات"))
        row = tk.Frame(body, bg=back)
        row.pack(pady=8)
        ttk.Button(row, text=T("تحديث") if installed else T("تثبيت"), style="Accent.TButton",
                   command=install).pack(side="left", padx=4)
        if installed:
            ttk.Button(row, text=T("فتح المثبت"), command=open_installed).pack(side="left", padx=4)
        ttk.Button(row, text=T("ليس الآن"), command=later).pack(side="left", padx=4)
        win.protocol("WM_DELETE_WINDOW", later)
        win.update_idletasks()
        x = max(0, (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2)
        win.geometry(f"+{x}+{self.px(40)}")

    def run_install(self, win, body, target, steps, later):
        """ينفذ خطوات التثبيت واحدة بعد الأخرى مع عرض التقدم."""
        for child in body.winfo_children():
            child.destroy()
        back, field, text = self.palette()
        win.protocol("WM_DELETE_WINDOW", lambda: None)  # لا إغلاق أثناء التثبيت
        title = tk.StringVar(value=T("جاري تثبيت البرنامج"))
        current = tk.StringVar(value="")
        tk.Label(body, textvariable=title, bg=back, fg=text).pack(pady=4)
        meter = ttk.Progressbar(body, style="App.Horizontal.TProgressbar", length=self.px(380),
                                maximum=len(steps))
        meter.pack(pady=6)
        tk.Label(body, textvariable=current, bg=back, fg=text, wraplength=self.px(430)).pack(pady=4)
        failed = []

        old = [p for p in legacy_targets() if os.path.isfile(p) and not same_file(p, target)]

        def finish():
            remember_target(target)
            register_uninstall(target, self.version)
            self.cfg.pop("guide_version", None)  # يظهر دليل الإضافة في أول فتح بعد كل تثبيت
            self.store()
            forget_old_keys()
            for path in old:  # تُحذف النسخة القديمة (قد يطلب Windows الموافقة)
                delete_later(path)
            meter.config(value=len(steps))
            title.set(T("اكتمل التثبيت"))
            current.set(T("تعذر إنشاء أحد الاختصارات") if failed else T("البرنامج جاهز للاستخدام"))

            def start():
                self.install_path, self.restart = target, True
                win.destroy()
                self.close()

            def leave():
                self.autostart()  # التشغيل مع Windows يشير إلى النسخة المثبتة
                win.destroy()
                self.close()

            row = tk.Frame(body, bg=back)
            row.pack(pady=8)
            ttk.Button(row, text=T("فتح البرنامج"), style="Accent.TButton", command=start).pack(side="left", padx=4)
            ttk.Button(row, text=T("إغلاق"), command=leave).pack(side="left", padx=4)
            win.protocol("WM_DELETE_WINDOW", leave)

        def stop():
            title.set(T("تعذر التثبيت. أغلق البرنامج ثم وافق على طلب Windows"))
            current.set("")

            def close():
                later()

            ttk.Button(body, text=T("إغلاق"), command=close).pack(pady=8)
            win.protocol("WM_DELETE_WINDOW", close)

        def run(index):
            if index == len(steps):
                finish()
                return
            label, work = steps[index]
            current.set(T(label))
            meter.config(value=index + 0.3)
            result = []
            # العمل في خيط منفصل حتى لا تتجمد النافذة
            worker = threading.Thread(target=lambda: result.append(work()), daemon=True)
            worker.start()

            def wait():
                if worker.is_alive():
                    self.after(100, wait)
                elif not (result and result[0]):
                    if index == 0:
                        stop()
                    else:
                        failed.append(label)
                        run(index + 1)
                else:
                    run(index + 1)

            self.after(900, wait)  # مهلة قصيرة لتُقرأ كل خطوة

        run(0)
