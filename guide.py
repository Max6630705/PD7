"""دليل مصوّر لإضافة المتصفح: يكتشف المتصفحات، ويجهّز مجلد الإضافة، ويرسم الخطوات."""
import os
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import ttk

from lang import T, RTL

# الاسم، الملف التنفيذي داخل مجلدات البرامج، صفحة الإضافات، مجلد الإضافة
BROWSERS = (
    ("Chrome", r"Google\Chrome\Application\chrome.exe", "chrome://extensions", "browser_extension"),
    ("Edge", r"Microsoft\Edge\Application\msedge.exe", "edge://extensions", "browser_extension"),
    ("Brave", r"BraveSoftware\Brave-Browser\Application\brave.exe", "brave://extensions", "browser_extension"),
    ("Firefox", r"Mozilla Firefox\firefox.exe", "about:debugging#/runtime/this-firefox", "firefox_extension"),
)


def installed_browsers():
    roots = [os.environ.get(k) for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    found = []
    for name, tail, page, folder in BROWSERS:
        for root in roots:
            path = os.path.join(root, *tail.split("\\")) if root else ""
            if path and os.path.isfile(path):
                found.append((name, path, page, folder))
                break
    return found


def extension_folder(folder):
    """ينسخ الإضافة إلى مكان ثابت، حتى لا تتعطل إن نُقل مجلد البرنامج أو حُذف."""
    source = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), folder)
    root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    target = os.path.join(root, "PowerfulDownload", folder)
    if not os.path.isdir(source):
        return target if os.path.isdir(target) else None
    try:
        shutil.copytree(source, target, dirs_exist_ok=True)
    except OSError:
        return source
    return target


class Guide:
    """يُضاف إلى App."""
    guide_window = None

    def extension_guide(self):
        if self.guide_window and self.guide_window.winfo_exists():
            self.guide_window.lift()
            return
        win, body = self.popup_window(T("إضافة المتصفح"))
        self.guide_window = win
        win.attributes("-topmost", False)
        win.transient(self)
        win.lift()
        win.focus_force()
        back, field, text = self.palette()
        small = (self.cfg["family"], max(8, self.cfg["font"] - 1))

        def label(parent, value, **options):
            options.setdefault("wraplength", self.px(440))
            options.setdefault("font", small)
            return tk.Label(parent, text=value, bg=back, fg=text, **options)

        label(body, T("أضف البرنامج إلى متصفحك ليلتقط التحميلات، بثلاث خطوات")).pack(pady=(2, 6))
        steps = tk.Frame(body, bg=back)
        steps.pack()
        for number, caption, draw in (
                (1, "افتح صفحة الإضافات من الزر أدناه", self.draw_address),
                (2, "فعّل وضع المطوّر", self.draw_toggle),
                (3, "حمّل الإضافة واختر مجلدها", self.draw_load)):
            card = tk.Frame(steps, bg=back)
            card.pack(side="right" if RTL else "left", padx=5, anchor="n")
            canvas = tk.Canvas(card, width=self.px(140), height=self.px(76), bg=field, highlightthickness=0)
            canvas.pack()
            draw(canvas, self.px(140), self.px(76))
            label(card, f"{number}\n{T(caption)}", wraplength=self.px(138), justify="center").pack(pady=4)

        state = tk.StringVar(value="")
        row = tk.Frame(body, bg=back)
        row.pack(pady=(6, 2))
        found = installed_browsers()
        for name, path, page, folder in found:
            ttk.Button(row, text=f"{T('فتح')} {name}", style="Mini.Accent.TButton",
                       command=lambda p=path, u=page, f=folder, n=name: self.open_browser(n, p, u, f, state)
                       ).pack(side="right" if RTL else "left", padx=4)
        if not found:
            label(body, T("لم أجد متصفحاً مدعوماً على هذا الجهاز")).pack()

        def copy_folder():
            path = extension_folder("browser_extension")
            self.copy_text(path, state, T("نُسخ مسار المجلد"))

        more = tk.Frame(body, bg=back)
        more.pack(pady=4)
        ttk.Button(more, text=T("نسخ مسار المجلد"), command=copy_folder, style="Mini.TButton").pack(side="right", padx=4)
        ttk.Button(more, text=T("إغلاق"), command=win.destroy, style="Mini.TButton").pack(side="right", padx=4)
        tk.Label(body, textvariable=state, bg=back, fg=text, wraplength=self.px(440), font=small).pack()
        self.center(win)

    def copy_text(self, value, state, message):
        if not value:
            state.set(T("لم أجد مجلد الإضافة. أعد بناء البرنامج بملف build.bat"))
            return
        self.clipboard_clear()
        self.clipboard_append(value)
        self.last_clip = value  # حتى لا تلتقطه مراقبة الحافظة
        state.set(f"{message}\n{value}")

    def open_browser(self, name, path, page, folder, state):
        target = extension_folder(folder)
        try:
            subprocess.Popen([path])
        except OSError as e:
            state.set(str(e))
            return
        self.copy_text(page, state, T("نُسخ عنوان الصفحة، الصقه في شريط العنوان"))
        if name == "Firefox":
            state.set(state.get() + "\n" + T("في Firefox اختر Load Temporary Add-on ثم ملف manifest.json. تزول عند إغلاقه."))
        elif target:
            state.set(state.get() + "\n" + T("مجلد الإضافة (الخطوة 3)") + f"\n{target}")

    # رسوم توضيحية مبسطة
    def draw_address(self, c, w, h):
        c.create_rectangle(8, h * 0.32, w - 8, h * 0.66, outline="#9aa3af", width=1)
        c.create_text(w / 2, h * 0.49, text="chrome://extensions", font=("Segoe UI", 8), fill=self.palette()[2])
        c.create_text(w / 2, h * 0.84, text="Ctrl+L  Ctrl+V  Enter", font=("Segoe UI", 8), fill="#ff6b5e")

    def draw_toggle(self, c, w, h):
        c.create_text(w / 2, h * 0.24, text="Developer mode", font=("Segoe UI", 8), fill=self.palette()[2])
        left, right, r, y = w * 0.43, w * 0.57, h * 0.11, h * 0.66
        c.create_line(left, y, right, y, width=r * 2, capstyle="round", fill="#5cc48d")
        c.create_oval(right - r, y - r, right + r, y + r, fill="white", outline="")
        c.create_oval(left - r * 2, y - r * 2.2, right + r * 2, y + r * 2.2, outline="#ff6b5e", width=2)

    def draw_load(self, c, w, h):
        c.create_rectangle(w * 0.18, h * 0.14, w * 0.82, h * 0.42, outline="#ff6b5e", width=2)
        c.create_text(w / 2, h * 0.28, text="Load unpacked", font=("Segoe UI", 8), fill=self.palette()[2])
        x, y = w * 0.36, h * 0.48
        c.create_polygon(x, y, x + w * 0.10, y, x + w * 0.14, y + h * 0.08, x + w * 0.28, y + h * 0.08,
                         x + w * 0.28, y + h * 0.28, x, y + h * 0.28, fill="#e8b84a", outline="")
        c.create_text(w / 2, h * 0.95, text="browser_extension", font=("Segoe UI", 8), fill=self.palette()[2], anchor="s")
