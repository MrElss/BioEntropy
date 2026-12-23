import copy
import tkinter as tk
from tkinter import ttk
from tk_localization import filedialog, messagebox, localized_callback
from experiment_config import discover, NONE, EXTERNAL


def default_comparisons(experiments):
    for e in experiments:
        pm = next((g for g in e.groups if g.strip().casefold() == "pm"), None)
        middle = next((g for g in e.groups if g.replace(" ", "").casefold() == "htd1801-m"), None)
        if pm:
            e.comparator = pm
        if middle:
            e.treatment = middle
    return experiments


def show_dialog(app):
    if app.running:
        return
    if hasattr(app, "commit"):
        app.commit()
    en = app.lang == "en"
    t = lambda zh, eng: eng if en else zh
    w = tk.Toplevel(app.root)
    w.title(t("Shannon跨模型比较", "Shannon cross-model comparison"))
    w.geometry("1080x600")
    w.transient(app.root)
    frame = ttk.Frame(w, padding=18)
    frame.pack(fill="both", expand=True)
    ttk.Label(
        frame,
        text=t(
            "载入各动物模型的完整原始工作簿，核对比较组、治疗组和Normal参照。",
            "Load each model's complete raw workbook; check comparator, treatment and Normal reference.",
        ),
        wraplength=1000,
    ).pack(anchor="w")
    ttk.Label(
        frame,
        text=t(
            "默认比较PM与HTD1801；KK默认中剂量，可在下表调整。",
            "Defaults: PM vs HTD1801; middle dose for KK. You can change the groups below.",
        ),
        wraplength=1000,
    ).pack(anchor="w", pady=(4, 12))
    toolbar = ttk.Frame(frame)
    toolbar.pack(fill="x")
    grid = ttk.Frame(frame)
    grid.pack(fill="both", expand=True, pady=12)
    rows = []

    def populate(experiments):
        for child in grid.winfo_children():
            child.destroy()
        rows.clear()
        for j, label in enumerate(
            [
                t("纳入", "Use"),
                t("模型 / 工作簿", "Model / workbook"),
                t("比较组", "Comparator"),
                t("治疗组", "Treatment"),
                t("正常参照", "Normal reference"),
            ]
        ):
            ttk.Label(grid, text=label).grid(row=0, column=j, padx=5, pady=5, sticky="w")
        for i, e in enumerate(default_comparisons(experiments), 1):
            enabled = tk.BooleanVar(value=e.enabled)
            ttk.Checkbutton(grid, variable=enabled).grid(row=i, column=0, padx=5, pady=7)
            ttk.Label(grid, text=e.name, wraplength=240).grid(row=i, column=1, padx=5, sticky="w")
            variables = []
            for j, role in enumerate(["comparator", "treatment", "reference"], 2):
                var = tk.StringVar(value=getattr(e, role))
                variables.append(var)
                choices = list(e.groups)
                if role == "reference" and e.normal_files:
                    choices.append(EXTERNAL)
                ttk.Combobox(
                    grid, textvariable=var, values=choices, state="readonly", width=22
                ).grid(row=i, column=j, padx=5, pady=7, sticky="ew")
            rows.append((e, enabled, *variables))
        if not experiments:
            ttk.Label(
                grid,
                text=t(
                    "请选择至少两个模型的Excel工作簿。",
                    "Select Excel workbooks for at least two models.",
                ),
            ).grid(row=1, column=1, columnspan=4, pady=25)

    def choose():
        files = filedialog.askopenfilenames(
            parent=w,
            title=t("选择动物模型原始工作簿", "Choose raw animal model workbooks"),
            filetypes=[("Excel", "*.xlsx *.xls")],
        )
        if not files:
            return
        try:
            es = discover(files)
            if any(e.kind != "animal" for e in es):
                raise ValueError(
                    t("请仅选择动物模型工作簿。", "Select animal model workbooks only.")
                )
            populate(es)
        except Exception as exc:
            messagebox.showerror(t("输入检查", "Input check"), str(exc), parent=w)

    ttk.Button(
        toolbar,
        text=t("选择 / 替换原始工作簿…", "Choose / replace raw workbooks…"),
        command=localized_callback(app, choose),
    ).pack(side="left")
    ttk.Label(
        frame,
        text=t(
            "熵差 = 比较组 − 治疗组。沿用Shannon主分析的共同个体、指标与固定尺度。\n5,000次组内重抽样；标准19,999次联合置换（快速预览999次）；各模型Holm校正；逐一删除模型检查。",
            "Entropy contrast = comparator − treatment. Uses the main Shannon workflow's common records, panel and fixed scale.\n5,000 within-arm bootstrap draws; 19,999 joint permutations (999 in preview); model-wise Holm correction; leave-one-model-out checks.",
        ),
        wraplength=1000,
    ).pack(anchor="w", pady=8)
    dest = tk.StringVar(value=app.output.get())
    output = ttk.Frame(frame)
    output.pack(fill="x", pady=8)
    ttk.Label(output, text=t("结果目录：", "Output folder:")).pack(side="left")
    ttk.Entry(output, textvariable=dest).pack(side="left", fill="x", expand=True, padx=8)

    def choose_output():
        p = filedialog.askdirectory(parent=w)
        if p:
            dest.set(p)

    ttk.Button(
        output, text=t("选择…", "Choose…"), command=localized_callback(app, choose_output)
    ).pack(side="left")

    def start():
        try:
            es = []
            for e, enabled, comp, treat, normal in rows:
                if not enabled.get():
                    continue
                e = copy.deepcopy(e)
                e.enabled = True
                e.comparator = comp.get()
                e.treatment = treat.get()
                e.reference = normal.get()
                es.append(e)
            from shannon_cross_model import prepare

            from selection_ui import animals

            if not animals(app, es, w):
                return
            prepare(es)
            if not dest.get().strip():
                raise ValueError(t("请选择结果目录。", "Choose an output folder."))
        except Exception as exc:
            messagebox.showerror(t("输入检查", "Input check"), str(exc), parent=w)
            return
        target = dest.get()
        w.destroy()
        app.start_job("shannon_cross", es, target)

    ttk.Button(
        frame,
        text=t("开始Shannon跨模型比较", "Start Shannon cross-model comparison"),
        style="Accent.TButton",
        command=localized_callback(app, start),
    ).pack(anchor="e", pady=10)
    populate(copy.deepcopy([e for e in app.experiments if e.enabled and e.kind == "animal"]))
    return w
