from pathlib import Path
from queue import Queue, Empty
from threading import Thread
from copy import deepcopy
import re
import tkinter as tk
from tkinter import ttk
from PIL import ImageTk
from desk_theme import INK, MUTED, TEAL, LINE, BG, SOFT, icon, wave, label, action, font
from desktop_views import page, panel
from import_catalog import scan, ImportProblem
from joint_visits import study_title
from output_paths import desktop_directory
from tk_localization import messagebox, filedialog

AMBER = "#96500D"


def row(parent, pad=(0, 0), style="TFrame"):
    p = ttk.Frame(parent, style=style)
    p.pack(fill="x", pady=pad)
    return p


def rule(p, gap=10):
    tk.Frame(p, height=1, bg=LINE).pack(fill="x", pady=gap)


def hint(p, text, c=MUTED, size=10, pad=(0, 0)):
    w = label(p, text, size, c, wraplength=580, justify="left", anchor="w")
    w.pack(fill="x", pady=pad)
    w.bind(
        "<Configure>",
        lambda e: (
            w.configure(wraplength=max(e.width - 3, 100))
            if abs(int(float(w.cget("wraplength"))) - e.width + 3) > 1
            else None
        ),
    )
    return w


def glyph(p, kind, sz=26):
    ttk.Label(p, image=icon(p, kind, TEAL, sz)).pack(side="left", padx=(0, 14))


def chip(p, text):
    tk.Label(p, text=text, font=font(9, True), bg=SOFT, fg=TEAL, padx=10, pady=4, bd=0).pack(
        side="left", padx=(0, 10)
    )


def combo(p, values, value, fn, width=12):
    w = ttk.Combobox(p, values=values, state="readonly", width=width)
    if value in values:
        w.current(values.index(value))
    w.bind("<<ComboboxSelected>>", lambda ev: fn(w.get()))
    return w


class QuickStart:
    def __init__(self, ui):
        self.ui = ui
        self.app = ui.app
        self.root = ui.root
        self.tr = ui.tr
        self.catalog = None
        self.busy = False
        self.path = None
        self.stage = 1
        self.animal = None
        self.rows = []
        self.destination = desktop_directory()
        self.method = 0
        self.scale = 0
        self.test = 0
        self.included = []
        self.detail = False

    def refresh(self):
        self.ui.remove("easy")
        if self.ui.current == "easy" and not self.app.running:
            self.ui.show("easy", True)

    def headings(self):
        t = self.tr
        if self.busy:
            return t("正在识别数据", "Checking the folder"), t(
                "查找子文件夹中的实验表和 Normal 表。",
                "Looking for experiment and Normal workbooks.",
            )
        return [
            (
                t("导入数据", "Import data"),
                t("第 1 步，共 3 步    选择文件夹", "Step 1 of 3    Choose a folder"),
            ),
            (
                t("选择要计算的数据", "Choose a dataset"),
                t(
                    "第 2 步，共 3 步    点选一套动物数据或临床数据库",
                    "Step 2 of 3    Choose an animal set or a clinical study",
                ),
            ),
            (
                t("核对并计算", "Review and run"),
                t(
                    "第 3 步，共 3 步    核对分组，再确认计算指标",
                    "Step 3 of 3    Check groups and confirm markers",
                ),
            ),
        ][self.stage - 1]

    def status(self):
        t = self.tr
        if self.busy:
            return t("正在读取文件…", "Reading workbooks…"), str(self.path)
        if not self.catalog:
            return t("本地导入", "Local import"), t(
                "数据保留在本机，原始表格保持不变。",
                "Your workbooks stay on this computer and are read only.",
            )
        if self.stage == 2:
            c = self.catalog
            info = t(f"找到 {c.total} 份 Excel", f"{c.total} Excel files found")
            return info, t(
                "请先查看上方文件提示。", "Check the file notices above."
            ) if c.notes else t(
                "计算结束后，可返回这里选另一套数据。", "You can return here to run another set."
            )
        n = sum(b.get() for b in self.included)
        title = (
            t(f"已选 {n} 个模型", f"Models selected: {n}")
            if self.animal
            else t(f"已选 {n} 个数据库", f"Studies selected: {n}")
        )
        return title, t(
            "下一步勾选指标，确认后开始。", "Confirm markers in the next window."
        ) if n else t("请至少勾选一项。", "Select at least one item.")

    def buttons(self, add):
        if self.stage != 3 or self.busy:
            return
        if not self.animal:
            add("仅核对输入", "Verify only", lambda: self.run(True), "check")
        add("下一步选指标", "Choose markers", self.run, "arrow", True)

    def browse(self):
        if self.busy or self.app.running:
            return
        selection = filedialog.askdirectory(
            parent=self.root,
            mustexist=True,
            initialdir=str(self.path or desktop_directory()),
            title=self.tr(
                "选择数据文件夹，包含子文件夹即可", "Choose the folder containing your data"
            ),
        )
        if selection:
            self.load(Path(selection))

    def load(self, path):
        if self.busy or self.app.running:
            return
        self.busy = True
        self.path = Path(path)
        self.refresh()
        q = Queue()
        english = self.app.lang == "en"

        def collect():
            try:
                q.put(scan(path, english))
            except Exception as e:
                q.put(e)

        def finish():
            try:
                result = q.get_nowait()
            except Empty:
                self.root.after(70, finish)
                return
            self.busy = False
            if isinstance(result, Exception):
                self.path = self.catalog.root if self.catalog else None
                self.refresh()
                messagebox.showerror(
                    self.tr("无法读取文件夹", "Cannot read folder"), str(result), parent=self.root
                )
                return
            self.catalog = result
            self.choices()

        Thread(target=collect, daemon=True).start()
        self.root.after(70, finish)

    def pick_next(self):
        self.choices()
        self.ui.show("easy")

    def choices(self):
        self.stage = 2
        self.animal = None
        self.rows = []
        self.included = []
        self.detail = False
        self.refresh()

    def choose(self, animal=None, studies=None):
        self.animal = animal
        self.rows = deepcopy(animal.experiments if animal else studies)
        self.included = [tk.BooleanVar(self.root, True) for _ in self.rows]
        self.stage = 3
        self.detail = False
        self.refresh()

    def build(self):
        area, body = page(self.ui)
        if self.busy:
            card = panel(body, pad=(28, 28))
            label(card, self.path.name, 14, INK, True).pack(anchor="w")
            wait = ttk.Progressbar(card, mode="indeterminate")
            wait.pack(fill="x", pady=(19, 6))
            wait.start(14)
        elif self.stage == 1:
            self.landing(body)
        elif self.stage == 2:
            self.datasets(body)
        else:
            self.review(body)
        return area

    def landing(self, body):
        t = self.tr
        hero = panel(body, pad=(30, 29))
        art = ImageTk.PhotoImage(wave(370, 176), master=self.root)
        img = ttk.Label(hero, image=art)
        img.image = art
        img.place(relx=1, rely=0.5, anchor="e")
        hero.bind("<Configure>", lambda e: img.place_configure(relx=1 if e.width > 855 else 1.65))
        label(hero, t("从一个文件夹开始", "Start with one folder"), 19, INK, True).pack(
            anchor="w", pady=(2, 9)
        )
        label(
            hero,
            t(
                "选择最外层文件夹，软件会自动查找里面的 Excel 表。",
                "Choose the outer folder. BioEntropy will find the Excel files inside.",
            ),
            10,
            MUTED,
            wraplength=424,
            justify="left",
        ).pack(anchor="w")
        action(
            hero, t("选择数据文件夹", "Choose data folder"), self.browse, "Accent.TButton", "folder"
        ).pack(anchor="w", pady=(24, 0), ipadx=14, ipady=4)
        guide = panel(
            body, t("选到哪一层？", "Which folder should I choose?"), "guide", pad=(26, 20)
        )
        line = row(guide, (0, 5))
        glyph(line, "folder", 21)
        label(line, "Study_Data", 11, INK, True).pack(side="left")
        label(
            line,
            t("   ←   例如，选这一层就可以", "   ←   For example, choose this folder"),
            10,
            TEAL,
            True,
        ).pack(side="left", padx=7)
        for title, info in [
            (
                t("动物", "Animal"),
                t(
                    "有多套同名表时，分开选择和计算。",
                    "Different versions of the same models are kept separate.",
                ),
            ),
            (
                t("临床", "Clinical"),
                t(
                    "自动配对各周数据和 Normal 表，可单独算一个库。",
                    "Visit and Normal files are matched automatically. You can run a single study.",
                ),
            ),
        ]:
            sub = row(guide, (8, 0))
            label(sub, "   └", 10, MUTED).pack(side="left", padx=(0, 8))
            label(sub, title, 10, INK, True, width=9).pack(side="left")
            hint(sub, info, MUTED, 10)
        rule(guide, 15)
        hint(
            guide,
            t(
                "也可以直接选择动物或临床子文件夹。单个 Excel 文件和其他分析请点左侧“更多功能”。",
                "You can also select a subfolder. For a single Excel file or another analysis, use More tools.",
            ),
            MUTED,
            9,
        )

    def more(self):
        from desktop_workspace import SECTIONS

        area, body = page(self.ui)
        t = self.tr
        box = panel(body, pad=(22, 20))
        for i, (key, zh, en) in enumerate(
            [
                (
                    "main",
                    "逐个导入 Excel，设置组别、参照和显示顺序。",
                    "Add individual workbooks and customize groups and references.",
                ),
                (
                    "joint",
                    "手动指定原始表、距离表、Normal 和校准方式。",
                    "Specify entropy and distance folders, Normal files and calibration.",
                ),
                (
                    "g",
                    "用效应量专用目录计算单项、关键指标、六领域和跨模型 g 值。",
                    "Use the effect-size folder for single, pooled, domain and cross-model effects.",
                ),
                (
                    "cross",
                    "选择各模型的动物表，比较两组的 Shannon 熵差。",
                    "Select animal workbooks for a cross-model comparison of Shannon entropy.",
                ),
            ]
        ):
            if i:
                rule(box, 16)
            line = row(box)
            kind, z, e, *_ = SECTIONS[key]
            glyph(line, kind)
            action(
                line, t("打开", "Open"), lambda k=key: self.ui.show(k), "Soft.TButton", "arrow"
            ).pack(side="right", padx=(10, 0))
            label(line, t(z, e), 11, INK, True).pack(anchor="w")
            hint(line, t(zh, en), MUTED, 9, (4, 0))
        return area

    def datasets(self, body):
        t = self.tr
        c = self.catalog
        bar = panel(body, pad=(18, 12))
        glyph(bar, "folder", 22)
        action(bar, t("更换文件夹", "Change folder"), self.browse, "Small.TButton").pack(
            side="right", padx=(12, 0)
        )
        label(bar, c.root.name, 11, INK, True, anchor="w", width=1).pack(fill="x")
        hint(bar, str(c.root), MUTED, 9, (2, 0))
        if c.notes or not (c.animals or c.studies):
            box = panel(body, pad=(18, 14))
            label(
                box,
                t("请检查以下文件", "Files needing attention")
                if c.notes
                else t("没有找到可用的 Excel 表", "No eligible Excel files found"),
                11,
                AMBER,
                True,
            ).pack(anchor="w")
            for text in c.notes:
                hint(box, text, AMBER, 9, (5, 0))
            hint(
                box,
                t(
                    "整理好后点击“更换文件夹”重新选择。也可以从“更多功能”手动导入。",
                    "Select the folder again after fixing the files, or use More tools for manual setup.",
                ),
                MUTED,
                9,
                (6, 0),
            )
        if c.animals:
            title = row(body, (0, 9), "Page.TFrame")
            label(title, t("动物实验", "Animal studies"), 12, INK, True, background=BG).pack(
                side="left"
            )
            if len(c.animals) > 1:
                label(
                    title,
                    t(
                        "每次选一套。指标数见下方，同名表分开计算。",
                        "Choose one version at a time.",
                    ),
                    9,
                    MUTED,
                    background=BG,
                ).pack(side="left", padx=16)
            group = row(body, (0, 14), "Page.TFrame")
            ncol = min(2, len(c.animals))
            for j in range(ncol):
                group.columnconfigure(j, weight=1, uniform="versions")
            names = [x.title(t) for x in c.animals]
            for j, aset in enumerate(c.animals):
                col = j % ncol
                card = ttk.Frame(group, style="Panel.TFrame", padding=(19, 16))
                card.grid(
                    row=j // ncol,
                    column=col,
                    sticky="nsew",
                    padx=(7 if col else 0, 7 if ncol > 1 and not col else 0),
                    pady=(10 if j >= ncol else 0, 0),
                )
                pick = lambda x=aset: self.choose(animal=x)
                name = aset.title(t)
                line = row(card)
                chip(line, t(f"{len(aset.experiments)} 个模型", f"Models: {len(aset.experiments)}"))
                label(line, name, 12, INK, True).pack(side="left")
                if names.count(name) > 1:
                    hint(card, str(aset.folder.relative_to(c.root)), MUTED, 9, (5, 0))
                desc = "    ".join(
                    f"{k} {n}" + t(" 项", " markers") for k, n in aset.counts.items()
                )
                hint(card, desc, MUTED, 10, (10, 13))
                action(
                    card, t("选择这套数据", "Select this set"), pick, "Soft.TButton", "arrow"
                ).pack(anchor="w")

                def interactive(w):
                    if not isinstance(w, ttk.Button):
                        w.configure(cursor="hand2")
                        w.bind("<Button-1>", lambda ev, fn=pick: fn())
                        for item in w.winfo_children():
                            interactive(item)

                interactive(card)
        if c.studies:
            box = panel(body, pad=(19, 16))
            line = row(box)
            if len(c.studies) > 1:
                action(
                    line,
                    t("全部分别计算", "Run all separately"),
                    lambda: self.choose(studies=c.studies),
                    "Small.TButton",
                ).pack(side="right")
            label(line, t("临床实验", "Clinical studies"), 12, INK, True).pack(side="left")
            grid = row(box, (12, 0))
            nc = min(3, len(c.studies))
            for j in range(nc):
                grid.columnconfigure(j, uniform="studies", weight=1)
            for j, study in enumerate(c.studies):
                title = study_title(study.name)
                if study.name == "105and106":
                    title += t("（合库）", " (pooled)")
                action(
                    grid, title, lambda x=study: self.choose(studies=[x]), "Soft.TButton", "clinic"
                ).grid(
                    row=j // nc,
                    column=j % nc,
                    sticky="ew",
                    padx=(10 if j % nc else 0, 0),
                    pady=(0, 6),
                    ipady=2,
                )
            counts = {len(x.weeks) for x in c.studies}
            uniform = len(counts) == 1
            n = next(iter(counts))
            info = t(f"每库 {n} 次访视。", f"{n} visits per study. ") if uniform else ""
            if all(x.dual for x in c.studies):
                info += t(
                    "已找到两套访视表及各自的 Normal。",
                    "Both sets of visits and their Normal files were found.",
                )
            else:
                info += t(
                    "点击库名核对访视表和 Normal。",
                    "Select a study to check its visits and Normal file.",
                )
            hint(box, info, MUTED, 9, (3, 0))

    def header(self):
        if self.animal:
            return self.animal.title(self.tr)
        if len(self.rows) > 1:
            return self.tr("临床数据 · 分库计算", "Clinical studies · Separate runs")
        return self.tr("临床数据  ", "Clinical study  ") + study_title(self.rows[0].name)

    def preview(self, body):
        t = self.tr
        source = panel(body, pad=(18, 11))
        action(source, t("重选数据", "Choose again"), self.choices, "Small.TButton").pack(
            side="left", padx=(0, 15)
        )
        action(
            source,
            t("收起文件", "Hide files") if self.detail else t("查看文件", "Show files"),
            self.toggle_detail,
            "Quiet.TButton",
            "sheet",
        ).pack(side="right")
        label(source, self.header(), 12, INK, True, anchor="w", width=1).pack(fill="x", pady=5)
        if self.detail:
            box = panel(body, t("本次数据来源", "Input files"), "folder")
            for i, x in enumerate(self.rows):
                if i:
                    rule(box)
                if self.animal:
                    hint(box, str(x.files[0]), INK, 9)
                else:
                    label(box, study_title(x.name), 10, TEAL, True).pack(anchor="w")
                    for key, title in [
                        ("entropy", t("熵", "Entropy")),
                        ("distance", t("距离", "Distances")),
                    ]:
                        if key == "distance" and not x.dual:
                            continue
                        if not x.dual:
                            title = t("熵和距离", "Entropy and distances")
                        hint(box, title + "   " + x.spec[key], INK, 9, (5, 0))
                        hint(box, "Normal   " + x.spec[key + "_normal"], MUTED, 9)
                    hint(
                        box,
                        t("访视   ", "Visits   ") + "  ·  ".join(str(w) for w in x.weeks),
                        MUTED,
                        9,
                        (4, 0),
                    )

    def toggle_detail(self):
        self.detail = not self.detail
        self.refresh()

    def review(self, body):
        t = self.tr
        self.preview(body)
        box = panel(body, pad=(20, 15))
        label(
            box,
            t("勾选要计算的模型，核对组别", "Select models and check groups")
            if self.animal
            else t("核对数据库和对照组", "Check studies and control groups"),
            11,
            INK,
            True,
        ).pack(anchor="w")
        grid = row(box, (11, 0))
        titles = (
            [
                t("动物模型", "Model"),
                t("治疗组", "Treatment"),
                t("比较组", "Comparator"),
                t("正常参照", "Normal reference"),
            ]
            if self.animal
            else [
                t("数据库", "Study"),
                t("访视与指标", "Visits and markers"),
                t("参照表", "Reference"),
                t("对照组", "Control"),
            ]
        )
        for col, title in enumerate(titles):
            grid.columnconfigure(col, weight=1 if col else 0)
            label(grid, title, 9, MUTED).grid(
                row=0, column=col, sticky="w", padx=(4, 16), pady=(0, 4)
            )
        for i, x in enumerate(self.rows):
            name = x.name if self.animal else study_title(x.name)
            if self.animal:
                name += t(
                    f"   {self.animal.counts[x.name]} 项", f"   ({self.animal.counts[x.name]})"
                )
            ttk.Checkbutton(
                grid, variable=self.included[i], command=self.ui.update_state, text=name
            ).grid(row=i + 1, column=0, sticky="w", padx=(0, 20), pady=6)
            if self.animal:
                for col, field in enumerate(["treatment", "comparator", "reference"], 1):
                    combo(
                        grid,
                        x.groups,
                        getattr(x, field),
                        lambda v, k=field, e=x: setattr(e, k, v),
                        width=12,
                    ).grid(row=i + 1, column=col, sticky="ew", padx=(0, 9), pady=4)
            else:
                n, k = len(x.weeks), x.markers
                label(
                    grid, t(f"{n} 次访视  ·  {k} 项指标", f"{n} visits  ·  {k} markers"), 10, INK
                ).grid(row=i + 1, column=1, sticky="w")
                label(grid, "Normal × " + ("2" if x.dual else "1"), 10, TEAL).grid(
                    row=i + 1, column=2, sticky="w"
                )
                combo(
                    grid, list(x.arms), x.control, lambda v, e=x: setattr(e, "control", v), width=14
                ).grid(row=i + 1, column=3, sticky="ew")
        if self.animal:
            for name, items in self.animal.warnings.items():
                if not items:
                    continue
                stats = []
                for marker, lo, hi in items:
                    count = str(lo) if lo == hi else f"{lo}–{hi}"
                    stats.append(
                        t(
                            f"{marker} 每组测了 {count} 只",
                            f"{marker} measured in {count} animals per group",
                        )
                    )
                hint(
                    box,
                    name
                    + "   "
                    + t("，", ", ").join(stats)
                    + t(
                        "。下一步勾选指标时，可查看各组有多少只数据完整。",
                        ". Check complete animal counts in the next step.",
                    ),
                    AMBER,
                    9,
                    (8, 0),
                )
        else:
            info = []
            if any(s.dual for s in self.rows):
                info.append(
                    t(
                        "用 02 文件夹的数据算熵，用 03 的数据算马氏距离和能量距离。两边各用对应的 Normal。",
                        "For paired inputs, 02 supplies entropy and 03 supplies both distances. Each has its own Normal file.",
                    )
                )
            if any(not s.dual for s in self.rows):
                info.append(
                    t(
                        "单套数据的熵和距离共用一套访视表及 Normal。",
                        "Single sets use one visit series and Normal file for all measures.",
                    )
                )
            hint(box, " ".join(info), MUTED, 9, (9, 0))
        self.settings(body)

    def settings(self, body):
        t = self.tr
        box = panel(body, pad=(20, 15))
        grid = row(box)
        grid.columnconfigure(0, weight=1, uniform="options")
        grid.columnconfigure(1, weight=1, uniform="options")
        label(
            grid,
            t("计算方法", "Measures")
            if self.animal
            else t("熵的标准化方式", "Entropy calibration"),
            10,
            INK,
            True,
        ).grid(row=0, column=0, sticky="w")
        label(grid, t("显著性检验", "Significance testing"), 10, INK, True).grid(
            row=0, column=1, sticky="w", padx=(8, 0)
        )
        if self.animal:
            methods = [
                t("马氏距离 + Shannon 熵", "Mahalanobis distance + Shannon"),
                t("马氏距离 + Rényi 二阶熵", "Mahalanobis distance + Rényi 2"),
                t("马氏距离 + 能量距离", "Mahalanobis + energy distance"),
                t("仅马氏距离", "Mahalanobis distance only"),
            ]
            key = "method"
        else:
            methods = [
                t("A   各库使用自己的基线", "A   Each study’s baseline"),
                t("B   使用共同 Normal", "B   Shared Normal"),
            ]
            key = "scale"
        tests = [
            t("标准检验  ·  9,999 次置换", "Standard  ·  9,999 permutations"),
            t("快速预览  ·  999 次置换", "Preview  ·  999 permutations"),
            t("仅算数值  ·  不计算 P 值", "Estimates only  ·  No P values"),
        ]
        for col, (field, values) in enumerate([(key, methods), ("test", tests)]):
            combo(
                grid,
                values,
                values[getattr(self, field)],
                lambda v, f=field, vs=values: setattr(self, f, vs.index(v)),
            ).grid(
                row=1, column=col, padx=(8 if col else 0, 0 if col else 8), pady=(7, 0), sticky="ew"
            )
        if not self.animal:
            hint(
                box,
                t(
                    "同时计算马氏距离、Shannon 熵和能量距离。计算前会核对患者、访视及两套数据。",
                    "Run all three measures after checking participants, visits and input values.",
                ),
                MUTED,
                9,
                (10, 0),
            )
        rule(box, 14)
        line = row(box)
        action(line, t("更改位置", "Change location"), self.pick_output, "Small.TButton").pack(
            side="right", padx=(14, 0)
        )
        label(line, t("结果保存到", "Save results to"), 10, INK, True).pack(anchor="w")
        self.path_label = hint(line, "", MUTED, 9, (3, 0))
        self.display_output()

    def pick_output(self):
        dest = filedialog.askdirectory(
            parent=self.root,
            title=self.tr("选择结果保存位置", "Where to save results"),
            initialdir=str(self.destination),
            mustexist=True,
        )
        if dest:
            self.destination = Path(dest)
            self.display_output()

    def output_name(self, check=False):
        t = self.tr
        if self.animal:
            s = t("动物_", "Animals_") + self.header()
        elif len(self.rows) > 1:
            s = t("临床_分库计算", "Clinical_Separate")
        else:
            s = t("临床_", "Clinical_") + study_title(self.rows[0].name)
        if check:
            s += t("_核查", "_Review")
        return "BioEntropy_" + re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", s)[:70].rstrip(" .")

    def display_output(self):
        from output_paths import available_output

        dest = available_output(self.destination / self.output_name())
        self.path_label.configure(text=str(dest))

    def build_inputs(self):
        t = self.tr
        picked = [e for e, v in zip(self.rows, self.included) if v.get()]
        if not picked:
            raise ImportProblem(t("请至少勾选一个模型或数据库。", "Select a model or study first."))
        for x in picked:
            if self.animal:
                roles = [x.treatment, x.comparator, x.reference]
                if not all(v in x.groups for v in roles) or x.treatment == x.comparator:
                    raise ImportProblem(
                        x.name
                        + t(
                            "  请核对治疗组、比较组和正常参照。",
                            "  Check the treatment, comparator and reference.",
                        )
                    )
            elif x.control not in x.arms:
                raise ImportProblem(
                    study_title(x.name) + t("  请选择对照组。", "  Choose the control group.")
                )
        if self.animal:
            self.catalog.check_files(f for x in picked for f in x.files)
        else:
            self.catalog.check_studies(picked)
        return picked

    def run(self, check=False):
        from selection_ui import clinical, animals
        from metric_selection import METHODS

        if self.busy or self.app.running:
            return
        t = self.tr
        try:
            picked = self.build_inputs()
            n = [9999, 999, 0][self.test]
            title = (
                t("确认并核对", "Verify inputs") if check else t("确认并计算", "Confirm and run")
            )
            name = self.output_name(check)
            if self.animal:
                payload = deepcopy(picked)
                for e in payload:
                    e.enabled = True
                if not animals(self.app, payload, confirm_text=title):
                    return
                self.catalog.check_files(f for x in picked for f in x.files)
                self.app.start_job(
                    "auto",
                    payload,
                    str(self.destination),
                    method=list(METHODS.values())[self.method],
                    quick_name=name,
                    quick_n=n,
                )
            else:
                opts = dict(
                    studies={x.name: dict(x.spec, control=x.control) for x in picked},
                    base="",
                    precision="",
                    scale_mode=["A", "B"][self.scale],
                    check_only=check,
                    permutations=n,
                )
                if self.scale:
                    opts.update(calibration="normal")
                if not clinical(self.root, self.app.lang, opts, confirm_text=title):
                    return
                self.catalog.check_studies(picked)
                self.app.start_job("joint", opts, str(self.destination), quick_name=name)
            self.display_output()
        except Exception as exc:
            messagebox.showerror(t("请核对输入", "Check your inputs"), str(exc), parent=self.root)
