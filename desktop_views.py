from pathlib import Path
import os
import copy
import tkinter as tk
from tkinter import ttk
from PIL import ImageTk, Image
from desk_theme import INK, LINE, MUTED, TEAL, WHITE, icon, wave, font, action, label, Scroll
from tk_localization import ChoiceVar, messagebox, filedialog
from experiment_config import NONE, EXTERNAL, discover
from metric_selection import METHODS


def panel(parent, title=None, ico=None, pad=(20, 17)):
    box = ttk.Frame(parent, style="Panel.TFrame", padding=pad)
    box.pack(fill="x", pady=(0, 14))
    if title:
        head = ttk.Frame(box)
        head.pack(fill="x", pady=(0, 12))
        if ico:
            ttk.Label(head, image=icon(head, ico, TEAL, 20)).pack(side="left", padx=(0, 9))
        label(head, title, 12, INK, True).pack(side="left")
    return box


def page(ui):
    area = Scroll(ui.stage)
    box = ttk.Frame(area.content, padding=(23, 19, 23, 5), style="Page.TFrame")
    box.pack(fill="both", expand=True)
    return area, box


def tree(parent, keys, widths, height):
    frame = ttk.Frame(parent)
    frame.pack(fill="x")
    frame.columnconfigure(0, weight=1)
    tbl = ttk.Treeview(frame, show="headings", columns=keys, height=height, selectmode="browse")
    for key, w in zip(keys, widths):
        tbl.column(
            key, width=w, minwidth=min(w, 80), anchor="w" if key in ("file", "note") else "center"
        )
        tbl.heading(key, anchor="w" if key in ("file", "note") else "center")
    bar = ttk.Scrollbar(frame, orient="vertical", command=tbl.yview)

    def scroll(first, last):
        bar.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            bar.grid_remove()
        else:
            bar.grid()

    tbl.configure(yscrollcommand=scroll)
    tbl.grid(row=0, column=0, sticky="ew")
    bar.grid(row=0, column=1, sticky="ns")
    tbl.tag_configure("stripe", background="#F7FAFC")
    return tbl


def build_regular(ui):
    from desktop_app import INFERENCE_OPTIONS

    a = ui.app
    area, body = page(ui)
    a.canvas = area.view

    def btn(p, zh, en, fn, symbol=None, style="TButton", control=True):
        b = action(p, "", fn, style, symbol)
        if symbol:
            zh, en = "  " + zh, "  " + en
        if control:
            a.controls.append(b)
        return a.text(b, zh, en)

    def lab(p, zh, en, size=10, color=INK, bold=False, **opts):
        return a.text(label(p, "", size, color, bold, **opts), zh, en)

    ui.empty = ttk.Frame(body, style="Panel.TFrame", padding=(28, 22, 6, 20))
    ui.empty.pack(fill="x", pady=(0, 16))
    hero = ui.empty
    graph = ttk.Label(hero, background=WHITE)
    graph.picture = ImageTk.PhotoImage(wave(458, 198), master=a.root)
    graph.configure(image=graph.picture)
    graph.place(relx=1, rely=0.5, anchor="e")
    intro = ttk.Frame(hero)
    intro.pack(anchor="w", pady=15)
    tag = ttk.Frame(intro)
    tag.pack(anchor="w")
    ttk.Label(tag, image=icon(tag, "sheet", TEAL, 19)).pack(side="left", padx=(0, 7))
    lab(tag, "Excel 数据导入", "Excel import", 10, TEAL, True).pack(side="left")
    lab(intro, "导入实验数据", "Import experiment data", 18, INK, True).pack(
        anchor="w", pady=(7, 5)
    )
    lab(
        intro,
        "可多选工作簿，也可以一次载入整个文件夹。",
        "Select one or more workbooks or a folder.",
        10,
        MUTED,
    ).pack(anchor="w")
    choice = ttk.Frame(intro)
    choice.pack(anchor="w", pady=(20, 0))
    ui.first_button = btn(
        choice, "添加 Excel 文件", "Add Excel files", a.select_files, "plus", "Accent.TButton"
    )
    ui.first_button.pack(side="left")
    btn(choice, "添加文件夹", "Add folder", a.select_folder, "folder").pack(side="left", padx=10)
    ui.loaded = ttk.Frame(body, style="Panel.TFrame", padding=(18, 14, 18, 12))
    top = ttk.Frame(ui.loaded)
    top.pack(fill="x", pady=(0, 10))
    ui.switches = []
    for id in ("groups", "files"):
        b = action(top, "", lambda key=id: swap_data(ui, key), "Soft.TButton")
        b.pack(side="left", padx=(0, 6))
        ui.switches.append(b)
    btn(top, "清空", "Clear", a.clear_files, None, "Danger.TButton").pack(side="right")
    btn(top, "文件夹", "Folder", a.select_folder, "folder", "Small.TButton").pack(
        side="right", padx=(6, 5)
    )
    btn(top, "添加 Excel", "Add files", a.select_files, "plus", "Small.TButton").pack(side="right")
    ui.sections = {v: ttk.Frame(ui.loaded) for v in ("groups", "files")}
    ui.data_tab = "groups"
    filepanel = ui.sections["files"]
    a.files = tree(
        filepanel,
        ("file", "type", "experiment", "week", "records", "note"),
        (183, 124, 100, 100, 70, 184),
        6,
    )
    ttk.Label(filepanel, textvariable=a.path, foreground=MUTED, wraplength=780).pack(
        anchor="w", pady=(9, 0)
    )
    groups = ui.sections["groups"]
    a.exptree = tree(
        groups,
        ("run", "experiment", "type", "treatment", "comparator", "reference"),
        (56, 100, 124, 124, 146, 145),
        3,
    )
    a.exptree.bind("<<TreeviewSelect>>", a.select_experiment)

    def flip(ev):
        tree = a.exptree
        row = tree.identify_row(ev.y)
        if not row or a.running or tree.identify_column(ev.x) != "#1":
            return
        tree.selection_set(row)
        a.select_experiment()
        a.enabled.set(not a.enabled.get())
        a.commit()
        return "break"

    a.exptree.bind("<Button-1>", flip)
    form = ttk.Frame(groups)
    form.pack(fill="x", pady=(9, 0))
    for i in range(3):
        form.columnconfigure(i, weight=1, uniform="roles")
    a.role_vars = {}
    a.role_boxes = {}
    for i, (key, zh, en) in enumerate(
        [
            ("treatment", "治疗组", "Treatment"),
            ("comparator", "比较组 / 模型组", "Comparator / model"),
            ("reference", "正常参照", "Normal reference"),
        ]
    ):
        pad = (0 if i == 0 else 6, 0 if i == 2 else 6)
        lab(form, zh, en, 9, MUTED).grid(row=0, column=i, sticky="w", padx=pad, pady=(0, 3))
        v = a.role_vars[key] = ChoiceVar(a, value=NONE)
        box = a.role_boxes[key] = ttk.Combobox(form, textvariable=v, state="disabled", width=12)
        box.grid(row=1, column=i, padx=pad, sticky="ew")
        box.bind("<<ComboboxSelected>>", a.commit)
    row = ttk.Frame(groups)
    row.pack(fill="x", pady=(8, 0))
    a.enabled = tk.BooleanVar(a.root, value=True)
    a.enablebox = a.text(
        ttk.Checkbutton(row, variable=a.enabled, command=a.commit), "参与计算", "Include study"
    )
    a.enablebox.pack(side="left")
    for zh, en, fn, symbol in [
        ("显示顺序", "Order", lambda: order_view(ui), "order"),
        ("参照清单", "References", a.reference_files, None),
        ("正常范围", "Ranges", lambda: a.attach("range_files"), None),
        ("Normal 样本", "Normal data", lambda: a.attach("normal_files"), None),
    ]:
        btn(row, zh, en, fn, symbol, "Small.TButton").pack(side="right", padx=(5, 0))
    ttk.Label(
        groups,
        textvariable=a.reference_note,
        font=font(9),
        foreground=MUTED,
        anchor="w",
        wraplength=730,
    ).pack(anchor="w", pady=(5, 0))
    ui.order_panel = ttk.Frame(groups)
    a.orderlist = tk.Listbox(
        ui.order_panel,
        height=5,
        bd=0,
        highlightthickness=1,
        highlightbackground=LINE,
        selectbackground=TEAL,
        activestyle="none",
        exportselection=False,
        font=font(),
    )
    a.orderlist.pack(side="left", fill="x", expand=True, pady=5)
    a.drag_index = None
    for name, fn in [
        ("<Button-1>", a.drag_start),
        ("<B1-Motion>", a.drag_move),
        ("<ButtonRelease-1>", a.commit),
    ]:
        a.orderlist.bind(name, fn)
    orderbar = ttk.Frame(ui.order_panel)
    orderbar.pack(side="right", padx=(8, 0))
    for zh, en, fn in [
        ("上移", "Move up", lambda: a.move(-1)),
        ("下移", "Move down", lambda: a.move(1)),
        ("恢复顺序", "Reset order", a.reset_order),
    ]:
        btn(orderbar, zh, en, fn, None, "Small.TButton").pack(fill="x", pady=2)
    ui.settings = panel(body)
    head = ttk.Frame(ui.settings)
    head.pack(fill="x", pady=(0, 12))
    ttk.Label(head, image=icon(head, "gear", TEAL, 19)).pack(side="left", padx=(0, 8))
    lab(head, "分析设置", "Analysis settings", 12, INK, True).pack(side="left")
    btn(head, "计算规则", "Methods", a.show_methods, "guide", "Quiet.TButton", False).pack(
        side="right"
    )
    form = ttk.Frame(ui.settings)
    form.pack(fill="x")
    form.columnconfigure(0, weight=1, uniform="width")
    form.columnconfigure(1, weight=1, uniform="width")
    for i, (key, zh, en, var, choices) in enumerate(
        [
            ("methodbox", "熵 / 距离方法", "Entropy / distance", a.method, METHODS),
            ("inferencebox", "显著性检验", "Statistical test", a.inference, INFERENCE_OPTIONS),
        ]
    ):
        pad = (0, 9) if i == 0 else (9, 0)
        lab(form, zh, en, 10).grid(row=0, column=i, sticky="w", padx=pad)
        combo = ttk.Combobox(
            form, values=list(choices), textvariable=var, state="readonly", width=16
        )
        combo.grid(row=1, column=i, pady=(6, 14), padx=pad, sticky="ew")
        setattr(a, key, combo)
    lab(form, "结果目录", "Output folder").grid(row=2, column=0, sticky="w")
    line = ttk.Frame(form)
    line.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0))
    a.output_button = btn(line, "选择", "Browse", a.choose_output, "folder", "Small.TButton")
    a.output_button.pack(side="right", padx=(8, 0))
    a.output_entry = ttk.Entry(line, textvariable=a.output, width=12)
    a.output_entry.pack(side="left", fill="x", expand=True)
    lab(
        form,
        "同名文件夹自动追加序号，保留已有结果。",
        "Existing folders are preserved with a numbered output name.",
        9,
        MUTED,
    ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 0))
    ui.assist = panel(body, pad=(19, 9))
    ttk.Label(ui.assist, image=icon(ui.assist, "guide", TEAL, 19)).pack(side="left", padx=(0, 9))
    lab(ui.assist, "数据准备", "Data preparation", 10, INK, True).pack(side="left")
    btn(
        ui.assist,
        "导出模板",
        "Export templates",
        a.templates_dialog,
        "down",
        "Small.TButton",
        False,
    ).pack(side="right")
    btn(ui.assist, "填写说明", "Input guide", a.show_guide, None, "Quiet.TButton", False).pack(
        side="right", padx=(0, 7)
    )
    ui.check = btn(ui.buttons, "检查输入", "Check inputs", a.check_inputs, "check", "TButton")
    a.run_button = btn(
        ui.buttons, "开始分析", "Run analysis", a.start, "play", "Accent.TButton", False
    )
    return area


def order_view(ui):
    if ui.order_panel.winfo_manager():
        ui.order_panel.pack_forget()
    else:
        ui.order_panel.pack(fill="x", pady=(8, 0))


def swap_data(ui, key):
    a = ui.app
    ui.data_tab = key
    total = sum(len(e.files) for e in a.experiments)
    for i, (k, f) in enumerate(ui.sections.items()):
        f.pack_forget()
        title = [ui.tr("实验分组", "Groups"), ui.tr("文件", "Files")][i]
        cnt = [len(a.experiments), total][i]
        ui.switches[i].configure(
            text=f"{title}   {cnt}", style="Soft.TButton" if key == k else "Quiet.TButton"
        )
    ui.sections[key].pack(fill="x")


def show_data(ui):
    a = ui.app
    if a.experiments:
        ui.empty.pack_forget()
        ui.assist.pack_forget()
        if not ui.loaded.winfo_manager():
            ui.loaded.pack(fill="x", before=ui.settings, pady=(0, 14))
        a.exptree.configure(height=min(4, len(a.experiments)))
        a.files.configure(height=max(3, min(7, len(a.files.get_children()))))
        swap_data(ui, "groups")
        for tree0 in (a.exptree, a.files):
            for i, id in enumerate(tree0.get_children()):
                tree0.item(id, tags=("stripe",) if i % 2 else ())
    else:
        ui.loaded.pack_forget()
        if not ui.empty.winfo_manager():
            ui.empty.pack(fill="x", before=ui.settings, pady=(0, 16))
        if not ui.assist.winfo_manager():
            ui.assist.pack(fill="x", pady=(0, 14))
        ui.order_panel.pack_forget()
    a.canvas.yview_moveto(0)


def folder_line(parent, title, var, ui, disabled=False):
    label(parent, title).pack(anchor="w", pady=(6, 5))
    bar = ttk.Frame(parent)
    bar.pack(fill="x", pady=(0, 9))

    def choose():
        p = filedialog.askdirectory(parent=ui.root, title=title)
        if p:
            var.set(p)

    state = "disabled" if disabled else "normal"
    action(bar, ui.tr("选择", "Browse"), choose, "Small.TButton", "folder", state=state).pack(
        side="right", padx=(9, 0)
    )
    ent = ttk.Entry(bar, textvariable=var, width=18, state=state)
    ent.pack(side="left", fill="x", expand=True)
    return ent


def estimates_page(ui):
    area, body = page(ui)
    tr = ui.tr
    if not ui.g_dest.get():
        ui.g_dest.set(ui.app.output.get())
    box = panel(body, tr("输入与输出", "Input and output"), "folder")
    folder_line(box, tr("G 值数据总目录", "Root folder for Hedges’ g"), ui.g_source, ui)
    label(
        box,
        tr(
            "选择包含单指标、模型内合并、跨模型及马氏距离数据的上级文件夹。",
            "Choose the parent of the individual, within-model, cross-model and NMD folders.",
        ),
        9,
        MUTED,
        wraplength=710,
    ).pack(anchor="w", pady=(0, 13))
    folder_line(box, tr("结果目录", "Output folder"), ui.g_dest, ui)
    box = panel(body, tr("分析范围", "Analyses"), "g")
    box0 = ttk.Frame(box)
    box0.pack(fill="x")
    for i, (a, b, c, d) in enumerate(
        [
            (
                "单项指标",
                "Individual endpoints",
                "按各指标实测动物计算 Hedges’ g。",
                "Use observations available for each endpoint.",
            ),
            (
                "关键指标合并",
                "Key endpoints",
                "模型内等权平均，逐项删除核查。",
                "Equal weights with leave-one-endpoint-out checks.",
            ),
            (
                "跨模型合并",
                "Across models",
                "六项指标与马氏距离，修正 HK 与 BH 校正。",
                "Six endpoints plus NMD with modified HK and BH adjustment.",
            ),
            (
                "六领域合并",
                "Six domains",
                "核对动物编号后，六个领域各占 1/6。",
                "Match animal IDs and assign equal weight to each domain.",
            ),
        ]
    ):
        label(box0, tr(a, b), 10, INK, True).grid(row=i, column=0, sticky="w", pady=8, padx=(0, 25))
        label(box0, tr(c, d), 10, MUTED, wraplength=520).grid(row=i, column=1, sticky="w", pady=8)
    return area


class Cross:
    def __init__(self, ui):
        from shannon_cross_dialog import default_comparisons

        self.ui = ui
        a = ui.app
        tr = ui.tr
        self.area, body = page(ui)
        box = panel(body)
        bar = ttk.Frame(box)
        bar.pack(fill="x", pady=(0, 12))
        label(bar, tr("动物模型", "Animal models"), 12, INK, True).pack(side="left")
        action(
            bar, tr("选择工作簿", "Choose workbooks"), self.choose, "Soft.TButton", "sheet"
        ).pack(side="right")
        self.rows = []
        self.grid = ttk.Frame(box)
        self.grid.pack(fill="x")
        saved = getattr(ui, "cross_state", None)
        self.dest = tk.StringVar(a.root, value=saved[1] if saved else a.output.get())
        original = copy.deepcopy([e for e in a.experiments if e.enabled and e.kind == "animal"])
        self.populate(saved[0] if saved else default_comparisons(original))
        label(
            box,
            tr(
                "熵差按比较组减治疗组计算。KK 默认选中剂量，请核对各行的参照组。",
                "The difference is comparator minus treatment. Check the KK middle dose and each reference.",
            ),
            9,
            MUTED,
            wraplength=715,
        ).pack(anchor="w", pady=(14, 2))
        form = panel(body, tr("检验与导出", "Testing and export"), "gear")
        row = ttk.Frame(form)
        row.pack(fill="x", pady=(0, 10))
        label(row, tr("联合置换", "Joint permutations")).pack(side="left")
        self.mode = ttk.Combobox(
            row,
            width=24,
            state="readonly",
            values=[
                tr("标准检验（19,999 次）", "Standard (19,999)"),
                tr("快速预览（999 次）", "Preview (999)"),
            ],
        )
        from desktop_app import INFERENCE_OPTIONS

        self.mode.current(saved[2] if saved else int(INFERENCE_OPTIONS[a.inference.get()] == 999))
        self.mode.pack(side="left", padx=10)
        label(
            form,
            tr(
                "组内重抽样 5,000 次，提供探索性区间、Holm 校正及逐一删除模型核查。",
                "5,000 within-arm bootstrap draws, exploratory intervals, Holm correction and leave-one-model-out checks.",
            ),
            9,
            MUTED,
            wraplength=724,
        ).pack(anchor="w", pady=(2, 11))
        folder_line(form, tr("结果目录", "Output folder"), self.dest, ui)

    def populate(self, experiments):
        tr = self.ui.tr
        for child in self.grid.winfo_children():
            child.destroy()
        self.rows.clear()
        for i, (z, e) in enumerate(
            [
                ("纳入", "Use"),
                ("模型", "Model"),
                ("比较组", "Comparator"),
                ("治疗组", "Treatment"),
                ("正常参照", "Normal reference"),
            ]
        ):
            ttk.Label(
                self.grid,
                text=tr(z, e),
                padding=8,
                font=font(9, True),
                background="#EEF4F8",
                foreground=MUTED,
            ).grid(row=0, column=i, sticky="ew")
            if i >= 2:
                self.grid.columnconfigure(i, weight=1, uniform="role")
        if not experiments:
            label(
                self.grid,
                tr("请选择至少两个动物模型的工作簿。", "Select workbooks for at least two models."),
                10,
                MUTED,
            ).grid(row=1, column=0, columnspan=5, pady=30)
        for i, e in enumerate(experiments, 1):
            use = tk.BooleanVar(self.grid, value=e.enabled)
            ttk.Checkbutton(self.grid, variable=use).grid(row=i, column=0, pady=7)
            label(self.grid, e.name, 10, INK, True, wraplength=138).grid(
                row=i, column=1, padx=8, sticky="w"
            )
            variables = []
            for j, key in enumerate(("comparator", "treatment", "reference"), 2):
                values = list(e.groups)
                if key == "reference" and e.normal_files:
                    values.append(EXTERNAL)
                v = tk.StringVar(self.grid, value=getattr(e, key))
                variables.append(v)
                ttk.Combobox(
                    self.grid, values=values, textvariable=v, width=8, state="readonly"
                ).grid(row=i, column=j, padx=6, pady=6, sticky="ew")
            self.rows.append((e, use, *variables))

    def choose(self):
        from shannon_cross_dialog import default_comparisons

        ui = self.ui
        files = filedialog.askopenfilenames(
            parent=ui.root,
            title=ui.tr("选择动物工作簿", "Select animal workbooks"),
            filetypes=[("Excel", "*.xlsx *.xls")],
        )
        if not files:
            return
        try:
            es = discover(files)
            if any(e.kind != "animal" for e in es):
                raise ValueError(ui.tr("请选择动物工作簿。", "Select animal workbooks only."))
            self.populate(default_comparisons(es))
        except Exception as ex:
            messagebox.showerror("Shannon", str(ex), parent=ui.root)

    def collect(self):
        items = []
        for e, enabled, comp, treat, normal in self.rows:
            row = copy.deepcopy(e)
            row.enabled = enabled.get()
            row.comparator = comp.get()
            row.treatment = treat.get()
            row.reference = normal.get()
            items.append(row)
        return items

    def keep(self):
        self.ui.cross_state = (self.collect(), self.dest.get(), self.mode.current())

    def run(self):
        from shannon_cross_model import prepare
        from selection_ui import animals

        ui = self.ui
        try:
            es = [e for e in self.collect() if e.enabled]
            if not self.dest.get().strip():
                raise ValueError(ui.tr("请选择结果目录。", "Choose an output folder."))
            if not animals(ui.app, es, ui.root):
                return
            prepare(es)
        except Exception as ex:
            messagebox.showerror("Shannon", str(ex), parent=ui.root)
            return
        ui.app.start_job(
            "shannon_cross",
            es,
            self.dest.get().strip(),
            cross_permutations=[19999, 999][self.mode.current()],
        )


def cross_page(ui):
    ui.cross = Cross(ui)
    return ui.cross.area


class Gallery:
    def __init__(self, ui):
        self.ui = ui
        self.timer = None
        self.picture = None
        self.busy = False
        self.active = None
        self.report = None
        self.indexed = False
        self.files = []
        tr = ui.tr
        page = self.page = ttk.Frame(ui.stage, style="Page.TFrame", padding=(23, 18))
        box = ttk.Frame(page, style="Panel.TFrame", padding=17)
        box.pack(fill="both", expand=True)
        f = ui.browse_path or ui.app.last
        root = Path(f) if f else None
        if root and root.is_file():
            root = root.parent
        if root and root.is_dir():
            self.report = next(
                (
                    root / name
                    for name in ["查看结果.html", "Results.html"]
                    if (root / name).is_file()
                ),
                None,
            )
            books = sorted(p for p in root.glob("*.xlsx") if not p.name.startswith("~$"))
            for sub in ("绘图数据", "Plot data", "Plot_data", "PlotData"):
                folder = root / sub
                if folder.is_dir():
                    books.extend(
                        p for p in sorted(folder.rglob("*.xlsx")) if not p.name.startswith("~$")
                    )
            for sub in ["图表", "figures", "Figures", ""]:
                folder = root / sub
                if folder.is_dir():
                    plots = folder.rglob("*.png") if sub else root.glob("*.png")
                    self.files.extend(p for p in sorted(plots) if p not in self.files)
            indexed = root / "结果表.xlsx"
            self.indexed = (root / "图表索引.json").is_file()
            if indexed.is_file() and not self.indexed:
                from zipfile import ZipFile, BadZipFile

                try:
                    with ZipFile(indexed) as archive:
                        xml = archive.read("xl/workbook.xml").decode("utf-8")
                        self.indexed = any(x in xml for x in ("图表索引", "Figure index"))
                except (OSError, BadZipFile, UnicodeError, KeyError, RuntimeError):
                    self.indexed = False
            if books or self.report or self.files or self.indexed:
                self.active = root
        if not self.active:
            empty = ttk.Frame(box)
            empty.place(relx=0.5, rely=0.46, anchor="center")
            ttk.Label(empty, image=icon(empty, "chart", TEAL, 42)).pack()
            label(
                empty,
                tr(
                    "选择已有的结果目录" if not f else "当前目录没有可预览的结果",
                    "Select a previous run" if not f else "No results found in this folder",
                ),
                14,
                INK,
                True,
            ).pack(pady=12)
            label(
                empty,
                tr(
                    "计算完成后，可在这里浏览图表和导出文件。",
                    "Your figures and workbooks will appear here after analysis.",
                ),
                10,
                MUTED,
            ).pack()
            return
        top = ttk.Frame(box)
        top.pack(fill="x", pady=(0, 10))
        if books:
            self.book = ttk.Combobox(
                top, values=[str(v.relative_to(root)) for v in books], width=28, state="readonly"
            )
            self.book.current(
                next(
                    (i for i, e in enumerate(books) if e.name in ["结果表.xlsx", "Results.xlsx"]), 0
                )
            )
            action(
                top,
                tr("打开表格", "Open workbook"),
                lambda: self.open(books[self.book.current()]),
                "Soft.TButton",
                "sheet",
            ).pack(side="right")
            self.book.pack(side="right", padx=(0, 8))
        label(top, root.name, 11, INK, True, width=1).pack(
            side="left", fill="x", expand=True, padx=(0, 12)
        )
        if not self.files:
            label(
                box,
                tr("可打开此目录中的表格或报告。", "Open an available workbook or report."),
                10,
                MUTED,
            ).pack(expand=True)
            return
        bar = ttk.Frame(box)
        bar.pack(fill="x", pady=(0, 7))
        self.picker = ttk.Combobox(
            bar,
            width=16,
            state="readonly",
            values=[
                (p.parent.name + "   /   " if p.parent.parent != root and p.parent != root else "")
                + p.stem
                for p in self.files
            ],
        )
        self.picker.pack(side="left", fill="x", expand=True)
        self.picker.current(0)
        self.picker.bind("<<ComboboxSelected>>", self.repaint)
        for caption, fn in [
            (tr("上一张", "Previous"), lambda: self.step(-1)),
            (tr("下一张", "Next"), lambda: self.step(1)),
            (tr("查看原图", "Original"), self.open_current),
        ]:
            action(bar, caption, fn, "Small.TButton").pack(side="left", padx=(7, 0))
        self.count = label(box, "", 9, MUTED)
        self.count.pack(side="bottom")
        self.display = tk.Canvas(
            box, bg=WHITE, bd=0, highlightthickness=0, width=1, height=1, cursor="hand2"
        )
        self.display.pack(fill="both", expand=True)
        self.display.bind("<Configure>", self.repaint)
        self.display.bind("<Double-1>", self.open_current)
        self.display.bind("<Destroy>", self.cancel)
        self.repaint()

    def cancel(self, e=None):
        if self.timer:
            self.page.after_cancel(self.timer)
            self.timer = None

    def step(self, v):
        self.picker.current((self.picker.current() + v) % len(self.files))
        self.repaint()

    def repaint(self, e=None):
        self.cancel()
        self.timer = self.page.after(90, self.draw)

    def draw(self):
        self.timer = None
        ix = self.picker.current()
        self.display.delete("all")
        w, h = self.display.winfo_width(), self.display.winfo_height()
        if min(w, h) < 5:
            return
        try:
            with Image.open(self.files[ix]) as im:
                im.thumbnail((w, h), Image.Resampling.LANCZOS)
                self.picture = ImageTk.PhotoImage(im, master=self.page)
                self.display.create_image(w // 2, h // 2, image=self.picture)
            self.count.configure(
                text=f"{ix + 1} / {len(self.files)}     "
                + self.ui.tr("双击查看原图", "Double-click for original")
            )
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            self.count.configure(text=str(exc))

    def open(self, path):
        try:
            os.startfile(str(path))
        except OSError as exc:
            messagebox.showerror("BioEntropy", str(exc), parent=self.ui.root)

    def by_index(self):
        from ui_components import show_preview

        try:
            show_preview(self.ui.root, self.active, METHODS[self.ui.app.method.get()])
        except Exception as exc:
            messagebox.showerror("BioEntropy", str(exc), parent=self.ui.root)

    def open_folder(self):
        self.open(self.active)

    def open_report(self):
        self.open(self.report)

    def open_current(self, event=None):
        self.open(self.files[self.picker.current()])


def catalog_page(ui):
    ui.catalog = Gallery(ui)
    return ui.catalog.page


def help_page(ui):
    import study_guide as guide

    area, body = page(ui)
    tr = ui.tr
    for zh, en, symbol, content in [
        ("填写说明", "Input guide", "sheet", tr(guide.data_zh, guide.data_en)),
        ("计算与核查规则", "Methods and checks", "guide", tr(guide.method_zh, guide.method_en)),
    ]:
        box = panel(body, tr(zh, en), symbol)
        for line in content.strip().splitlines():
            if not line.strip():
                continue
            heading = len(line.strip()) < 28
            info = label(
                box,
                line.strip(),
                10,
                TEAL if heading else INK,
                heading,
                wraplength=720,
                justify="left",
            )
            info.pack(fill="x", anchor="w", pady=(6 if heading else 1, 4))
            info.bind(
                "<Configure>",
                lambda e: (
                    e.widget.configure(wraplength=max(200, e.width - 10))
                    if abs(int(e.widget.cget("wraplength")) - e.width + 10) > 10
                    else None
                ),
            )
    tips = panel(body, tr("键盘快捷键", "Keyboard shortcuts"), "log")
    for name, zh, en in [
        ("Ctrl + 0", "返回导入数据", "Return to Import data"),
        (
            "Ctrl + O",
            "导入页选文件夹，常规分析页选 Excel",
            "Choose a folder on Import data or Excel files on General analysis",
        ),
        ("Ctrl + S", "保存常规分析设置", "Save general analysis settings"),
        (
            "Ctrl + 1 – 4",
            "常规分析、临床联合分析、Hedges’ g、跨模型熵差",
            "General, Clinical, Hedges’ g and Shannon contrasts",
        ),
        ("Ctrl + 5 – 7", "结果浏览、运行日志、模板与帮助", "Results, run log and help"),
        ("F1", "打开模板与帮助", "Open Help & templates"),
    ]:
        row = ttk.Frame(tips)
        row.pack(fill="x", pady=4)
        label(row, name, 10, TEAL, True, width=18).pack(side="left")
        label(row, tr(zh, en)).pack(side="left")
    return area
