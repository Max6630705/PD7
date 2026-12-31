# Powerful Download - نافذة معلومات التحميل (قبل البدء) ونافذة بيانات التحميل (أثناءه). MIT
import os, re, shutil
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from lang import T
from settings import proxy_url

WAIT = "جارٍ جلب معلومات الفيديو…"


def fsize(f, duration):
    return int(f.get("filesize") or f.get("filesize_approx") or (f.get("tbr") or 0) * 125 * (duration or 0))


def video_choices(info, merge):
    """الجودات المتاحة. merge = وجود FFmpeg لدمج الصوت مع الصورة."""
    duration = info.get("duration")
    none = (None, "none")
    formats = info.get("formats") or []
    sound = [f for f in formats if f.get("vcodec") == "none" and f.get("acodec") not in none]
    audio = max(sound, key=lambda f: (f.get("ext") == "m4a", f.get("abr") or f.get("tbr") or 0), default=None)
    heights = {}
    for f in formats:
        whole = f.get("acodec") not in none
        if f.get("height") and f.get("vcodec") != "none" and (merge or whole):
            heights.setdefault(f["height"], []).append(f)
    result = []
    for h in sorted(heights, reverse=True):
        # رابط مباشر أفضل من البث المجزأ، وحتى 1080 نفضل H.264 لأنه يعمل على كل مشغل
        best = max(heights[h], key=lambda f: (str(f.get("protocol", "")).startswith("http"),
                                               h <= 1080 and str(f.get("vcodec", "")).startswith("avc1"),
                                               f.get("tbr") or 0))
        fallback = f"/bv*[height<={h}]+ba/b[height<={h}]"
        label = f"{h}p" + (" 4K" if h >= 2160 else " HD" if h >= 720 else "")
        if best.get("acodec") in none and audio:
            result.append({"label": label, "fmt": f"{best['format_id']}+{audio['format_id']}" + fallback,
                           "tag": f"{h}p", "size": fsize(best, duration) + fsize(audio, duration),
                           "containers": ["mp4", "mkv"] if h <= 1080 else ["mkv", "mp4"]})
        else:
            result.append({"label": label, "fmt": best["format_id"] + fallback, "tag": f"{h}p",
                           "size": fsize(best, duration), "containers": [best.get("ext") or "mp4"]})
    if audio:
        for ext in ["m4a"] * (audio.get("ext") == "m4a") + ["mp3"] * bool(merge):
            result.append({"label": f"{T('صوت فقط')} {ext.upper()}", "fmt": f"{audio['format_id']}/ba",
                           "tag": "audio", "size": fsize(audio, duration), "containers": [ext]})
    if not result:
        result.append({"label": T("أفضل جودة"), "fmt": "", "tag": "best", "size": 0, "containers": ["mp4"]})
    return result


def clean(name):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(". ")[:100] or "video"


def fetch_info(url):
    import engine
    yt_dlp = engine.load()
    options = {"quiet": True, "noplaylist": True, "no_warnings": True}
    if proxy_url() is not None:
        options["proxy"] = proxy_url()
    with yt_dlp.YoutubeDL(options) as ydl:
        return ydl.extract_info(url, download=False)


class Panels:
    """يُضاف إلى App. يحتاج: tasks, cfg, events, new_task, default_video_folder."""

    def popup_window(self, title):
        win = tk.Toplevel(self, bg=self.palette()[0])
        win.title(title)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.lift()
        win.focus_force()
        # شعار مصغر أعلى النافذة، ثم جسم النافذة
        head = tk.Frame(win, bg="#3c4149")
        head.pack(fill="x")
        self.mini_logo = self.mini_logo or tk.PhotoImage(data=self.logo_data)
        tk.Label(head, image=self.mini_logo, bg="#3c4149", bd=0).pack(side="left", padx=6, pady=2)
        body = tk.Frame(win, bg=self.palette()[0], padx=10, pady=6)
        body.pack(fill="both")
        self.after_idle(self.title_bar, win)
        self.after_idle(self.center, win)
        return win, body

    # ---------- قبل التحميل ----------
    def ask_video(self, url):
        win, body = self.popup_window(T("معلومات ملف التحميل"))
        name, folder = tk.StringVar(), tk.StringVar(value=self.default_video_folder())
        quality, container, state = tk.StringVar(), tk.StringVar(), tk.StringVar(value=T(WAIT))
        size = tk.StringVar(value="؟")
        found = {"choices": [], "title": "", "id": ""}
        link = ttk.Entry(body, width=44)
        link.insert(0, url)
        link.config(state="readonly")
        boxes = ttk.Combobox(body, textvariable=quality, state="readonly", width=24)
        kinds = ttk.Combobox(body, textvariable=container, state="readonly", width=8)
        place = tk.Frame(body, bg=self.palette()[0])
        ttk.Entry(place, textvariable=folder, width=34).pack(side="right")
        ttk.Button(place, text="…", width=3, command=lambda: folder.set(
            filedialog.askdirectory(initialdir=folder.get(), parent=win) or folder.get())).pack(side="right", padx=4)
        rows = (("الرابط", link), ("الجودة", boxes), ("الصيغة", kinds),
                ("الحفظ باسم", ttk.Entry(body, textvariable=name, width=44)), ("مجلد الحفظ", place),
                ("الحجم", ttk.Label(body, textvariable=size)))
        for row, (text, widget) in enumerate(rows):
            ttk.Label(body, text=T(text)).grid(row=row, column=1, sticky="e", pady=2, padx=(8, 0))
            widget.grid(row=row, column=0, sticky="e", pady=2)
        ttk.Label(body, textvariable=state, wraplength=self.px(440)).grid(row=len(rows), column=0, columnspan=2, pady=6)

        def chosen():
            return found["choices"][boxes.current()]

        def picked(event=None):
            choice = chosen()
            kinds.config(values=choice["containers"])
            container.set(choice["containers"][0])
            size.set(self.human(choice["size"]) if choice["size"] else "؟")
            tag = f" [{found['id']}] {choice['tag']}"
            name.set(clean(found["title"]) + tag)
            path = os.path.join(folder.get(), f"{name.get()}.{container.get()}")
            warn(self.downloaded(url=url, video_id=found["id"], path=path), listed)

        def start(later):
            choice = chosen()
            os.makedirs(folder.get(), exist_ok=True)
            base, number = clean(name.get()), 2
            while os.path.isfile(os.path.join(folder.get(), f"{base}.{container.get()}")):  # لا نتخطى التحميل
                base, number = f"{clean(name.get())} ({number})", number + 1
            self.new_task("video " + url, force=True, later=later, folder=folder.get(), fixed=True,
                          fmt=choice["fmt"], container=container.get(), base=base,
                          name=f"{base}.{container.get()}")
            win.destroy()

        listed = any(t.url == url and t.kind == "video" for t in self.tasks.values())
        warn = self.warning(body, len(rows) + 1)
        warn(self.downloaded(url=url), listed)

        row = tk.Frame(body, bg=self.palette()[0])
        row.grid(row=len(rows) + 2, column=0, columnspan=2)
        buttons = [ttk.Button(row, text=T(text), command=command, state="disabled", style="Mini.TButton") for text, command in
                   (("بدء التحميل", lambda: start(False)), ("التحميل لاحقاً", lambda: start(True)))]
        buttons[0].config(style="Mini.Accent.TButton")
        for button in buttons + [ttk.Button(row, text=T("إلغاء"), command=win.destroy, style="Mini.TButton")]:
            button.pack(side="right", padx=5)
        boxes.bind("<<ComboboxSelected>>", picked)

        def work():
            try:
                return fetch_info(url), ""
            except Exception as e:
                return None, str(e)

        def done(result):
            info, error = result
            if not win.winfo_exists():
                return
            if info is None:
                state.set(f"{T('خطأ')}: {error}")
                return
            found.update(choices=video_choices(info, bool(shutil.which("ffmpeg"))),
                         title=info.get("title") or "video", id=info.get("id") or "")
            boxes.config(values=[f"{c['label']}  ({self.human(c['size']) if c['size'] else '؟'})"
                                 for c in found["choices"]])
            # الافتراضي: أعلى جودة لا تتجاوز 1080
            tags = [c["tag"] for c in found["choices"]]
            boxes.current(next((i for i, t in enumerate(tags)
                                if t[:-1].isdigit() and int(t[:-1]) <= 1080), 0))
            picked()
            state.set(info.get("title") or "")
            for button in buttons:
                button.config(state="normal")

        self.background(work, done)

    # ---------- أثناء التحميل ----------
    def open_progress(self, t):
        if t.id in self.panels:
            self.panels[t.id]["win"].lift()
            return
        win, body = self.popup_window("Powerful Download")
        win.attributes("-topmost", False)
        back = self.palette()[0]
        tabs = ttk.Notebook(body)
        tabs.pack(fill="x")
        status, limit, after = (ttk.Frame(tabs, padding=6) for _ in range(3))
        for page, text in ((status, "حالة التحميل"), (limit, "محدد السرعة"), (after, "عند الاكتمال")):
            tabs.add(page, text=T(text))

        link = ttk.Entry(status, width=52)
        link.insert(0, (t.name or os.path.basename(t.url))
                    if t.kind == "torrent" and not t.url.startswith("magnet:") else t.url)
        link.config(state="readonly")
        link.grid(row=0, column=0, columnspan=2, pady=(0, 6))
        values = {}
        for row, (key, text) in enumerate((("status", "الحالة"), ("size", "حجم الملف"), ("done", "المحمّل"),
                                           ("speed", "معدل النقل"), ("eta", "الوقت المتبقي"),
                                           ("resume", "إمكانية الاستئناف")), 1):
            values[key] = tk.StringVar()
            ttk.Label(status, text=T(text)).grid(row=row, column=1, sticky="e", padx=(10, 0))
            ttk.Label(status, textvariable=values[key]).grid(row=row, column=0, sticky="e")
        status.columnconfigure(0, weight=1)

        rate = tk.IntVar(value=self.cfg["limit"])
        ttk.Label(limit, text=T("الحد الأقصى لكل التحميلات (KB/s)، و0 بلا حد")).pack(pady=4)
        ttk.Spinbox(limit, from_=0, to=1000000, increment=100, textvariable=rate, width=10).pack(pady=4)

        def apply_limit():
            try:
                self.cfg["limit"] = max(0, rate.get())
            except tk.TclError:
                return
            self.apply()
            self.store()

        ttk.Button(limit, text=T("تطبيق"), command=apply_limit).pack(pady=4)
        if t.kind == "video":
            ttk.Label(limit, text=T("للفيديو: يسري بعد الإيقاف ثم الاستئناف")).pack()

        for key, text in (("popup", "نافذة اكتمال التنزيل"), ("progress_window", "إظهار هذه النافذة عند بدء التحميل")):
            var = self.check_vars.get(key) or tk.BooleanVar(value=self.cfg[key])
            self.check_vars[key] = var

            def changed(key=key, var=var):
                self.cfg[key] = var.get()
                self.store()

            ttk.Checkbutton(after, text=T(text), variable=var, command=changed).pack(anchor="e", pady=3)
        ttk.Checkbutton(after, text=T("إيقاف تشغيل الجهاز عند الاكتمال"), variable=self.shutdown).pack(anchor="e", pady=3)

        meter = ttk.Progressbar(body, maximum=100, style="App.Horizontal.TProgressbar")
        meter.pack(fill="x", pady=5)
        row = tk.Frame(body, bg=back)
        row.pack(fill="x")
        details = tk.Frame(body, bg=back)
        ask = tk.Frame(body, bg=back)  # تأكيد الإلغاء، مخفي حتى يُطلب
        tk.Label(ask, text=T("إلغاء التحميل وحذف الملفات الناقصة؟"), bg=back, fg=self.palette()[2],
                 wraplength=self.px(420)).pack(side="top", pady=(0, 4))
        choices = tk.Frame(ask, bg=back)
        choices.pack()
        ttk.Button(choices, text=T("لا"), width=10, command=ask.pack_forget).pack(side="right", padx=6)
        ttk.Button(choices, text=T("نعم"), width=10, style="Accent.TButton",
                   command=lambda: self.confirm_cancel(t)).pack(side="right", padx=6)

        def toggle_download():
            if t.status in ("queued", "downloading"):
                t.pause()
            else:
                self.queue_tasks([t])
            self.refresh_panel(t)

        def toggle_details():
            if details.winfo_ismapped():
                details.pack_forget()
                more.config(text=T("إظهار التفاصيل"))
            else:
                details.pack(fill="x")
                more.config(text=T("إخفاء التفاصيل"))

        toggle = ttk.Button(row, command=toggle_download)
        toggle.pack(side="right")
        ttk.Button(row, text=T("إلغاء التحميل"), command=lambda: self.cancel_download(t)).pack(side="right", padx=(0, 6))
        ttk.Button(row, text=T("إغلاق النافذة"), command=lambda: self.close_panel(t.id)).pack(side="right", padx=(0, 6))
        more = ttk.Button(row, text=T("إخفاء التفاصيل"), command=toggle_details)
        more.pack(side="left")

        details.pack(fill="x")
        ttk.Label(details, text=T("أجزاء الملف وحالة كل اتصال")).pack(pady=(4, 1))
        segments = tk.Canvas(details, height=self.px(10), bg="#17191c" if self.cfg["dark"] else "#e1e4e8", highlightthickness=0)
        segments.pack(fill="x")
        table = ttk.Treeview(details, columns=("n", "done", "info"), show="headings", height=2, selectmode="none",
                             style="Small.Treeview")
        for key, text, width in (("n", "#", 60), ("done", "المحمّل", 130), ("info", "معلومات", 250)):
            table.heading(key, text=T(text))
            table.column(key, width=self.px(width), anchor="center")
        table.pack(fill="x", pady=(4, 0))

        win.protocol("WM_DELETE_WINDOW", lambda: self.close_panel(t.id))
        self.panels[t.id] = {"win": win, "values": values, "meter": meter, "toggle": toggle,
                             "segments": segments, "table": table, "ask": ask, "row": row}
        self.refresh_panel(t)
        # أعلى منتصف الشاشة حتى لا يختفي أسفلها خلف شريط المهام
        win.update_idletasks()
        x = max(0, (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2)
        win.geometry(f"+{x}+{self.px(20)}")

    def ask(self, title, question, on_yes):
        """سؤال نعم/لا بألوان البرنامج. لا يقفل بقية النوافذ."""
        if self.asking:
            self.asking.destroy()
        win, body = self.popup_window(title)
        self.asking = win
        back, _, text = self.palette()
        tk.Label(body, text=question, wraplength=self.px(380), bg=back, fg=text).pack(padx=10, pady=(6, 12))
        row = tk.Frame(body, bg=back)
        row.pack()

        def close(yes=False):
            self.asking = None
            win.destroy()
            if yes:
                on_yes()

        ttk.Button(row, text=T("لا"), width=10, command=close).pack(side="right", padx=6)
        ttk.Button(row, text=T("نعم"), width=10, style="Accent.TButton", command=lambda: close(True)).pack(side="right", padx=6)
        win.protocol("WM_DELETE_WINDOW", close)
        win.bind("<Escape>", lambda e: close())
        win.update_idletasks()
        x = max(0, (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2)
        win.geometry(f"+{x}+{self.px(150)}")

    def cancel_download(self, t):
        """السؤال يظهر داخل نافذة التحميل، دون نافذة منبثقة تقفل البرنامج."""
        panel = self.panels[t.id]
        panel["ask"].pack(fill="x", pady=(6, 0), after=panel["row"])

    def confirm_cancel(self, t):
        if t.status == "done":
            return
        t.pause()
        self.close_panel(t.id)
        self.finish_cancel(t)

    def finish_cancel(self, t):
        if t.id not in self.tasks:
            return
        if t.busy():  # ننتظر توقف الخيط قبل حذف ملفاته
            self.after(300, lambda: self.finish_cancel(t))
        elif t.status != "done":
            self.delete_partial(t)
            self.drop(t)

    def delete_partial(self, t):
        """يحذف ملفات هذا التحميل الناقصة فقط، ولا يلمس ملفاً مكتملاً."""
        if not t.name or any(o is not t and (o.folder, o.name) == (t.folder, t.name) for o in self.tasks.values()):
            return
        try:
            if t.kind == "torrent":
                import torrent
                torrent.delete_files(t, partial=True)
                return
            if t.kind != "video":
                if t.parts and os.path.exists(t.temp):
                    os.remove(t.temp)
                return
            stem = t.base or os.path.splitext(t.name)[0]
            partial = re.compile(re.escape(stem) + r"(\.f[\w-]+\.\w+(\.part(-Frag\d+(\.part)?)?|\.ytdl)?"
                                 r"|\.\w+\.(part|ytdl)|\.temp\.\w+)")
            for name in os.listdir(t.folder):
                if partial.fullmatch(name):
                    os.remove(os.path.join(t.folder, name))
        except OSError as e:
            messagebox.showerror(T("خطأ"), str(e))

    def close_panel(self, key):
        panel = self.panels.pop(key, None)
        if panel:
            panel["win"].destroy()

    def refresh_panels(self):
        for key in list(self.panels):
            t = self.tasks.get(key)
            if t is None or t.status == "done":
                self.close_panel(key)
            else:
                self.refresh_panel(t)

    def refresh_panel(self, t):
        panel = self.panels[t.id]
        running = t.status == "downloading"
        done, speed = t.done, getattr(t, "speed", 0)
        ratio = min(done / t.size, 1) if t.size else 0
        if t.kind == "video":
            ratio = max(t.shown, min(ratio, 0.999))
        left = int(max(0, t.size - done) / speed) if running and speed and t.size else None
        state = T(self.LABELS[t.status]) + (f": {t.error[:80]}" if t.error else "")
        if running and t.stage:
            state = T({"tool": "جارٍ تنزيل أداة التورنت…", "peers": "جارٍ البحث عن مصادر…"}.get(t.stage, WAIT))
        for key, text in (("status", state), ("size", self.human(t.size) if t.size else "؟"),
                          ("done", f"{self.human(done)}  ({ratio * 100:.1f}%)"),
                          ("speed", self.human(speed) + "/s" if running else ""),
                          ("eta", "" if left is None else f"{left // 3600}:{left % 3600 // 60:02}:{left % 60:02}"),
                          ("resume", T("نعم" if t.ranged or t.kind != "file" else "لا"))):
            panel["values"][key].set(text)
        panel["meter"]["value"] = ratio * 100
        panel["toggle"].config(text=T("إيقاف" if t.status in ("queued", "downloading") else "استئناف"))
        panel["win"].title(f"{ratio * 100:.0f}%  {t.name or t.url}")

        if t.kind == "video":
            # الصورة والصوت ملفان يُنزَّلان بالتتابع
            rows = [(T(label), got, total) for label, got, total in t.streams]
            spans, start = [], 0
            for _, got, total in rows:
                spans.append((start, got))
                start += total
        else:
            parts = list(t.parts)
            rows = [(str(i), p[2], p[1] - p[0] + 1) for i, p in enumerate(parts, 1)]
            spans = [(p[0], p[2]) for p in parts]
        canvas = panel["segments"]
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if t.size > 0:
            for start, got in spans:
                x = width * start / t.size
                canvas.create_rectangle(x, 0, x + width * got / t.size, height, fill="#5cc48d", width=0)
                canvas.create_line(x, 0, x, height, fill="#dc2626")
        table = panel["table"]
        table.config(height=min(max(len(rows), 2), 4))
        table.delete(*table.get_children())
        for label, got, total in rows:
            if total > 0 and got >= total:
                info = T("اكتمل")
            elif not running:
                info = T("متوقف")
            else:
                info = T("يستقبل البيانات…" if got else "في الانتظار")
            table.insert("", "end", values=(label, self.human(got), info))
