import tkinter as tk
from pathlib import Path
from tkinter import ttk
from tk_localization import filedialog, messagebox

from joint_inputs import (
    CONTROL,
    canon,
    find_normal,
    parse_precision,
    read_table,
    study_id,
    visits_for,
)
from joint_visits import study_preset, visit_files, visit_label
from output_paths import desktop_directory


class JointDialog:
    fields = (
        "name",
        "entropy",
        "entropy_normal",
        "distance",
        "distance_normal",
        "control",
        "visits",
    )

    def __init__(self, owner, host):
        self.owner = owner
        self.tr = tr = lambda zh, en: en if owner.lang == "en" else zh
        from desk_theme import action, label, icon, TEAL, INK, MUTED, font
        from desktop_views import page, panel, folder_line

        w = self.win = owner.root
        self.page, body = page(owner.ui)
        saved = getattr(owner, "joint_settings", {})
        self.rows = saved.get("rows", []) or [self.blank()]
        self.current = None
        self.val = {k: tk.StringVar(w) for k in self.fields}
        self.include = tk.BooleanVar(w, True)
        self.same = tk.BooleanVar(w, False)
        self.scale = tk.StringVar(w, saved.get("scale", "A"))
        self.profile = tk.StringVar(w, saved.get("profile", ""))
        self.output = tk.StringVar(w, saved.get("output", str(desktop_directory())))
        self.precision = tk.StringVar(w, saved.get("precision", ""))
        self.summary = tk.StringVar(w)
        data_block = panel(body, pad=(18, 15))
        top = ttk.Frame(data_block)
        top.pack(fill="x", pady=(0, 13))
        ttk.Label(top, image=icon(top, "clinic", TEAL, 20)).pack(side="left", padx=(0, 8))
        label(top, tr("临床数据库", "Studies"), 12, INK, True).pack(side="left")
        action(top, tr("移除", "Remove"), self.remove, "Danger.TButton").pack(side="right")
        action(top, tr("添加数据库", "Add study"), self.add, "Small.TButton", "plus").pack(
            side="right", padx=(7, 7)
        )
        action(top, tr("导入总目录", "Load studies"), self.load, "Soft.TButton", "folder").pack(
            side="right"
        )
        box = ttk.Frame(data_block)
        box.pack(fill="x")
        box.columnconfigure(1, weight=1)
        nav = ttk.Frame(box)
        nav.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        self.list = ttk.Treeview(nav, show="tree", height=8, selectmode="browse", cursor="hand2")
        self.list.column("#0", width=140, minwidth=105)
        ns = ttk.Scrollbar(nav, orient="vertical", command=self.list.yview)

        def adapt(lo, hi):
            ns.set(lo, hi)
            if float(lo) <= 0 and float(hi) >= 1:
                ns.pack_forget()
            elif not ns.winfo_manager():
                ns.pack(side="right", fill="y", before=self.list)

        self.list.configure(yscrollcommand=adapt)
        self.list.pack(fill="both", expand=True)
        self.list.bind("<<TreeviewSelect>>", self.select)
        self.list.bind(
            "<Double-1>", lambda e: self.switch() if self.list.identify_row(e.y) else None
        )
        self.list.bind("<space>", lambda e: (self.switch(), "break")[1])
        data = ttk.Frame(box)
        data.grid(row=0, column=1, sticky="nsew")
        data.columnconfigure(1, weight=1)
        first = ttk.Frame(data)
        first.grid(row=0, columnspan=3, sticky="ew", pady=(0, 5))
        ttk.Checkbutton(
            first, text=tr("参与计算", "Include"), variable=self.include, command=self.refresh
        ).pack(side="left")
        label(first, tr("库名", "Study")).pack(side="left", padx=(10, 6))
        name = ttk.Entry(first, width=9, textvariable=self.val["name"])
        name.pack(side="left", fill="x", expand=True)
        name.bind("<FocusOut>", lambda e: self.refresh())
        ttk.Checkbutton(
            first,
            text=tr("距离与熵共用数据及 Normal", "Same data and Normal"),
            variable=self.same,
            command=self.toggle,
        ).pack(side="left", padx=(10, 0))
        self.right = []
        self.paths = []
        for j, (k, zh, en) in enumerate(
            [
                ("entropy", "熵 · 访视表目录", "Entropy · visits"),
                ("entropy_normal", "熵 · Normal", "Entropy · Normal"),
                ("distance", "距离 · 访视表目录", "Distance · visits"),
                ("distance_normal", "距离 · Normal", "Distance · Normal"),
            ],
            1,
        ):
            label(data, tr(zh, en)).grid(row=j, column=0, sticky="w")
            entry = ttk.Entry(data, textvariable=self.val[k], width=15)
            entry.grid(row=j, column=1, sticky="ew", padx=8, pady=3)
            self.paths.append(entry)
            entry.bind(
                "<Configure>",
                lambda ev: ev.widget.xview_moveto(1) if self.win.focus_get() != ev.widget else None,
            )
            entry.bind("<FocusOut>", lambda ev: ev.widget.xview_moveto(1))
            btn = action(
                data, tr("选择", "Browse"), lambda k=k: self.browse(k), "Small.TButton", "folder"
            )
            btn.grid(row=j, column=2, sticky="ew")
            if k.startswith("distance"):
                self.right.extend([entry, btn])
        label(data, tr("访视顺序（可选）", "Visit order (optional)")).grid(
            row=5, column=0, sticky="w"
        )
        ttk.Entry(data, textvariable=self.val["visits"], width=12).grid(
            row=5, column=1, sticky="ew", padx=8, pady=3
        )
        action(
            data, tr("读取分组", "Read groups"), lambda: self.detect(True), "Small.TButton"
        ).grid(row=5, column=2, sticky="ew")
        label(data, tr("对照组", "Control")).grid(row=6, column=0, sticky="w")
        self.control = ttk.Combobox(data, width=13, textvariable=self.val["control"])
        self.control.grid(row=6, column=1, columnspan=2, sticky="ew", padx=(8, 0), pady=3)
        ttk.Label(
            data, textvariable=self.summary, font=font(9), wraplength=503, foreground=TEAL
        ).grid(row=7, columnspan=3, sticky="w", pady=(4, 0))
        box2 = panel(body, tr("校准与检验", "Calibration and testing"), "gear")
        rules = ttk.Frame(box2)
        rules.pack(fill="x")
        rules.columnconfigure(0, weight=1)
        row = ttk.Frame(rules)
        row.grid(row=0, columnspan=3, sticky="ew")
        for key, zh, en in [
            ("A", "A   各库独立", "A   Per study"),
            ("B", "B   统一参照", "B   Common reference"),
        ]:
            ttk.Radiobutton(
                row,
                variable=self.scale,
                value=key,
                text=tr(zh, en),
                command=self.configure_calibration,
            ).pack(side="left", padx=(0, 18))
        self.mode = ttk.Combobox(
            row,
            state="readonly",
            width=24,
            values=[
                tr("标准检验（9,999 次）", "Standard (9,999)"),
                tr("快速预览（999 次）", "Preview (999)"),
                tr("仅计算数值", "Estimates only"),
            ],
        )
        self.mode.current(saved.get("mode", 0))
        self.mode.pack(side="right")
        label(row, tr("统计检验", "Testing"), 10, MUTED).pack(side="right", padx=8)
        self.unified = unified = ttk.Frame(rules)
        unified.grid(row=1, columnspan=3, sticky="ew", pady=(9, 0))
        self.origin = ttk.Combobox(
            unified,
            width=22,
            state="readonly",
            values=[
                tr("共同 Normal", "Shared Normal"),
                tr("指定数据库的基线", "Study baseline"),
                tr("载入 B 参数文件", "Load B profile"),
            ],
        )
        self.origin.current(saved.get("origin", 0))
        self.origin.pack(side="left", padx=(0, 9))
        self.origin.bind("<<ComboboxSelected>>", lambda e: self.configure_calibration())
        self.reference = ttk.Combobox(
            unified, width=17, state="readonly", postcommand=self.update_choices
        )
        self.reference.set(saved.get("reference", ""))
        self.profile_line = ttk.Frame(unified)
        ttk.Entry(self.profile_line, textvariable=self.profile, width=10).pack(
            side="left", fill="x", expand=True
        )
        action(
            self.profile_line, tr("选择参数", "Profile"), self.pick_profile, "Small.TButton"
        ).pack(side="right", padx=(6, 0))
        self.tip = tk.StringVar(w)
        ttk.Label(rules, textvariable=self.tip, foreground=TEAL, wraplength=685, font=font(9)).grid(
            row=2, columnspan=3, sticky="w", pady=(6, 9)
        )
        folder_line(box2, tr("结果目录", "Output folder"), self.output, owner.ui)
        self.advanced = advanced = ttk.Frame(box2)

        def more():
            if advanced.winfo_manager():
                advanced.pack_forget()
                adv.configure(text=tr("  对数与访视选项  +", "  Log and visit options  +"))
            else:
                advanced.pack(fill="x", pady=(8, 3))
                adv.configure(text=tr("  收起选项  −", "  Fewer options  −"))
                self.page.after_idle(
                    lambda: self.page.view.yview_moveto(1) if self.page.winfo_exists() else None
                )

        adv = action(
            box2, tr("  对数与访视选项  +", "  Log and visit options  +"), more, "Quiet.TButton"
        )
        adv.pack(anchor="w")
        inputs = ttk.Frame(advanced)
        inputs.pack(fill="x")
        label(inputs, tr("仅 log_ 列指定底数", "Base for log_")).pack(side="left")
        self.base = ttk.Combobox(
            inputs,
            width=13,
            state="readonly",
            values=[tr("未指定", "Unspecified"), "ln", "log10", "log2"],
        )
        self.base.current(saved.get("base", 0))
        self.base.pack(side="left", padx=8)
        label(inputs, tr("对数小数位（可选）", "Decimal places (optional)")).pack(
            side="left", padx=6
        )
        ttk.Entry(inputs, textvariable=self.precision, width=12).pack(
            side="left", fill="x", expand=True
        )
        label(
            advanced,
            tr(
                "按表中数值计算。用 ln_、log2_ 或 log10_ 标记对数列。舍入核查可填写 3 或 指标名=3。",
                "Values are used as supplied. Label columns ln_, log2_ or log10_. For rounding use 3 or Marker=3.",
            ),
            9,
            MUTED,
            wraplength=670,
        ).pack(anchor="w", pady=(7, 1))
        label(
            advanced,
            tr(
                "访视可用 0W、6W 等文件名后缀。自定义时用逗号隔开，首项为基线。",
                "Use visit suffixes such as 0W and 6W. List custom labels separated by commas, baseline first.",
            ),
            9,
            MUTED,
            wraplength=670,
        ).pack(anchor="w")
        if self.base.current() or self.precision.get():
            more()
        self.show(min(saved.get("current", 0), len(self.rows) - 1))
        self.configure_calibration()

    def blank(self):
        return dict(name="", include=True, same=False)

    def store(self):
        if self.current is not None:
            self.rows[self.current].update(
                include=self.include.get(),
                same=self.same.get(),
                **{k: v.get().strip() for k, v in self.val.items()},
            )

    def refresh(self):
        self.store()
        for key in self.list.get_children():
            if int(key) >= len(self.rows):
                self.list.delete(key)
        for i, row in enumerate(self.rows):
            text = ("✓  " if row["include"] else "—  ") + (
                row["name"] or self.tr("新数据库", "New study")
            )
            if self.list.exists(str(i)):
                self.list.item(str(i), text=text)
            else:
                self.list.insert("", "end", iid=str(i), text=text)
        if self.current is not None:
            active = str(self.current)
            if self.list.selection() != (active,):
                self.list.selection_set(active)
            self.list.focus(active)
            self.list.see(active)
        self.update_choices()
        if self.owner.ui.joint is self:
            self.owner.ui.update_state()

    def update_choices(self):
        self.store()
        self.reference.configure(
            values=[row["name"] for row in self.rows if row["include"] and row["name"]]
        )

    def switch(self):
        self.include.set(not self.include.get())
        self.refresh()

    def show(self, i):
        self.current = i
        row = self.rows[i]
        self.include.set(row["include"])
        self.same.set(row.get("same", False))
        for k, v in self.val.items():
            v.set(row.get(k, ""))
        self.toggle()
        self.align_paths()
        if row.get("meta"):
            row["summary"] = self.describe(row["meta"])
        self.control.configure(values=row.get("arms", []))
        self.summary.set(
            row.get(
                "summary", self.tr("请核对库名、目录和对照组。", "Check study, inputs and control.")
            )
        )
        self.refresh()

    def align_paths(self):
        for ent in self.paths:
            ent.icursor("end")
            ent.xview_moveto(1)

    def select(self, event=None):
        selected = [int(x) for x in self.list.selection()]
        if selected and selected[0] != self.current:
            self.store()
            self.show(selected[0])

    def add(self):
        self.store()
        self.rows.append(self.blank())
        self.show(len(self.rows) - 1)

    def remove(self):
        idx = self.current
        self.rows.pop(idx)
        if not self.rows:
            self.rows.append(self.blank())
        self.show(min(len(self.rows) - 1, idx))

    def toggle(self):
        for field in self.right:
            field.configure(state="disabled" if self.same.get() else "normal")

    def configure_calibration(self):
        b = self.scale.get() == "B"
        i = self.origin.current()
        self.origin.configure(state="readonly" if b else "disabled")
        self.reference.configure(state="readonly" if b and i == 1 else "disabled")
        if b:
            self.unified.grid()
        else:
            self.unified.grid_remove()
        self.profile_line.pack_forget()
        self.reference.pack_forget()
        if b and i == 2:
            self.profile_line.pack(side="left", fill="x", expand=True)
        if b and i == 1:
            self.reference.pack(side="left", fill="x", expand=True)
        tips = [
            (
                "各库用自己的基线确定尺度和带宽，独立校正 P 值。",
                "Set scale and bandwidth per study at baseline. Adjust P values within each study.",
            ),
            (
                "按共同 Normal 校准。核对通过后保存 BioEntropy_B.json，单算可直接复用。",
                "Calibrate on shared Normal. Verification saves BioEntropy_B.json for reuse.",
            ),
            (
                "请勾选校准库并指定库名。核对通过后保存 BioEntropy_B.json。",
                "Include the calibration study and choose its name. Verification saves BioEntropy_B.json.",
            ),
            (
                "核对指标、单位、转换方式和共同 Normal，复用已保存的参数。",
                "Check markers, units, transforms and Normal against the saved profile.",
            ),
        ]
        self.tip.set(self.tr(*tips[i + 1 if b else 0]))

    def read_groups(self, row):
        name = study_id(row["name"])
        if not name:
            tables = visit_files(
                row["entropy"], order=row.get("visits", ""), normal=row.get("entropy_normal", "")
            )
            if len(tables) != 1:
                raise ValueError(self.tr("请选择单个数据库目录", "Choose a single study"))
            row["name"] = name = next(iter(tables))
        left = visits_for(row["entropy"], name, row, "entropy")
        base = ["", "ln", "log10", "log2"][self.base.current()]
        table = read_table(next(iter(left.values())), name, False, base)
        arms = list(dict.fromkeys(r.group for r in table.rows.values()))
        options = [
            a
            for a in arms
            if canon(a) in CONTROL | {"control", "对照", "对照组", "vehicle", "ctrl"}
        ]
        if row.get("control") not in arms:
            row["control"] = arms[0] if len(arms) == 1 else options[0] if len(options) == 1 else ""
        row["arms"] = arms
        row["meta"] = (len(arms), len(table.columns), len(left), visit_label(next(iter(left))))
        row["summary"] = self.describe(row["meta"])

    def describe(self, meta):
        a, m, v, w = meta
        return self.tr(
            f"{a} 组   ·   {m} 项指标   ·   {v} 次访视   ·   基线 {w}",
            f"{a} groups   ·   {m} markers   ·   {v} visits   ·   Baseline {w}",
        ) + (self.tr("   仅描述性结果", "   Estimates only") if a == 1 else "")

    def detect(self, alert=False):
        self.store()
        row = self.rows[self.current]
        try:
            self.read_groups(row)
        except Exception as exc:
            row["summary"] = str(exc)[:145]
            row.pop("meta", None)
            row["arms"] = []
            if alert:
                messagebox.showerror(self.win.title(), str(exc), parent=self.win)
        self.show(self.current)

    def preset(self, root):
        data = study_preset(root)
        new = []
        for t, item in data.items():
            row = dict(**self.blank(), **item)
            row["name"] = t
            try:
                self.read_groups(row)
            except Exception as exc:
                row["summary"] = str(exc)[:145]
            new.append(row)
        self.rows = new
        self.show(0)

    def load(self):
        path = filedialog.askdirectory(parent=self.win)
        if path:
            try:
                self.preset(path)
            except Exception as exc:
                messagebox.showerror(self.win.title(), str(exc), parent=self.win)

    def browse(self, key):
        if key.endswith("_normal"):
            p = filedialog.askopenfilename(parent=self.win, filetypes=[("Excel", "*.xlsx *.xlsm")])
        else:
            p = filedialog.askdirectory(parent=self.win)
            if p:
                self.val[key + "_normal"].set(find_normal(p))
        if p:
            self.val[key].set(p)
            self.include.set(True)
            if key == "entropy":
                self.detect()
            else:
                self.refresh()

    def pick_profile(self):
        path = filedialog.askopenfilename(parent=self.win, filetypes=[("BioEntropy B", "*.json")])
        if path:
            self.profile.set(path)

    def destination(self):
        path = filedialog.askdirectory(parent=self.win)
        if path:
            self.output.set(path)

    def options(self, check):
        self.store()
        studies = {}
        for i, row in enumerate(self.rows):
            if not row["include"]:
                continue
            name = study_id(row["name"])
            data = {k: row.get(k, "") for k in self.fields if k != "name"}
            if row["same"]:
                data.update(distance=data["entropy"], distance_normal=data["entropy_normal"])
            if not name or not all(v for k, v in data.items() if k != "visits") or name in studies:
                self.show(i)
                raise ValueError(
                    self.tr(
                        "请填写唯一库名、文件路径和对照组。",
                        "Supply a unique study name, paths and control group.",
                    )
                )
            studies[name] = data
        if not studies or not self.output.get().strip():
            raise ValueError(self.tr("请选择数据库及结果目录", "Choose a study and output folder"))
        prec = self.precision.get().strip()
        parse_precision(prec)
        opts = dict(
            studies=studies,
            precision=prec,
            base=["", "ln", "log10", "log2"][self.base.current()],
            scale_mode=self.scale.get(),
            check_only=check,
            permutations=[9999, 999, 0][self.mode.current()],
        )
        if opts["scale_mode"] == "B":
            kind = opts["calibration"] = ["normal", "baseline", "file"][self.origin.current()]
            if kind == "baseline":
                ref = opts["calibration_study"] = study_id(self.reference.get())
                if ref not in studies:
                    raise ValueError(
                        self.tr(
                            "请指定已勾选的校准库", "Select a calibration study that is included"
                        )
                    )
            if kind == "file":
                opts["calibration_file"] = self.profile.get().strip()
                if not Path(opts["calibration_file"]).is_file():
                    raise ValueError(self.tr("请选择参数文件", "Select a profile"))
        return opts

    def remember(self):
        self.store()
        self.owner.joint_settings = dict(
            current=self.current,
            rows=self.rows,
            scale=self.scale.get(),
            profile=self.profile.get(),
            base=self.base.current(),
            precision=self.precision.get(),
            origin=self.origin.current(),
            reference=self.reference.get(),
            mode=self.mode.current(),
            output=self.output.get(),
        )

    def run(self, check):
        try:
            opts = self.options(check)
            from selection_ui import clinical

            if not clinical(self.win, self.owner.lang, opts):
                return
        except Exception as exc:
            messagebox.showerror(self.win.title(), str(exc), parent=self.win)
            return
        target = self.output.get().strip()
        self.remember()
        self.owner.start_job("joint", opts, target)
