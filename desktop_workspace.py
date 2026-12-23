from pathlib import Path
import time, os, tkinter as tk
from tkinter import ttk
from tkinter import scrolledtext
from PIL import ImageTk
from desk_theme import (
    INK,
    MUTED,
    LINE,
    TEAL,
    NAVY,
    MINT,
    WHITE,
    font,
    icon,
    action,
    label,
    rounded,
    mix,
    wheel,
)
from tk_localization import filedialog, messagebox

SECTIONS = {
    "main": (
        "data",
        "常规分析",
        "General analysis",
        "实验数据分析",
        "Experiment analysis",
        "动物分组表或临床单套分周表",
        "Animal workbooks or one set of clinical visits",
    ),
    "joint": (
        "clinic",
        "临床联合分析",
        "Clinical studies",
        "临床联合分析",
        "Clinical joint analysis",
        "分别指定熵与距离的输入，核对共同个体、校准与访视分期。",
        "Match participants and verify the calibration and visit schedule for each study.",
    ),
    "g": (
        "g",
        "Hedges’ g",
        "Hedges’ g",
        "Hedges’ g 效应量",
        "Hedges’ g effect sizes",
        "按模型汇总单项、关键指标和六领域效应量。",
        "Individual endpoints, key outcomes, six domains and cross-model estimates.",
    ),
    "cross": (
        "cross",
        "跨模型熵差",
        "Shannon contrasts",
        "跨模型 Shannon 熵差",
        "Cross-model Shannon contrasts",
        "比较各模型的组熵差，并逐一去掉模型核查总体结果。",
        "Compare group entropy and repeat the joint test with each model omitted.",
    ),
    "results": (
        "results",
        "结果浏览",
        "Results",
        "结果浏览",
        "Results",
        "浏览本地结果图、Excel 表格和分析报告。",
        "Browse figures, spreadsheets and reports from a local results folder.",
    ),
    "log": (
        "log",
        "运行日志",
        "Run log",
        "运行日志",
        "Run log",
        "本次会话中的输入核查、计算与导出记录。",
        "Input checks, analysis and export messages for this session.",
    ),
    "easy": ("folder", "导入数据", "Import data", "导入数据", "Import data", "", ""),
    "more": (
        "gear",
        "更多功能",
        "More tools",
        "更多功能",
        "More tools",
        "单独添加文件、调整临床设置或开展其他分析。",
        "Add individual files, customize clinical settings or run other analyses.",
    ),
    "help": (
        "guide",
        "模板与帮助",
        "Help & templates",
        "模板与帮助",
        "Help & templates",
        "准备数据并查看各项计算规则。",
        "Prepare input files and review the analysis methods.",
    ),
}


class Nav(tk.Canvas):
    def __init__(self, p, shell, key):
        super().__init__(
            p, bg=NAVY, bd=0, highlightthickness=0, height=44, width=1, takefocus=1, cursor="hand2"
        )
        self.shell, self.key = shell, key
        self.hover = False
        self.timer = None
        self.shades = {}
        self.amount = 0
        self.pack(fill="x", padx=12, pady=2)
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Enter>", lambda e: self.point(True))
        self.bind("<Leave>", lambda e: self.point(False))
        self.bind("<FocusIn>", lambda e: self.draw())
        self.bind("<FocusOut>", lambda e: self.draw())
        for ev in ["<ButtonRelease-1>", "<Return>", "<space>"]:
            self.bind(ev, lambda e: shell.show(key))

    def point(self, value):
        self.hover = value
        self.animate()

    def animate(self):
        if self.timer:
            self.after_cancel(self.timer)
        self.timer = None
        target = 6 if self.hover and self.shell.allowed(self.key) else 0
        if self.amount != target:
            self.amount += 1 if target > self.amount else -1
            self.timer = self.after(16, self.animate)
        else:
            self.amount = target
        self.draw()

    def draw(self):
        selected = self.shell.current == self.key or (
            self.key == "more" and self.shell.current in ("main", "joint", "g", "cross")
        )
        active = self.shell.allowed(self.key)
        self.configure(cursor="hand2" if active else "arrow", takefocus=active)
        width = self.winfo_width()
        if width < 30:
            return
        self.delete("all")
        on = self.focus_get() == self
        bg = "#19465B" if selected else mix(NAVY, "#1C3C54", self.amount / 6)
        if on or bg != NAVY:
            key = (bg, on, width)
            if key not in self.shades:
                if len(self.shades) > 22:
                    self.shades.clear()
                self.shades[key] = ImageTk.PhotoImage(
                    rounded(width, 44, 9, bg, MINT if on else None), master=self
                )
            self.create_image(0, 0, image=self.shades[key], anchor="nw")
        if selected:
            self.create_line(2, 12, 2, 32, width=3, fill=MINT, capstyle="round")
        code, zh, en, *_ = SECTIONS[self.key]
        colour = "#D3E3EE" if active else "#728FA5"
        self.create_image(23, 22, image=icon(self, code, MINT if selected else colour, 20))
        self.create_text(
            44,
            22,
            anchor="w",
            text=self.shell.tr(zh, en),
            fill=WHITE if selected or (self.hover and active) else colour,
            font=font(10 if self.shell.app.lang == "en" else 11, selected),
        )


class Workbench:
    def __init__(self, app):
        self.app = app
        app.ui = self
        self.root = r = app.root
        self.current = ""
        self.controls = app.controls = []
        self.owned = []
        self.views = {}
        self.page_actions = {}
        self.anim = None
        self.job = None
        self.last_state = "ready"
        self.labels = {}
        self.last_task = ""
        self.joint = None
        self.cross = None
        self.g_source = tk.StringVar(r)
        self.g_dest = tk.StringVar(r)
        self.finished_path = ""
        self.browse_path = None
        self.tick_id = None
        self.rail = tk.Frame(r, bg=NAVY, width=218)
        self.rail.pack(side="left", fill="y")
        self.rail.pack_propagate(False)
        logo = tk.Frame(self.rail, bg=NAVY)
        logo.pack(fill="x", padx=18, pady=(23, 27))
        tk.Label(logo, image=icon(logo, "logo", MINT, 39), bg=NAVY, bd=0).pack(side="left")
        tk.Label(logo, text="BioEntropy", bg=NAVY, fg=WHITE, font=("Segoe UI", 17, "bold")).pack(
            side="left", padx=7
        )
        bottom = tk.Frame(self.rail, bg=NAVY)
        bottom.pack(side="bottom", fill="x", padx=20, pady=(8, 15))
        tk.Frame(bottom, bg="#28465E", height=1).pack(fill="x", pady=(0, 12))
        self.version = tk.Label(bottom, bg=NAVY, fg="#9FB5C9", font=font(9), anchor="w")
        self.version.pack(fill="x", pady=(1, 2))
        self.nav = {}
        for k in ("easy", "more", "results", "log", "help"):
            if k in ("easy", "results"):
                lb = self.labels[k] = tk.Label(
                    self.rail, anchor="w", bg=NAVY, fg="#8FABC0", font=font(9, True)
                )
                lb.pack(fill="x", padx=26, pady=(0 if k == "easy" else 23, 7))
            self.nav[k] = Nav(self.rail, self, k)
        app.joint_button = self.nav["more"]
        area = ttk.Frame(r, style="Page.TFrame")
        area.pack(fill="both", expand=True)
        top = ttk.Frame(area, padding=(24, 16, 24, 15))
        top.pack(fill="x")
        self.lang_button = app.lang_button = action(
            top, "EN", app.toggle_language, "Small.TButton", "lang"
        )
        self.lang_button.pack(side="right", padx=(12, 0))
        self.shortcuts = ttk.Frame(top)
        self.shortcuts.pack(side="right")
        self.title = label(top, "", 17, INK, True)
        self.title.pack(anchor="w")
        self.subtitle = label(top, "", 9, MUTED)
        self.subtitle.pack(anchor="w", pady=(2, 0))
        tk.Frame(area, bg=LINE, height=1).pack(fill="x")
        footer = ttk.Frame(area)
        footer.pack(side="bottom", fill="x")
        tk.Frame(footer, bg=LINE, height=1).pack(fill="x")
        self.progress = app.progress = ttk.Progressbar(footer, mode="indeterminate", maximum=130)
        self.footer = ft = ttk.Frame(footer, padding=(24, 14))
        ft.pack(fill="x")
        self.buttons = ttk.Frame(ft)
        self.buttons.pack(side="right")
        self.state_icon = ttk.Label(ft)
        self.state_icon.pack(side="left", padx=(0, 11))
        msg = ttk.Frame(ft, width=80)
        msg.pack(side="left", expand=True, fill="x", padx=(0, 15))
        msg.columnconfigure(0, weight=1)
        self.state_head = label(msg, "", 10, INK, True, width=1, anchor="w")
        self.state_head.grid(sticky="ew")
        self.state_detail = label(msg, "", 9, MUTED, width=1, anchor="w")
        self.state_detail.grid(sticky="ew")
        for obj in [self.state_icon, self.state_head, self.state_detail]:
            obj.configure(cursor="hand2")
            obj.bind("<Button-1>", lambda e: self.show("log"))
        self.stage = ttk.Frame(area, style="Page.TFrame")
        self.stage.pack(fill="both", expand=True)
        from desktop_views import build_regular

        self.views["main"] = build_regular(self)
        self.build_log()
        from quick_start import QuickStart

        self.quick = QuickStart(self)
        self.current = "easy"
        self.translate()
        self.root.bind("<MouseWheel>", wheel, add="+")
        self.root.bind("<Control-o>", lambda e: self.shortcut("select_files"))
        self.root.bind("<Control-Key-0>", lambda e: self.show("easy") if self.unblocked() else None)
        self.root.bind("<Control-s>", lambda e: self.shortcut("save_project_ui"))
        self.root.bind("<F1>", lambda e: self.show("help") if self.unblocked() else None)
        for i, k in enumerate(("main", "joint", "g", "cross", "results", "log", "help"), 1):
            self.root.bind(
                "<Control-Key-" + str(i) + ">",
                lambda e, key=k: self.show(key) if self.unblocked() else None,
            )
        self.root.bind("<Configure>", self.fit, add="+")
        self.log(self.tr("BioEntropy 已就绪。", "BioEntropy is ready."))

    def fit(self, e):
        if e.widget != self.root:
            return
        width = 198 if e.width < 1150 else 218
        if self.rail.cget("width") != width:
            self.rail.configure(width=width)

    def unblocked(self):
        return self.root.grab_current() is None

    def shortcut(self, name):
        if (
            self.current == "easy"
            and self.unblocked()
            and not self.app.running
            and name == "select_files"
        ):
            self.quick.browse()
            return
        if self.current == "main" and self.unblocked() and not self.app.running:
            if name != "save_project_ui" or self.app.experiments:
                getattr(self.app, name)()

    def tr(self, zh, en):
        return en if self.app.lang == "en" else zh

    def allowed(self, key):
        return not self.app.running or key in ("results", "log", "help")

    def build_log(self):
        box = self.views["log"] = ttk.Frame(self.stage, style="Page.TFrame", padding=(24, 20))
        inner = ttk.Frame(box, style="Panel.TFrame", padding=(19, 17))
        inner.pack(fill="both", expand=True)
        self.log_title = label(inner, "", 12, INK, True)
        self.log_title.pack(anchor="w", pady=(0, 12))
        self.app.logs = scrolledtext.ScrolledText(
            inner,
            bg="#F5F8FC",
            fg="#294057",
            state="disabled",
            width=10,
            height=8,
            padx=14,
            pady=12,
            wrap="word",
            bd=0,
            highlightthickness=0,
            spacing1=4,
            spacing3=4,
            font=font(10),
        )
        self.app.logs.pack(fill="both", expand=True)
        self.app._log_messages = []
        self.dates = []

    def log(self, text):
        from localization import translate
        from tk_localization import identities

        self.app._log_messages.append(str(text))
        self.dates.append(time.strftime("%H:%M:%S"))
        message = translate(str(text), self.app.lang, identities(self.app))
        box = self.app.logs
        box.configure(state="normal")
        box.insert("end", self.dates[-1] + "    " + message + "\n")
        box.see("end")
        box.configure(state="disabled")
        if self.job:
            self.state_detail.configure(text=message.replace("\n", " "))

    def copy_log(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.app.logs.get("1.0", "end-1c"))
        self.state_detail.configure(text=self.tr("日志已复制", "Log copied"))

    def translate(self):
        from localization import translate
        from tk_localization import identities
        from desktop_app import VERSION

        a = self.app
        self.labels["easy"].configure(text=self.tr("分析工具", "ANALYSIS"))
        self.labels["results"].configure(text=self.tr("工作区", "WORKSPACE"))
        self.version.configure(text=VERSION)
        self.lang_button.configure(text="  " + self.tr("EN", "中文"))
        self.log_title.configure(text=self.tr("会话记录", "Session activity"))
        for obj in self.nav.values():
            obj.draw()
        for key in list(self.views):
            if key in ("main", "log"):
                continue
            self.remove(key)
        if self.anim:
            self.root.after_cancel(self.anim)
            self.anim = None
        self.open_view(self.current).place(x=0, y=0, relwidth=1, relheight=1)
        from desktop_views import swap_data

        swap_data(self, self.data_tab)
        names = identities(a)
        a.logs.configure(state="normal")
        a.logs.delete("1.0", "end")
        for d, line in zip(self.dates, a._log_messages):
            a.logs.insert("end", d + "    " + translate(line, a.lang, names) + "\n")
        a.logs.configure(state="disabled")
        a.logs.see("end")
        self.plus_titles()
        self.buttons_for_page()
        self.update_state()

    def plus_titles(self):
        _, _, _, zh, en, sub, esub = SECTIONS[self.current]
        self.title.configure(text=self.tr(zh, en))
        self.subtitle.configure(text=self.tr(sub, esub))
        if self.current == "easy":
            title, desc = self.quick.headings()
            self.title.configure(text=title)
            self.subtitle.configure(text=desc)
        for child in self.shortcuts.winfo_children():
            child.destroy()
        a = self.app
        if self.current == "main":
            action(
                self.shortcuts,
                self.tr("载入设置", "Load"),
                a.load_project_ui,
                "Quiet.TButton",
                "load",
            ).pack(side="left")
            action(
                self.shortcuts,
                self.tr("保存设置", "Save"),
                a.save_project_ui,
                "Quiet.TButton",
                "save" if a.experiments else None,
                state="normal" if a.experiments else "disabled",
            ).pack(side="left", padx=(3, 0))
        if self.current == "results":
            action(
                self.shortcuts,
                self.tr("选择结果目录", "Browse folder"),
                self.pick_result,
                "Small.TButton",
                "folder",
            ).pack()
        if self.current == "log":
            action(
                self.shortcuts,
                self.tr("复制日志", "Copy log"),
                self.copy_log,
                "Small.TButton",
                "copy",
            ).pack()
        if self.current == "help":
            action(
                self.shortcuts,
                self.tr("导出模板", "Templates"),
                a.templates_dialog,
                "Small.TButton",
                "down",
            ).pack()

    def remove(self, key):
        if key == "joint" and self.joint:
            self.joint.remember()
            self.joint = None
        if key == "cross" and self.cross:
            self.cross.keep()
            self.cross = None
        view = self.views.pop(key, None)
        if view:
            view.destroy()

    def open_view(self, k):
        from desktop_views import catalog_page, help_page, estimates_page, cross_page

        if k not in self.views:
            if k == "easy":
                page = self.quick.build()
            elif k == "more":
                page = self.quick.more()
            elif k == "joint":
                from joint_dialog import JointDialog

                self.joint = JointDialog(self.app, self.stage)
                page = self.joint.page
            else:
                page = {
                    "results": catalog_page,
                    "help": help_page,
                    "g": estimates_page,
                    "cross": cross_page,
                }[k](self)
            self.views[k] = page
        return self.views[k]

    def show(self, k, force=False):
        if not self.allowed(k) or (self.current == k and not force):
            return
        if self.anim:
            self.root.after_cancel(self.anim)
            self.anim = None
        prev = self.current
        if prev == "main" and not self.job:
            self.app.commit()
        if prev in self.views:
            self.views[prev].place_forget()
        if k == "results" and k in self.views:
            self.remove(k)
        self.current = k
        page = self.open_view(k)
        for obj in self.nav.values():
            obj.draw()
        self.plus_titles()
        self.buttons_for_page()
        self.update_state()
        start = time.monotonic()

        def frame():
            t = min(1, (time.monotonic() - start) / 0.15)
            page.place(x=0, y=round(10 * (1 - t) ** 3), relwidth=1, relheight=1)
            self.anim = self.root.after(16, frame) if t < 1 else None

        frame()

    def buttons_for_page(self):
        a = self.app
        for ch in self.buttons.winfo_children():
            ch.pack_forget()
        for ch in self.owned:
            ch.destroy()
        self.owned = []

        def add(zh, en, fn, ico=None, primary=False):
            b = action(
                self.buttons, self.tr(zh, en), fn, "Accent.TButton" if primary else "TButton", ico
            )
            b.pack(side="left", padx=(9, 0))
            self.owned.append(b)
            return b

        if a.running:
            if self.current != "log":
                add("查看日志", "View log", lambda: self.show("log"), "log")
            return
        if self.current == "easy":
            self.quick.buttons(add)
            return
        if self.current == "more":
            add("返回导入数据", "Back to import", lambda: self.show("easy"), "folder")
            return
        if self.last_state == "done" and self.current == "log":
            if self.last_task == "easy" and self.quick.catalog:
                add("再选一套数据", "Another set", self.quick.pick_next)
            add("打开目录", "Open folder", a.open_output, "folder")
            add("查看结果", "View results", self.latest, "chart", True)
        elif self.current == "main":
            self.check.pack(side="left", padx=(9, 0))
            a.run_button.pack(side="left", padx=(9, 0))
            self.ready_buttons()
        elif self.current == "joint":
            add("仅核对输入", "Verify inputs", lambda: self.joint.run(True), "check")
            add("核对并计算", "Verify and run", lambda: self.joint.run(False), "play", True)
        elif self.current == "g":
            add("确认方向与模型", "Review directions and models", self.launch_g, "arrow", True)
        elif self.current == "cross":
            add("核对模型并计算", "Review and run", self.cross.run, "play", True)
        elif self.current == "results":
            if self.catalog.active is not None:
                if self.catalog.indexed:
                    add("按实验浏览", "By study", self.catalog.by_index, "chart")
                add("打开目录", "Open folder", self.catalog.open_folder, "folder")
                if self.catalog.report:
                    add("查看完整报告", "Open report", self.catalog.open_report, "chart", True)
            else:
                add("选择结果目录", "Choose results", self.pick_result, "folder", True)
        elif self.current == "log" and self.last_state in ("verified", "error"):
            if self.finished_path and Path(self.finished_path).exists():
                add(
                    "核查文件夹", "Review files", lambda: os.startfile(self.finished_path), "folder"
                )
            add(
                "返回设置",
                "Back to setup",
                lambda: self.show(self.last_task or "easy"),
                "arrow",
                True,
            )
        else:
            add(
                "返回分析", "Back to analysis", lambda: self.show(self.last_task or "easy"), "arrow"
            )

    def ready_buttons(self):
        a = self.app
        ready = any(e.enabled for e in a.experiments)
        for button, kind, col in [(self.check, "check", MUTED), (a.run_button, "play", WHITE)]:
            active = ready and not a.running
            button.configure(
                state="normal" if active else "disabled",
                image=icon(button, kind, col, 17) if active else "",
                cursor="hand2" if active else "arrow",
            )

    def update_state(self):
        if self.job:
            return
        a = self.app
        tr = self.tr
        k = self.current
        color = TEAL
        symbol = "check"
        if k == "log" and self.last_state != "ready":
            if self.last_state == "cancelled":
                head, sub = (
                    tr("已取消计算", "Analysis cancelled"),
                    tr("可返回导入页重新选择。", "Return to Import data to start again."),
                )
                symbol, color = "clock", MUTED
            elif self.last_state == "error":
                head, sub = (
                    tr("分析未完成", "Analysis stopped"),
                    tr("请查看上方错误详情", "See the details in the log"),
                )
                symbol, color = "error", "#B9552C"
            elif self.last_state == "verified":
                head, sub = tr("输入核查通过", "Verification passed"), self.finished_path
            else:
                head, sub = tr("分析完成", "Analysis complete"), self.finished_path
        elif k == "easy":
            head, sub = self.quick.status()
            if self.quick.busy or not self.quick.catalog:
                symbol, color = "clock", MUTED
            elif self.quick.catalog.notes and self.quick.stage == 2:
                symbol, color = "error", "#B9552C"
        elif k == "more":
            head, sub = (
                tr("手动设置与专项分析", "Manual setup and other analyses"),
                tr(
                    "点击左侧“导入数据”可回到已选文件夹。",
                    "Select Import data to return to the current folder.",
                ),
            )
        elif k == "main" and a.experiments:
            count = sum(e.enabled for e in a.experiments)
            head = tr(f"已选 {count} 个实验", f"{count} selected")
            sub = (
                tr("开始前可核对指标与共同样本", "Review the selected markers before starting")
                if count
                else tr("请勾选参与计算的实验", "Select an experiment to run")
            )
            if not count:
                symbol, color = "clock", MUTED
        elif k == "joint":
            n = sum(r["include"] and bool(r.get("name")) for r in self.joint.rows)
            head = tr(f"已选 {n} 个数据库", f"{n} studies included")
            sub = tr("下一步确认指标和分期", "Next, confirm markers and phases")
        elif k in ("cross", "g"):
            head = tr("计算前核对", "Before analysis")
            sub = (
                tr("核对组别、面板和样本量", "Review groups, panels and counts")
                if k == "cross"
                else tr("请核对各指标方向和合并范围", "Confirm directions and pooling")
            )
        elif k == "results" and self.catalog.active:
            head = tr("本地结果", "Local results")
            sub = str(self.catalog.active)
        else:
            symbol, color = "clock", MUTED
            head = tr("等待导入", "Awaiting data") if k == "main" else tr("就绪", "Ready")
            sub = (
                tr("导入文件后自动识别实验类型", "Experiments are detected on import")
                if k == "main"
                else tr("点击左侧入口切换任务", "Choose an analysis from the sidebar")
            )
        self.state_icon.configure(image=icon(self.root, symbol, color, 23))
        self.state_head.configure(text=head)
        self.state_detail.configure(text=sub)

    def catalog_changed(self):
        from desktop_views import show_data

        show_data(self)
        self.ready_buttons()
        if self.current == "main":
            self.plus_titles()
        if "cross" in self.views:
            self.remove("cross")
        self.cross_state = None
        self.update_state()

    def started(self, mode, path, check):
        self.device = ""
        self.finished_path = str(path)
        self.last_task = self.current
        self.job = (mode, time.monotonic(), check)
        self.state_detail.configure(text=str(path))
        self.progress.pack(fill="x", before=self.footer)
        self.progress.start(18)
        self.show("log", True)
        self.tick()

    def tick(self):
        if not self.job:
            return
        mode, start, check = self.job
        sec = int(time.monotonic() - start)
        self.state_icon.configure(image=icon(self.root, "clock", TEAL, 22))
        name = (
            self.tr("输入核查", "Verifying inputs")
            if check
            else self.tr("正在计算", "Running analysis")
        )
        backend = ("    " + self.device) if self.device else ""
        self.state_head.configure(
            text=f"{name}    {sec // 3600:02}:{(sec // 60) % 60:02}:{sec % 60:02}{backend}"
        )
        self.tick_id = self.root.after(500, self.tick)

    def finished(self, kind, value):
        if self.tick_id:
            self.root.after_cancel(self.tick_id)
            self.tick_id = None
        self.job = None
        self.progress.stop()
        self.progress.pack_forget()
        self.last_state = kind
        if kind == "done":
            self.browse_path = Path(value)
        elif kind == "verified":
            self.browse_path = Path(self.finished_path)
        self.ready_buttons()
        self.show("log", True)

    def pick_result(self):
        path = filedialog.askdirectory(
            parent=self.root, title=self.tr("选择结果文件夹", "Choose a results folder")
        )
        if path:
            self.browse_path = Path(path)
            self.show("results", True)

    def latest(self):
        self.browse_path = Path(self.app.last) if self.app.last else None
        self.show("results", True)

    def launch_g(self):
        from selection_ui import gvalues

        src, dst = self.g_source.get().strip(), self.g_dest.get().strip()
        if not src or not dst:
            messagebox.showinfo(
                "Hedges’ g",
                self.tr("请选择输入和结果目录。", "Choose the input and output folders."),
                parent=self.root,
            )
            return
        try:
            cfg = gvalues(self.app, self.root, src)
        except Exception as exc:
            messagebox.showerror("Hedges’ g", str(exc), parent=self.root)
            return
        if cfg:
            self.app.start_job("gvalues", [cfg], dst)
