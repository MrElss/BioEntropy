from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
import numpy as np
import pandas as pd
from desk_theme import fit_window, action, label, icon, INK, MUTED, WHITE, TEAL

panels = {}


class Confirm:
    def __init__(self, parent, lang, zh, en, zhinfo, eninfo):
        self.tr = lambda a, b: a if lang == "zh" else b
        w = self.win = tk.Toplevel(parent)
        self.parent = parent
        self.accepted = False
        w.title(self.tr(zh, en))
        w.transient(parent.winfo_toplevel())
        w._bilingual = True
        w.configure(bg=WHITE)
        fit_window(w, parent.winfo_toplevel(), 1160, 762, 825, 480)
        w.bind("<Escape>", lambda ev: w.destroy())
        w.columnconfigure(0, weight=1)
        w.rowconfigure(1, weight=1)
        top = ttk.Frame(w, padding=(17, 16, 17, 12))
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        ttk.Label(top, image=icon(top, "check", TEAL, 21)).grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        label(top, w.title(), 13, INK, True).grid(row=0, column=1, sticky="w")
        detail = label(top, self.tr(zhinfo, eninfo), 10, MUTED, justify="left", wraplength=1020)
        detail.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        top.bind("<Configure>", lambda ev: detail.configure(wraplength=max(350, ev.width - 38)))
        self.tabs = ttk.Notebook(w)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=14)
        self.bar = ttk.Frame(w, padding=10)
        self.bar.grid(row=2, column=0, sticky="ew")
        self.checks = []

    def page(self, title):
        p = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(p, text="  " + title + "  ")
        return p

    def wait(self):
        w = self.win

        def ok():
            try:
                for task in self.checks:
                    task()
            except Exception as exc:
                messagebox.showerror(w.title(), str(exc), parent=w)
                return
            self.accepted = True
            w.destroy()

        action(
            self.bar,
            getattr(self, "confirm_text", None) or self.tr("确认并继续", "Confirm and continue"),
            ok,
            "Accent.TButton",
            "check",
        ).pack(side="right")
        ttk.Button(self.bar, text=self.tr("返回", "Back"), command=w.destroy).pack(
            side="right", padx=8
        )
        prev = w.grab_current()
        w.protocol("WM_DELETE_WINDOW", w.destroy)
        w.grab_set()
        w.wait_window()
        if prev and prev.winfo_exists():
            prev.grab_set()
        return self.accepted


def table(p, layout):
    holder = ttk.Frame(p)
    holder.pack(fill="both", expand=True)
    holder.columnconfigure(0, weight=1)
    holder.rowconfigure(0, weight=1)
    tree = ttk.Treeview(
        holder,
        columns=["c" + str(i) for i in range(len(layout))],
        show="headings",
        selectmode="browse",
        height=8,
    )
    for i, (title, width) in enumerate(layout):
        tree.column("c" + str(i), width=width, minwidth=width, anchor="center")
        tree.heading("c" + str(i), text=title)
    tree.grid(row=0, column=0, sticky="nsew")
    for orient, method, y, x, sticky in [
        ("horizontal", tree.xview, 1, 0, "ew"),
        ("vertical", tree.yview, 0, 1, "ns"),
    ]:
        b = ttk.Scrollbar(holder, orient=orient, command=method)
        b.grid(row=y, column=x, sticky=sticky)
        tree.configure(**{("x" if orient == "horizontal" else "y") + "scrollcommand": b.set})
    tree.tag_configure("warn", foreground="#91460F", background="#FFF5E3")
    tree.tag_configure("off", foreground="#657C91")
    return tree


def markers(box, title, items, selected, apply, frame=None, e=None, visits=None, phase=None):
    tr = box.tr
    p = box.page(title)
    bar = ttk.Frame(p)
    bar.pack(fill="x", pady=(0, 8))
    counter = tk.StringVar()
    msg = tk.StringVar()
    ttk.Label(bar, textvariable=counter).pack(side="left", padx=4)
    selected = set(selected)
    if selected.difference(items):
        raise ValueError(title + tr(" 原清单已变化，请核对数据", " Marker list has changed"))
    ctrl = None
    if visits:
        choices = [tr("全周期", "All visits")] + [str(x) for x in visits[1:-1]]
        ctrl = ttk.Combobox(bar, values=choices, state="readonly", width=15)
        ctrl.current(choices.index(str(phase[0])) if str(phase[0]) in choices else 0)
        ctrl.pack(side="right")
        ttk.Label(bar, text=tr("双盲期末次访视", "Last blinded visit")).pack(side="right", padx=5)
    if e:
        roles = [tr("跳过模型对照", "Skip disease control")] + [
            g for g in e.groups if g not in (e.treatment, e.comparator, e.reference)
        ]
        model = ttk.Combobox(bar, values=roles, state="readonly", width=19)
        model.current(roles.index(e.model_group) if e.model_group in roles else 0)
        model.pack(side="right")
        ttk.Label(bar, text=tr("模型组", "Disease control")).pack(side="right", padx=6)
        ttk.Label(
            p, text=f"{e.treatment}   vs   {e.comparator}      Normal   {e.reference}", padding=5
        ).pack(anchor="w")
    masks = {}
    vals = {}
    if frame is not None:
        gs = frame.iloc[:, 0].astype(str).str.strip()
        masks = {k: (gs == k).to_numpy() for k in gs.unique()}
        vals = {
            k: np.isfinite(pd.to_numeric(frame[k], errors="coerce").to_numpy(float)) for k in items
        }
    ttk.Label(p, textvariable=msg, wraplength=800, justify="left", padding=8).pack(
        side="bottom", anchor="w"
    )
    trv = table(
        p, [(tr("选择", "Use"), 70), (tr("指标", "Marker"), 210)] + [(g, 123) for g in masks]
    )
    for i, k in enumerate(items):
        cells = [
            f"{sum(mask & vals[k])}/{sum(mask)}  {sum(mask & vals[k]) / sum(mask):.0%}"
            for mask in masks.values()
        ]
        trv.insert("", "end", iid=str(i), values=["", k, *cells])

    def show():
        for i, k in enumerate(items):
            trv.set(str(i), "c0", "☑" if k in selected else "☐")
            warn = any(sum(mask & vals[k]) < 0.7 * sum(mask) for mask in masks.values())
            trv.item(str(i), tags=("warn" if warn else "off" if k not in selected else "",))
        counter.set(tr("选中 ", "Selected ") + str(len(selected)) + " / " + str(len(items)))
        if masks:
            keep = np.ones(len(frame), bool)
            for k in selected:
                keep &= vals[k]
            msg.set(
                tr("完整记录   ", "Complete   ")
                + "    ".join(
                    f"{k}  {sum(mask & keep) if selected else 0}/{sum(mask)}"
                    for k, mask in masks.items()
                )
            )
        else:
            msg.set(
                tr(
                    "马氏距离、Shannon 熵和能量距离共用所选指标。分期后按本组配对核查。",
                    "The three measures use the selected panel. After transition, use within-arm pairs.",
                )
            )

    def toggle(row):
        if row:
            selected.symmetric_difference_update([items[int(row)]])
            show()

    def set_all(on):
        selected.clear()
        if on:
            selected.update(items)
        show()

    for a, b, on in [("全选", "All", True), ("清空选择", "Clear", False)]:
        ttk.Button(bar, text=tr(a, b), command=lambda mode=on: set_all(mode)).pack(
            side="left", padx=6
        )
    trv.bind("<ButtonRelease-1>", lambda ev: toggle(trv.identify_row(ev.y)))
    trv.bind("<space>", lambda ev: (toggle(trv.focus()), "break")[1])
    show()

    def confirm():
        if len(selected) < (2 if masks else 1):
            raise ValueError(title + tr(" 请核对已选指标数量", " Check marker count"))
        apply([x for x in items if x in selected])
        if e:
            e.model_group = roles[model.current()] if model.current() else "-"
        if ctrl:
            phase[0] = visits[ctrl.current()] if ctrl.current() else None

    box.checks.append(confirm)
    return ctrl


def add_animal(box, path, name, on_save, e=None):
    from animal_inputs import candidate_panel, read_animal
    from six_domains import digest

    stamp = digest(Path(path))
    frame = pd.read_excel(path).dropna(how="all")
    options = [
        k
        for k in frame.columns[2:]
        if str(k).strip().casefold()
        not in ("usubjid", "patient id", "patient_id", "trial", "study", "week", "x")
    ]
    init = panels.get(stamp, (e.markers if e else None) or candidate_panel(path))

    def save(items):
        read_animal(path, e.reference if e else None, items)
        on_save(stamp, items)

    markers(box, name, options, init, save, frame, e)


def animals(app, experiments, parent=None, *, confirm_text=None):
    import copy

    es = [e for e in experiments if e.kind == "animal" and e.enabled]
    if not es:
        return True
    box = Confirm(
        parent or app.root,
        app.lang,
        "动物综合指标与共同样本",
        "Animal panel and eligibility",
        "点一行即可勾选或取消指标。橙色表示某组测过该指标的动物少于 70%，是否勾选由您决定。请逐页核对模型组和底部的完整记录数。本次打开软件期间，同一份表会记住上次确认的指标。",
        "Click a row to select or clear a marker. Amber means coverage is below 70% in at least one group. Check the disease control and complete counts on each tab. The last panel confirmed for a file is reused during this session.",
    )
    box.confirm_text = confirm_text
    changes = []
    try:
        for orig in es:
            e = copy.deepcopy(orig)
            add_animal(box, e.files[0], e.name, lambda key, l, obj=e: setattr(obj, "markers", l), e)
            changes.append((orig, e))
        if not box.wait():
            return False
        from six_domains import digest

        for orig, e in changes:
            orig.markers = e.markers
            orig.model_group = e.model_group
            panels[digest(Path(e.files[0]))] = e.markers.copy()
        return True
    except Exception:
        if box.win.winfo_exists():
            box.win.destroy()
        raise


def clinical(parent, language, opts, *, confirm_text=None):
    from joint_visits import visits_for
    from joint_inputs import read_table

    box = Confirm(
        parent,
        language,
        "临床指标与分期",
        "Clinical markers and phase",
        "点一行即可勾选或取消指标。请逐库核对所选指标和双盲期末次访视。软件会核对表内所有指标的数值。分期后组间趋势仅供展示，组内比较另表输出。",
        "Click a row to select or clear a marker. Check the panel and last blinded visit for each study. All uploaded columns are verified. After the transition, group trends are descriptive and within-group comparisons appear separately.",
    )
    box.confirm_text = confirm_text
    try:
        for name, spec in opts["studies"].items():
            paths = visits_for(spec["entropy"], name, spec, "entropy")
            visits = list(paths)
            base = read_table(paths[visits[0]], name, False, opts.get("base", ""))
            items = list(base.columns)
            arms = {r.group for r in base.rows.values()}
            end = spec.get(
                "phase",
                24
                if visits == [0, 6, 12, 18, 24, 31, 38, 45, 52] and arms == {"Placebo", "HTD1801"}
                else None,
            )
            phase = [end]
            markers(
                box,
                name + "   ·   " + opts.get("scale_mode", "A"),
                items,
                spec.get("markers", items),
                lambda x, l=spec: l.update(markers=x),
                visits=visits,
                phase=phase,
            )
            box.checks.append(lambda x=phase, l=spec: l.update(phase=x[0]))
        return box.wait()
    except Exception:
        box.win.destroy()
        raise


def gvalues(app, parent, root):
    from g_policy import options_for
    from six_domains import scope
    import gvalue_recompute as engine

    cfg = options_for(root)
    alerts = {}
    for folder in ["1", "2"]:
        part = engine._optional_subdir(cfg["root"], folder)
        if not part:
            continue
        for m, sub in engine.model_subdirs(part).items():
            for file in engine._list_xlsx(sub):
                k = engine.canonical_endpoint(engine._metric_name(file))
                g, _ = engine.read_groups(str(Path(sub) / file), model=m, endpoint=k)
                if g.get("Model") and g.get("Control"):
                    alerts[m, k] = np.mean(g["Model"]) - np.mean(g["Control"])
    box = Confirm(
        parent,
        app.lang,
        "确认改善方向与合并模型",
        "Confirm directions and models",
        "逐页确认。单击方向切换降低、升高或待定，单击合并列选定跨模型名单。橙色提示方向待定或模型与正常组差异需复核。KK-Ay 使用中剂量。单指标按实测数纳入。",
        "Check each tab. Click Direction to cycle lower, higher and raw. Click Pool to include models. Amber marks unresolved or unexpected directions. KK-Ay uses the middle dose. Endpoints use measured animals.",
    )
    tr = box.tr
    try:
        p = box.page(tr("方向与名单", "Directions"))
        users = [(m, k) for m, ks in cfg["directions"].items() for k in sorted(ks)]
        caption = tr(
            "方向待定时仅保留原始 HTD1801 − PM。合并列只控制 Part 3 和 4，七项齐备后统一 BH 校正。",
            "Raw = HTD1801 minus PM. Pool applies to Parts 3 and 4. BH requires all seven outcomes.",
        )
        ttk.Label(p, text=caption, wraplength=860, padding=6).pack(anchor="w")
        tab = table(
            p,
            [
                (tr("模型", "Model"), 100),
                (tr("指标", "Endpoint"), 174),
                (tr("改善方向", "Direction"), 130),
                (tr("跨模型合并", "Pool"), 126),
                (tr("模型减正常", "Model − Normal"), 158),
                (tr("核对", "Review"), 150),
            ],
        )

        def paint(i):
            m, k = users[i]
            a = cfg["directions"][m][k]
            inc = cfg["include"].get(m, {})
            watch = alerts.get((m, k))
            warn = not a or (watch is not None and a * watch >= 0)
            v = {-1: tr("降低", "Lower"), 1: tr("升高", "Higher"), 0: tr("待定", "Raw")}[a]
            tab.item(
                str(i),
                values=[
                    m,
                    k,
                    v,
                    ("☑" if inc[k] and a else "☐") if k in inc else "—",
                    "—" if watch is None else f"{watch:.5g}",
                    tr("请核查", "Review") if warn else "",
                ],
                tags=("warn" if warn else "",),
            )

        for i in range(len(users)):
            tab.insert("", "end", iid=str(i))
            paint(i)

        def update(ev):
            row = tab.identify_row(ev.y)
            if not row:
                return
            m, k = users[int(row)]
            col = tab.identify_column(ev.x)
            inc = cfg["include"].get(m, {})
            if col == "#3" and k != "NMD":
                c = cfg["directions"][m]
                c[k] = {-1: 1, 1: 0, 0: -1}[c[k]]
                if k in inc and not c[k]:
                    inc[k] = False
            elif col == "#4" and k in inc and cfg["directions"][m][k]:
                inc[k] = not inc[k]
            paint(int(row))

        tab.bind("<ButtonRelease-1>", update)
        if cfg["six"]:
            check = tk.BooleanVar(value=True)
            page = box.page(tr("六领域", "Six domains"))
            ttk.Checkbutton(
                page,
                text=tr(
                    "另算六领域合并 G、三联图和 Excel", "Include six-domain G, figure and workbook"
                ),
                variable=check,
            ).pack(anchor="w", pady=8)
            for en, zh, ls in scope:
                ttk.Label(page, text=tr(zh, en) + "     " + ", ".join(ls), padding=6).pack(
                    anchor="w"
                )
            ttk.Label(
                page,
                wraplength=820,
                padding=10,
                text=tr(
                    "按各模型实测项目取数，ALP 仅用于 KK-Ay，地鼠 BUN 缺编号未纳入。每个领域占 1/6。DB 体重和血糖、KK-Ay 体重的编号对应仅适用于已核实的原文件。",
                    "Use available endpoints. ALP only in KK-Ay. Hamster BUN lacks IDs. Each domain receives 1/6. Row links for DB weight and glucose and KK-Ay weight are restricted to verified files.",
                ),
            ).pack(anchor="w")
            box.checks.append(lambda: cfg.update(six=check.get()))
        folder = engine._optional_subdir(cfg["root"], "4")
        saved = {}

        def save(m, key, l):
            cfg["panels"][m] = l
            saved[key] = l

        if folder:
            for path in sorted(Path(folder).glob("*.xlsx")):
                if path.name.startswith("~"):
                    continue
                m = engine._model_key(path.name)
                add_animal(box, path, "NMD · " + m, lambda k, l, q=m: save(q, k, l))
        if not box.wait():
            return None
        panels.update(saved)
        return cfg
    except Exception:
        if box.win.winfo_exists():
            box.win.destroy()
        raise
