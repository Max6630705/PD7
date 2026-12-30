# Powerful Download - الإعدادات: قواعد الشبكة ونافذة الخيارات واختيار الخط.
import base64, ctypes, fnmatch, os, time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font as tkfont
from urllib.parse import urlsplit, quote
from urllib.request import Request, urlopen, build_opener, install_opener, ProxyHandler

from lang import T, LANGS, RTL

TYPES = ("3gp 7z aac ace aif apk arj asf avi bin bz2 doc docx exe gz gzip img iso lzh m4a m4v mkv mov "
         "mp3 mp4 mpeg mpg msi msu ogg ogv pdf ppt pptx rar rm tar tif tiff wav webm wma wmv xls xlsx z zip")
EXCLUDED = "*.update.microsoft.com download.windowsupdate.com *.download.windowsupdate.com"
AGENT = "PowerfulDownload/1.0"
DEFAULTS = {"types": TYPES, "excluded": EXCLUDED, "folders": {}, "duplicate": "ask", "agent": AGENT,
            "hosts": "", "proxy_mode": "system", "proxy_user": "", "proxy_pass": "", "logins": [],
            "sound_done": "", "sound_error": "", "family": "Segoe UI", "bold": False}
NET = dict(DEFAULTS)


class Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("data", ctypes.POINTER(ctypes.c_char))]


def dpapi(function, data):
    """تشفير Windows المرتبط بحساب المستخدم."""
    buffer = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    result = Blob()
    call = getattr(ctypes.windll.crypt32, function)
    if not call(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(result)):
        raise OSError("DPAPI")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.windll.kernel32.LocalFree(result.data)


def seal(text):
    if not text:
        return ""
    if os.name == "nt":
        return "w:" + base64.b64encode(dpapi("CryptProtectData", text.encode())).decode()
    return "b:" + base64.b64encode(text.encode()).decode()


def unseal(value):
    try:
        data = base64.b64decode(value[2:])
        if value.startswith("w:"):
            data = dpapi("CryptUnprotectData", data)
        return data.decode()
    except (OSError, ValueError, AttributeError):
        return ""


def host_of(url):
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def captured(url):
    """هل نلتقط هذا التحميل التلقائي من المتصفح؟"""
    host = host_of(url)
    if any(fnmatch.fnmatch(host, p.lower()) for p in NET["excluded"].split()):
        return False
    ext = os.path.splitext(urlsplit(url).path)[1][1:].lower()
    return not ext or ext in NET["types"].lower().split()


def connections_for(url, default):
    host = host_of(url)
    for line in NET["hosts"].splitlines():
        name, _, count = line.partition("=")
        if name.strip().lower() == host and count.strip().isdigit():
            return max(1, min(16, int(count)))
    return default


def request(url, headers=None, timeout=30):
    h = {"User-Agent": NET["agent"] or AGENT, "Accept-Encoding": "identity"}
    h.update(headers or {})
    req = Request(url, headers=h)
    for login in NET["logins"]:
        if login["host"].lower() == host_of(url):
            token = f"{login['user']}:{unseal(login['password'])}".encode()
            # لا تُرسل كلمة المرور عند إعادة التوجيه إلى موقع آخر
            req.add_unredirected_header("Authorization", "Basic " + base64.b64encode(token).decode())
            break
    return urlopen(req, timeout=timeout)


def proxy_url():
    """None = إعدادات النظام، "" = بدون، وإلا العنوان اليدوي."""
    mode = NET["proxy_mode"]
    if mode == "system":
        return None
    address = NET.get("proxy", "").strip()
    if mode == "none" or not address:
        return ""
    if "://" not in address:
        address = "http://" + address
    if NET["proxy_user"]:
        scheme, rest = address.split("://", 1)
        login = f"{quote(NET['proxy_user'], safe='')}:{quote(unseal(NET['proxy_pass']), safe='')}"
        address = f"{scheme}://{login}@{rest}"
    return address


def set_network(cfg):
    NET.update(cfg)
    url = proxy_url()
    handler = ProxyHandler() if url is None else ProxyHandler({"http": url, "https": url} if url else {})
    install_opener(build_opener(handler))


def play(key):
    if os.name != "nt":
        return
    import winsound
    path = NET.get(key, "")
    if path and os.path.isfile(path):
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
    elif key == "sound_done":
        winsound.MessageBeep()
    else:
        winsound.MessageBeep(winsound.MB_ICONHAND)


START, END = ("e", "w") if RTL else ("w", "e")


class Dialogs:
    """يُضاف إلى App."""

    def palette(self):
        return (("#202327", "#2a2e34", "#e6e8eb") if self.cfg["dark"] else ("#f3f4f6", "white", "#111827"))

    def window(self, title):
        win = tk.Toplevel(self, bg=self.palette()[0], padx=10, pady=10)
        win.title(T(title))
        win.transient(self)
        win.grab_set()
        self.after_idle(self.title_bar, win)
        win.bind("<Map>", lambda e: e.widget is win and self.after(100, lambda: self.title_bar(win)), add="+")
        return win

    def apply_fonts(self):
        size, family = self.cfg["font"], self.cfg["family"]
        weight = "bold" if self.cfg["bold"] else "normal"
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            tkfont.nametofont(name).configure(family=family, size=size, weight=weight)
        return (family, size, weight)

    def choose_font(self):
        win = self.window("الخط")
        back, field, text = self.palette()
        installed = {f for f in tkfont.families(self) if not f.startswith("@")}
        # خطوط واضحة بالعربية واللاتينية أولاً
        good = [f for f in ("Segoe UI", "Tahoma", "Arial", "Calibri", "Dubai", "Sakkal Majalla",
                            "Simplified Arabic", "Traditional Arabic", "Times New Roman", "Verdana") if f in installed]
        family, size, bold = self.cfg["family"], self.cfg["font"], self.cfg["bold"]
        every = tk.BooleanVar(value=family not in good)

        def column(number, title, width):
            ttk.Label(win, text=T(title)).grid(row=0, column=number, sticky=START, padx=4)
            frame = ttk.Frame(win)
            frame.grid(row=1, column=number, padx=4, pady=4, sticky="ns")
            box = tk.Listbox(frame, width=width, height=9, exportselection=False, activestyle="none",
                             bg=field, fg=text, selectbackground="#56606e", selectforeground="white",
                             relief="flat", highlightthickness=1, highlightbackground="#4a5059")
            scroll = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
            box.configure(yscrollcommand=scroll.set)
            box.pack(side="left", fill="y")
            scroll.pack(side="left", fill="y")
            return box

        names_box = column(0, "نوع الخط", 26)
        styles_box = column(1, "النمط", 10)
        sizes_box = column(2, "حجم الخط", 6)
        styles, sizes, names = [False, True], list(range(8, 19)), []
        styles_box.insert("end", T("عادي"), T("عريض"))
        sizes_box.insert("end", *sizes)
        sample = tk.Label(win, text="Powerful Download\nAaBbCc ÆØÅ 0123456789", bg=field, fg=text,
                          width=34, height=4)
        sample.grid(row=3, column=0, columnspan=3, sticky="ew", padx=4, pady=8)

        def mark(box, index):
            box.selection_clear(0, "end")
            box.selection_set(index)
            box.see(index)

        def chosen(box, values, current):
            picked = box.curselection()
            return values[picked[0]] if picked else current

        def current():
            return (chosen(names_box, names, family), chosen(sizes_box, sizes, size),
                    chosen(styles_box, styles, bold))

        def preview(*_):
            f, s, b = current()
            sample.config(font=(f, s, "bold" if b else "normal"))

        def fill(selected):
            names[:] = sorted(installed) if every.get() else list(good)
            if selected not in names:
                names.insert(0, selected)
            names_box.delete(0, "end")
            names_box.insert("end", *names)
            mark(names_box, names.index(selected))

        fill(family)
        mark(styles_box, styles.index(bold))
        mark(sizes_box, sizes.index(size) if size in sizes else 2)
        for box in (names_box, styles_box, sizes_box):
            box.bind("<<ListboxSelect>>", preview)
        ttk.Checkbutton(win, text=T("كل الخطوط"), variable=every,
                        command=lambda: (fill(current()[0]), preview())).grid(row=2, column=0, sticky=START, padx=4)
        preview()

        def save():
            f, s, b = current()
            self.cfg.update(family=f, font=s, bold=b)
            self.changed()
            win.destroy()

        def reset():
            fill("Segoe UI")
            mark(styles_box, 0)
            mark(sizes_box, sizes.index(10))
            preview()

        row = ttk.Frame(win)
        row.grid(row=4, column=0, columnspan=3)
        for label, command, style in (("حفظ", save, "Accent.TButton"), ("الافتراضي", reset, "TButton"),
                                      ("إلغاء", win.destroy, "TButton")):
            ttk.Button(row, text=T(label), command=command, style=style).pack(side="left", padx=4)

    def changed(self):
        """يطبق الإعدادات ويحفظها ويحدث القوائم."""
        self.apply()
        self.style()
        self.reflow()
        self.store()
        self.build_menus()
        self.autostart()

    def options(self):
        win = self.window("الخيارات")
        book = ttk.Notebook(win)
        pages = []
        savers = []
        cfg = self.cfg

        def page(title):
            # كل تبويب قابل للتمرير حتى لا يخرج عن الشاشات الصغيرة
            outer = ttk.Frame(book)
            book.add(outer, text=T(title))
            canvas = tk.Canvas(outer, bg=self.palette()[0], highlightthickness=0)
            bar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
            bar.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)
            canvas.configure(yscrollcommand=bar.set)
            frame = ttk.Frame(canvas, padding=12)
            item = canvas.create_window(0, 0, window=frame, anchor="nw")
            frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=(0, 0, e.width, e.height)))
            canvas.bind("<Configure>", lambda e: canvas.itemconfigure(item, width=e.width))
            pages.append((canvas, frame))
            return frame

        def label(parent, text):
            ttk.Label(parent, text=T(text) if text else "", wraplength=self.px(520)).pack(anchor=START, pady=(8, 2))

        def check(parent, text, key):
            var = tk.BooleanVar(value=cfg[key])
            ttk.Checkbutton(parent, text=T(text), variable=var).pack(anchor=START, pady=3)
            savers.append(lambda: cfg.update({key: var.get()}))

        def entry(parent, text, key, show=""):
            label(parent, text)
            var = tk.StringVar(value=str(cfg.get(key, "")))
            ttk.Entry(parent, textvariable=var, width=60, show=show).pack(fill="x")
            savers.append(lambda: cfg.update({key: var.get().strip()}))
            return var

        def number(parent, text, key, low, high):
            var = entry(parent, text, key)
            savers[-1] = lambda: cfg.update({key: max(low, min(high, int(var.get())))})

        def area(parent, text, value, height=4):
            label(parent, text)
            box = tk.Text(parent, height=height, width=60, wrap="word", font="TkDefaultFont", bg=self.palette()[1],
                          fg=self.palette()[2], insertbackground=self.palette()[2])
            box.insert("1.0", value)
            box.pack(fill="x")
            return box

        def radios(parent, key, choices):
            var = tk.StringVar(value=cfg[key])
            for value, text in choices:
                ttk.Radiobutton(parent, text=T(text), value=value, variable=var).pack(anchor=START, pady=2)
            savers.append(lambda: cfg.update({key: var.get()}))

        def browse(parent, var, folder=True):
            def pick():
                path = (filedialog.askdirectory(parent=win) if folder else
                        filedialog.askopenfilename(parent=win, filetypes=[("WAV", "*.wav")]))
                if path:
                    var.set(os.path.normpath(path))
            ttk.Button(parent, text=T("استعراض"), command=pick).pack(side="left", padx=4)

        # عام
        p = page("عام")
        check(p, "التشغيل مع Windows", "autostart")
        check(p, "مراقبة الحافظة", "watch")
        check(p, "الوضع الداكن", "dark")
        label(p, "اللغة")
        language = tk.StringVar(value=LANGS[cfg["lang"]])
        ttk.Combobox(p, textvariable=language, values=list(LANGS.values()), state="readonly").pack(anchor=START)
        old_lang = cfg["lang"]
        savers.append(lambda: cfg.update(lang=next(k for k, v in LANGS.items() if v == language.get())))
        ttk.Button(p, text=T("الخط") + "…", command=lambda: (win.destroy(), self.choose_font())).pack(
            anchor=START, pady=10)

        # أنواع الملفات
        p = page("أنواع الملفات")
        types = area(p, "الأنواع التي تُلتقط تلقائياً من المتصفح", cfg["types"], 6)
        excluded = area(p, "مواقع لا يُلتقط منها (مثل *.example.com)", cfg["excluded"])
        savers.append(lambda: cfg.update(types=" ".join(types.get("1.0", "end").split()),
                                         excluded=" ".join(excluded.get("1.0", "end").split())))

        def defaults():
            for box, value in ((types, TYPES), (excluded, EXCLUDED)):
                box.delete("1.0", "end")
                box.insert("1.0", value)

        ttk.Button(p, text=T("الافتراضي"), command=defaults).pack(anchor=START, pady=8)

        # حفظ إلى
        p = page("حفظ إلى")
        label(p, "مجلد الحفظ")
        row = ttk.Frame(p)
        row.pack(fill="x")
        folder = tk.StringVar(value=cfg["folder"])
        ttk.Entry(row, textvariable=folder, width=50).pack(side="left", fill="x", expand=True)
        browse(row, folder)
        savers.append(lambda: cfg.update(folder=folder.get().strip() or cfg["folder"]))
        check(p, "فرز الملفات في مجلدات حسب النوع", "sort_folders")
        label(p, "مجلد خاص لكل تصنيف (فارغ = المجلد العام)")
        per = {}
        for name in ("برامج", "مضغوطة", "مستندات", "فيديو", "صوت"):
            row = ttk.Frame(p)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=T(name), width=14).pack(side="left")
            per[name] = tk.StringVar(value=cfg["folders"].get(name, ""))
            ttk.Entry(row, textvariable=per[name], width=40).pack(side="left", fill="x", expand=True)
            browse(row, per[name])
        savers.append(lambda: cfg.update(folders={k: v.get().strip() for k, v in per.items() if v.get().strip()}))

        # التحميلات
        p = page("التحميلات")
        check(p, "نافذة اكتمال التنزيل", "popup")
        label(p, "عند إضافة رابط موجود")
        radios(p, "duplicate", (("ask", "اسألني"), ("add", "أضفه مرة أخرى"), ("skip", "تجاهله")))
        entry(p, "هوية المتصفح (User-Agent)", "agent")

        # الاتصال
        p = page("الاتصال")
        number(p, "الاتصالات لكل ملف (1-16)", "connections", 1, 16)
        number(p, "التحميلات المتزامنة (1-10)", "active", 1, 10)
        number(p, "حد السرعة KB/s (0 = بلا حد)", "limit", 0, 10**7)
        hosts = area(p, "اتصالات خاصة بموقع (سطر لكل موقع: example.com=2)", cfg["hosts"])
        savers.append(lambda: cfg.update(hosts=hosts.get("1.0", "end").strip()))

        # البروكسي
        p = page("البروكسي")
        radios(p, "proxy_mode", (("none", "بدون بروكسي"), ("system", "إعدادات النظام"), ("manual", "يدوياً")))
        entry(p, "العنوان (http://host:port)", "proxy")
        entry(p, "اسم المستخدم", "proxy_user")
        label(p, "كلمة المرور")
        secret = tk.StringVar(value=unseal(cfg["proxy_pass"]))
        ttk.Entry(p, textvariable=secret, show="•").pack(fill="x")
        savers.append(lambda: cfg.update(proxy_pass=seal(secret.get())))

        # دخول المواقع
        p = page("دخول المواقع")
        logins = [dict(x) for x in cfg["logins"]]
        listing = tk.Listbox(p, height=6, bg=self.palette()[1], fg=self.palette()[2])
        listing.pack(fill="x")

        def refresh():
            listing.delete(0, "end")
            listing.insert("end", *[f"{x['host']}  —  {x['user']}" for x in logins])

        fields = []
        for text, show in (("الموقع", ""), ("اسم المستخدم", ""), ("كلمة المرور", "•")):
            label(p, text)
            fields.append(tk.StringVar())
            ttk.Entry(p, textvariable=fields[-1], show=show).pack(fill="x")

        def add():
            site, user, password = (v.get().strip() for v in fields)
            site = host_of(site if "://" in site else "http://" + site)
            if site and user:
                logins[:] = [x for x in logins if x["host"] != site]
                logins.append({"host": site, "user": user, "password": seal(password)})
                for v in fields:
                    v.set("")
                refresh()

        def delete():
            for i in reversed(listing.curselection()):
                del logins[i]
            refresh()

        row = ttk.Frame(p)
        row.pack(anchor=START, pady=8)
        ttk.Button(row, text=T("إضافة"), command=add).pack(side="left", padx=4)
        ttk.Button(row, text=T("حذف"), command=delete).pack(side="left", padx=4)
        savers.append(lambda: cfg.update(logins=logins))
        refresh()

        # الأصوات
        p = page("الأصوات")
        check(p, "صوت عند الاكتمال", "sound")
        for text, key in (("صوت الاكتمال (ملف wav، فارغ = صوت Windows)", "sound_done"),
                          ("صوت الخطأ (ملف wav)", "sound_error")):
            label(p, text)
            row = ttk.Frame(p)
            row.pack(fill="x")
            var = tk.StringVar(value=cfg[key])
            ttk.Entry(row, textvariable=var, width=45).pack(side="left", fill="x", expand=True)
            browse(row, var, folder=False)

            def test(k=key, v=var):
                NET[k] = v.get()
                play(k)

            ttk.Button(row, text=T("تجربة"), command=test).pack(side="left")
            savers.append(lambda k=key, v=var: cfg.update({k: v.get().strip()}))

        def save():
            before = dict(cfg)
            try:
                for apply in savers:
                    apply()
            except (ValueError, OSError):
                cfg.clear()
                cfg.update(before)
                return messagebox.showerror(T("خطأ"), T("قيمة غير صحيحة"), parent=win)
            self.changed()
            win.destroy()
            if cfg["lang"] != old_lang:
                self.apply_language(cfg["lang"])

        row = ttk.Frame(win)
        row.pack(side="bottom", pady=(10, 0))
        book.pack(fill="both", expand=True)
        win.update_idletasks()
        width = max(int(frame.winfo_reqwidth()) for _, frame in pages)
        height = min(max(int(frame.winfo_reqheight()) for _, frame in pages), int(win.winfo_screenheight() * 0.6))
        for canvas, _ in pages:
            canvas.configure(width=width, height=height)

        def wheel(event):
            canvas, frame = pages[book.index("current")]
            if frame.winfo_reqheight() > canvas.winfo_height():
                canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

        win.bind("<MouseWheel>", wheel)
        ttk.Button(row, text=T("حفظ"), style="Tool.TButton", command=save).pack(side="left", padx=4)
        ttk.Button(row, text=T("إلغاء"), style="Tool.TButton", command=win.destroy).pack(side="left", padx=4)
