from pathlib import Path
import datetime, json, os, queue, threading, traceback, uuid, copy
import tkinter as tk
import portable_gpu
from tkinter import ttk
from tk_localization import (
    ChoiceVar,
    DisplayVar,
    localize_class,
    localized_callback,
    messagebox,
    filedialog,
)
from localization import presentation
from ui_components import InterfaceHelpers as Appearance
from desk_theme import BG
from metric_selection import METHODS
from analysis_engine import BASE, write_json

VERSION = "V1.0"
from experiment_config import (
    discover,
    candidates,
    Experiment,
    EXTERNAL,
    NONE,
    save_project,
    load_project,
)
from analysis_workflow import preflight, run_project
from output_paths import desktop_directory, experiment_folder_name, available_output, reserve_output

PREVIOUS_SETTINGS = Path.home() / ".bioentropy_easy13_settings.json"
SETTINGS = Path.home() / ".bioentropy_offline13_settings.json"
INFERENCE_OPTIONS = {
    "标准检验（9,999次置换）": 9999,
    "快速预览（999次置换）": 999,
    "关闭显著性检验": 0,
}


@localize_class
class Desktop(Appearance):
    def __init__(self, execute, smoke=None, language=None):
        self.execute = execute
        self.root = tk.Tk()
        self.root._bioentropy_owner = self
        self.root.title("BioEntropy 桌面版 · " + VERSION)
        self.root.iconbitmap(default=str(BASE / "BioEntropy.ico"))
        self.root.geometry(
            f"{min(1260, int(self.root.winfo_screenwidth() * 0.9))}x{min(960, int(self.root.winfo_screenheight() * 0.9))}"
        )
        self.root.minsize(
            min(990, self.root.winfo_screenwidth() - 32),
            min(610, self.root.winfo_screenheight() - 90),
        )
        self.root.configure(bg=BG)
        self.events = queue.Queue()
        self.running = False
        self.last = None
        self.joint_job_dir = None
        self.inputs = []
        self.experiments = []
        self.active = None
        self.lang = language or "zh"
        self._requested_language = language
        self.trans = []
        self.loading = False
        self.automatic_output = True
        self.setting_output = False
        self.output_base = desktop_directory() / "BioEntropy_结果"
        self.output_name = "BioEntropy_结果"
        self.method = ChoiceVar(self, value=next(iter(METHODS)))
        self.output = tk.StringVar(value=str(available_output(self.output_base)))
        self.inference = ChoiceVar(self, value=next(iter(INFERENCE_OPTIONS)))
        self.output.trace_add("write", self.output_edited)
        self.status = DisplayVar(self, value="请选择数据，程序自动识别实验。")
        self.path = DisplayVar(self)
        self.reference_note = DisplayVar(self)
        self._style()
        self._build()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        if smoke:
            self.root.withdraw()
            self.root.update_idletasks()
            self.root.update()
            write_json(
                smoke,
                dict(
                    version=VERSION,
                    language=self.lang,
                    gui_created=True,
                    analysis_type_selector=False,
                    automatic_detection=True,
                    initial_page=self.ui.current,
                    folder_import="easy" in self.ui.views,
                    sidebar=list(self.ui.nav),
                    role_selectors=list(self.role_vars),
                    group_order_drag=True,
                    group_order_buttons=True,
                    project_save_load=True,
                    normal_range_template=True,
                    gvalues_entry=True,
                    shannon_cross_entry=True,
                    joint_entry=True,
                    navigation="sidebar",
                    animated_transitions=True,
                    result_gallery=True,
                    entropy_choices=list(METHODS),
                    inference_choices=list(INFERENCE_OPTIONS),
                    shannon_information_scores=True,
                    weekly_joint_panels=True,
                    figure_policy="animal and clinical 01-05: 常规; animal 07-08: 常规; clinical 10-11: 基线对齐与原值",
                    g_engine_preserved=True,
                ),
            )
            self.root.destroy()
            return
        self.restore()
        self.poll()
        self.root.mainloop()

    def _build(self):
        from desktop_workspace import Workbench

        Workbench(self)

    def joint_dialog(self):
        self.ui.show("joint")

    def current(self):
        return next((e for e in self.experiments if e.name == self.active), None)

    def set_output(self, path):
        self.setting_output = True
        try:
            self.output.set(str(path))
        finally:
            self.setting_output = False

    def output_edited(self, *args):
        if self.setting_output:
            return
        self.automatic_output = False
        self.output_base = Path(self.output.get().strip()).expanduser()

    def refresh_output(self, reset=False):
        if reset:
            self.automatic_output = True
        if self.automatic_output:
            self.output_name = experiment_folder_name(self.experiments)
            self.output_base = desktop_directory() / self.output_name
            self.set_output(available_output(self.output_base))

    def choose_output(self):
        if self.running:
            return
        p = filedialog.askdirectory(
            parent=self.root,
            title="选择保存位置（将在其下新建实验结果文件夹）",
            initialdir=str(desktop_directory()),
        )
        if p:
            self.automatic_output = False
            self.output_base = Path(p) / experiment_folder_name(self.experiments)
            self.set_output(available_output(self.output_base))

    def open_output(self):
        p = self.last or self.output.get()
        if Path(p).is_dir():
            os.startfile(str(p))
        else:
            messagebox.showinfo(
                "结果目录", "开始计算时会自动创建结果目录：\n" + self.output.get(), parent=self.root
            )

    def commit(self, *args):
        if self.loading or self.running:
            return
        e = self.current()
        if not e:
            return
        for k, v in self.role_vars.items():
            setattr(e, k, v.get())
        e.enabled = self.enabled.get()
        e.order = list(self.orderlist.get(0, "end"))
        self.update_tree(e)
        if self.automatic_output and experiment_folder_name(self.experiments) != self.output_name:
            self.refresh_output()
        self.note_for(e)
        if hasattr(self, "ui"):
            self.ui.ready_buttons()
            self.ui.update_state()

    def note_for(self, e):
        if not e:
            return
        n, m = len(e.normal_files), len(e.range_files)
        if self.lang == "en":
            self.reference_note.set(
                f"External Normal files  {n}    ·    Ranges  {m}     ·    Ranges are for review only."
            )
        else:
            self.reference_note.set(
                f"外部 Normal 样本 {n} 份    ·    正常范围 {m} 份    ·    正常范围仅用于核查"
            )

    def update_tree(self, e):
        vals = (
            "✓" if e.enabled else "—",
            e.name,
            "临床/多时间点" if e.kind == "clinical" else "动物/单时间点",
            e.treatment,
            e.comparator,
            e.reference,
        )
        if self.exptree.exists(e.name):
            self.exptree.item(e.name, values=vals)
        else:
            self.exptree.insert("", "end", iid=e.name, values=vals)

    def select_experiment(self, *args):
        if self.running:
            return
        chosen = self.exptree.selection()
        if not chosen:
            return
        self.commit()
        self.active = chosen[0]
        e = self.current()
        self.loading = True
        self.enabled.set(e.enabled)
        for k, v in self.role_vars.items():
            values = [NONE, *e.groups] if k != "reference" else [NONE, EXTERNAL, *e.groups]
            self.role_boxes[k].configure(values=values, state="readonly")
            v.set(getattr(e, k))
        self.orderlist.delete(0, "end")
        for g in e.order:
            self.orderlist.insert("end", g)
        self.loading = False
        self.commit()

    def render_catalog(self):
        self.files.delete(*self.files.get_children())
        self.exptree.delete(*self.exptree.get_children())
        self.active = None
        for e in self.experiments:
            for r in sorted(
                e.rows,
                key=lambda r: (
                    r["kind"] in ("normal", "range"),
                    r["week"] if isinstance(r["week"], int) else 9999,
                ),
            ):
                self.files.insert(
                    "",
                    "end",
                    values=(
                        Path(r["file"]).name,
                        {
                            "clinical": "临床/多时间点",
                            "animal": "动物/单时间点",
                            "normal": "Normal样本",
                            "range": "正常范围",
                        }[r["kind"]],
                        r["experiment"],
                        r["week"],
                        r["count"],
                        r["note"],
                    ),
                )
            self.update_tree(e)
        if self.experiments:
            self.exptree.selection_set(self.experiments[0].name)
            self.select_experiment()
        self.path.set(
            f"已识别 {len(self.experiments)} 个实验；{sum(len(e.files) for e in self.experiments)} 份实验数据。请选择实验核对组别。"
        )

        self.ui.catalog_changed()

    def add_inputs(self, paths):
        self.commit()
        previous = {e.name: e for e in self.experiments}
        selected = list(dict.fromkeys([*self.inputs, *[str(p) for p in candidates(paths)]]))
        try:
            found = discover(selected)
            for e in found:
                old = previous.get(e.name)
                if old and set(old.groups) == set(e.groups):
                    for key in ["treatment", "comparator", "reference", "order", "enabled"]:
                        setattr(e, key, copy.deepcopy(getattr(old, key)))
                    for key in ["normal_files", "range_files"]:
                        setattr(e, key, list(dict.fromkeys([*getattr(e, key), *getattr(old, key)])))
            self.inputs = selected
            self.experiments = found
            self.last = None
            self.render_catalog()
            self.refresh_output()
            self.status.set("识别完成。核对组别后即可开始。")
        except Exception as exc:
            messagebox.showerror("文件识别", str(exc), parent=self.root)

    def select_files(self):
        if self.running:
            return
        paths = filedialog.askopenfilenames(
            parent=self.root,
            title="选择实验Excel文件（可多选）",
            filetypes=[("Excel", "*.xlsx *.xls")],
        )
        if paths:
            self.add_inputs(paths)

    def select_folder(self):
        if self.running:
            return
        p = filedialog.askdirectory(
            parent=self.root, title="选择数据目录（识别本目录及下一层文件夹）"
        )
        if p:
            self.add_inputs([p])

    def clear_files(self):
        if self.running:
            return
        self.inputs = []
        self.experiments = []
        self.active = None
        self.render_catalog()
        self.orderlist.delete(0, "end")
        self.reference_note.set("")
        for box in self.role_boxes.values():
            box.configure(state="disabled")
        self.last = None
        self.refresh_output(reset=True)

    def attach(self, key):
        if self.running:
            return
        e = self.current()
        if not e:
            messagebox.showinfo("选择实验", "请先载入并选中实验。", parent=self.root)
            return
        paths = filedialog.askopenfilenames(
            parent=self.root,
            title=e.name + "：选择" + ("Normal样本" if key == "normal_files" else "正常范围"),
            filetypes=[("Excel", "*.xlsx *.xls")],
        )
        if paths:
            setattr(e, key, list(dict.fromkeys([*getattr(e, key), *paths])))
            if key == "normal_files":
                self.role_vars["reference"].set(EXTERNAL)
            self.commit()
            self.log(e.name + "：已指定参照文件，请运行前检查输入。")

    def reference_files(self):
        if self.running:
            return
        e = self.current()
        if not e:
            return
        w = tk.Toplevel(self.root)
        w.title(e.name + "：参照文件")
        from desk_theme import fit_window

        fit_window(w, self.root, 845, 350, 540, 300)
        w.transient(self.root)
        w.grab_set()
        w.bind("<Escape>", lambda e: w.destroy())
        box = tk.Listbox(w, width=110, height=10)
        box.pack(fill="both", expand=True, padx=12, pady=12)
        items = [(k, p) for k in ("normal_files", "range_files") for p in getattr(e, k)]
        for k, p in items:
            box.insert("end", ("样本 | " if k == "normal_files" else "范围 | ") + p)

        def remove():
            if not box.curselection():
                return
            i = box.curselection()[0]
            k, p = items.pop(i)
            getattr(e, k).remove(p)
            box.delete(i)
            if not e.normal_files and e.reference == EXTERNAL:
                self.role_vars["reference"].set(NONE)
            self.commit()

        ttk.Button(
            w, text="移除所选参照（不删除原文件）", command=localized_callback(self, remove)
        ).pack(pady=8)

    def drag_start(self, ev):
        self.drag_index = self.orderlist.nearest(ev.y)

    def drag_move(self, ev):
        if self.running or self.drag_index is None:
            return
        j = self.orderlist.nearest(ev.y)
        if j != self.drag_index:
            text = self.orderlist.get(self.drag_index)
            self.orderlist.delete(self.drag_index)
            self.orderlist.insert(j, text)
            self.orderlist.selection_clear(0, "end")
            self.orderlist.selection_set(j)
            self.drag_index = j
            self.commit()

    def move(self, delta):
        if self.running or not self.orderlist.curselection():
            return
        i = self.orderlist.curselection()[0]
        j = i + delta
        if 0 <= j < self.orderlist.size():
            text = self.orderlist.get(i)
            self.orderlist.delete(i)
            self.orderlist.insert(j, text)
            self.orderlist.selection_clear(0, "end")
            self.orderlist.selection_set(j)
            self.commit()

    def reset_order(self):
        e = self.current()
        if self.running or not e:
            return
        self.orderlist.delete(0, "end")
        for g in e.groups:
            self.orderlist.insert("end", g)
        self.commit()

    def check_inputs(self):
        if self.running:
            return
        self.commit()
        try:
            from selection_ui import animals

            if not animals(self, self.experiments):
                return
            notes = preflight(self.experiments)
            self.show_text("输入核查完成", "\n".join(notes) + "\n\n核查通过。原始文件保持原样。")
            self.log("输入核查通过。")
        except Exception as exc:
            messagebox.showerror("输入核查", str(exc), parent=self.root)

    def save_project_ui(self):
        self.commit()
        p = filedialog.asksaveasfilename(
            parent=self.root,
            title="保存分析设置",
            initialfile="BioEntropy_分析设置.json",
            defaultextension=".json",
            filetypes=[("项目设置", "*.json")],
        )
        if p:
            save_project(
                p,
                self.experiments,
                METHODS[self.method.get()],
                str(self.output_base),
                INFERENCE_OPTIONS[self.inference.get()],
            )
            data = json.loads(Path(p).read_text("utf-8"))
            data["automatic_output"] = self.automatic_output
            data["language"] = self.lang
            write_json(p, data)
            self.log("已保存设置：" + p)

    def load_project_ui(self):
        p = filedialog.askopenfilename(
            parent=self.root, title="载入分析设置", filetypes=[("项目设置", "*.json")]
        )
        if not p:
            return
        try:
            self.experiments, data = load_project(p)
            self.inputs = [p for e in self.experiments for p in e.files]
            self.inference.set(
                next(
                    (k for k, v in INFERENCE_OPTIONS.items() if v == data.get("permutations")),
                    next(iter(INFERENCE_OPTIONS)),
                )
            )
            self.last = None
            self.automatic_output = data.get("automatic_output", True)
            if not self.automatic_output and data.get("output"):
                self.output_base = Path(data["output"])
                self.set_output(available_output(self.output_base))
            self.method.set(
                next(
                    (k for k, v in METHODS.items() if v == data.get("entropy_display")),
                    next(iter(METHODS)),
                )
            )
            self.render_catalog()
            self.refresh_output()
        except Exception as exc:
            messagebox.showerror("载入设置", str(exc), parent=self.root)

    def show_guide(self):
        import study_guide as guide

        if self.lang == "en":
            self.show_text("Input guide", guide.data_en)
        else:
            self.show_text("填写说明", guide.data_zh)

    def show_methods(self):
        import study_guide as guide

        if self.lang == "en":
            self.show_text("Methods and review", guide.method_en)
        else:
            self.show_text("计算与核查规则", guide.method_zh)

    def templates_dialog(self):
        w = tk.Toplevel(self.root)
        w.title("导出模板与填写说明")
        from desk_theme import fit_window

        fit_window(w, self.root, 510, 352, 430, 320)
        w.transient(self.root)
        w.grab_set()
        w.bind("<Escape>", lambda e: w.destroy())
        kind = ChoiceVar(self, value="动物数据")
        exp = ChoiceVar(self, value="105")
        ttk.Label(w, text="选择模板类型", padding=12).pack(anchor="w")
        ttk.Combobox(
            w,
            textvariable=kind,
            values=["动物数据", "临床分周数据", "Normal样本", "Normal范围", "输入填写说明"],
            state="readonly",
            width=30,
        ).pack(padx=15, anchor="w")
        ttk.Label(w, text="临床/参照模板的指标样式", padding=12).pack(anchor="w")
        ttk.Combobox(
            w,
            textvariable=exp,
            values=["105", "106", "105and106", "通用"],
            state="readonly",
            width=30,
        ).pack(padx=15, anchor="w")

        def export():
            from table_exports import workbook
            import pandas as pd

            k = kind.get()
            e = exp.get()
            normal = k == "Normal样本"
            headers = ["Group", "Sample ID", "指标1（单位）", "指标2（单位）", "指标3（单位）"]
            if e != "通用" and k in ("临床分周数据", "Normal样本"):
                headers = json.loads((BASE / "template_headers.json").read_text("utf-8"))[e][
                    "normal" if normal else "study"
                ]
            elif k == "临床分周数据":
                headers = ["Group", "Sample ID", "USUBJID", *headers[2:]]
            filename = (
                "Normal.xlsx"
                if normal
                else f"{e}-NormalRange.xlsx"
                if k == "Normal范围"
                else f"{e}-0W.xlsx"
                if k == "临床分周数据"
                else "动物实验.xlsx"
            )
            if k == "输入填写说明":
                p = filedialog.asksaveasfilename(
                    parent=w, defaultextension=".txt", initialfile="BioEntropy_填写说明.txt"
                )
                if p:
                    from english_guides import input_guide

                    Path(p).write_text(
                        input_guide()
                        if self.lang == "en"
                        else (BASE / "使用说明.md").read_text("utf-8"),
                        "utf-8",
                    )
            else:
                p = filedialog.asksaveasfilename(
                    parent=w,
                    defaultextension=".xlsx",
                    initialfile=filename,
                    filetypes=[("Excel", "*.xlsx")],
                )
                if p:
                    with presentation("zh"):
                        workbook(
                            Path(p),
                            {
                                "数据": pd.DataFrame(
                                    columns=["Feature", "Normal_min", "Normal_max"]
                                    if k == "Normal范围"
                                    else headers
                                )
                            },
                            translated=False,
                        )
            if p:
                self.log("已导出：" + p)
                w.destroy()

        ttk.Button(
            w, text="导出", style="Accent.TButton", command=localized_callback(self, export)
        ).pack(pady=25)

    def start(self):
        if self.running:
            return
        self.commit()
        if not self.experiments:
            messagebox.showinfo("输入", "请先添加数据。", parent=self.root)
            return
        from selection_ui import animals

        try:
            if not animals(self, self.experiments):
                return
            if any(e.enabled and e.kind == "clinical" for e in self.experiments):
                from analysis_workflow import joint_options
                from selection_ui import clinical

                opts = joint_options(self.experiments)
                if clinical(self.root, self.lang, opts):
                    opts["permutations"] = INFERENCE_OPTIONS[self.inference.get()]
                    self.start_job("joint", opts, self.output.get())
                return
        except Exception as exc:
            messagebox.showerror("BioEntropy", str(exc), parent=self.root)
            return
        self.start_job(
            "auto",
            copy.deepcopy(self.experiments),
            self.output.get(),
            method=METHODS[self.method.get()],
        )

    def start_job(
        self,
        mode,
        inputs,
        destination,
        scope="auto",
        method="Shannon",
        cross_permutations=None,
        *,
        quick_name=None,
        quick_n=None,
    ):
        if self.running:
            return
        if not str(destination).strip():
            messagebox.showerror("结果目录", "请选择结果目录。", parent=self.root)
            return
        try:
            if quick_name:
                out = reserve_output(Path(destination) / quick_name)
            elif mode == "auto":
                out = reserve_output(self.output_base)
                self.set_output(out)
            else:
                out = Path(destination) / (
                    "BioEntropy_Results_"
                    + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                    + "_"
                    + uuid.uuid4().hex[:5]
                )
        except OSError as exc:
            messagebox.showerror("结果目录", "无法创建结果目录：\n" + str(exc), parent=self.root)
            return
        permutations = (
            inputs["permutations"] if mode == "joint" else INFERENCE_OPTIONS[self.inference.get()]
        )
        if quick_n is not None:
            permutations = quick_n
        if mode == "shannon_cross" and cross_permutations is not None:
            permutations = cross_permutations
        self.joint_job_dir = str(out) if mode == "joint" else None
        language = self.lang
        self.lang_button.configure(state="disabled")
        self.inferencebox.configure(state="disabled")
        self.persist()
        self.running = True
        self.run_button.configure(state="disabled")
        self.methodbox.configure(state="disabled")
        self.enablebox.configure(state="disabled")
        self.orderlist.configure(state="disabled")
        self.output_entry.configure(state="disabled")
        for widget in [*self.controls, *self.role_boxes.values()]:
            widget.configure(state="disabled")
        self.ui.started(mode, out, mode == "joint" and inputs.get("check_only", False))
        self.status.set("正在分析…")
        self.log("结果将保存到：" + str(out))

        verify = mode == "joint" and inputs.get("check_only", False)
        ask = mode == "joint" and not verify and permutations > 0

        def report(device, message):
            self.events.put(("backend", (device, message)))

        def confirm(reason):
            response = queue.Queue(maxsize=1)
            self.events.put(("cpu_question", (reason, permutations, response)))
            return response.get()

        def worker():
            try:
                log = lambda s: self.events.put(("log", s))
                with portable_gpu.Session(report, confirm if ask else None, language) as session:
                    if ask:
                        session.prepare()
                    result = (
                        run_project(inputs, out, method, log, permutations, language=language)
                        if mode == "auto"
                        else self.execute(
                            mode, inputs, out, scope, method, log, permutations, language=language
                        )
                    )
                kind = "verified" if mode == "joint" and inputs.get("check_only") else "done"
                self.events.put((kind, str(result)))
            except portable_gpu.Cancelled:
                if quick_name and out.parent == Path(destination).expanduser().resolve():
                    try:
                        out.rmdir()
                    except OSError:
                        pass
                self.events.put(("cancelled", str(out)))
            except Exception:
                detail = traceback.format_exc()
                try:
                    out.mkdir(parents=True, exist_ok=True)
                    (out / "错误信息.txt").write_text(detail, "utf-8")
                except OSError:
                    pass
                self.events.put(("error", detail))

        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            for _ in range(80):
                kind, value = self.events.get_nowait()
                if kind == "log":
                    self.log(value)
                elif kind == "backend":
                    self.ui.device, message = value
                    self.log(message)
                elif kind == "cpu_question":
                    reason, count, response = value
                    consent = False
                    try:
                        from gpu_dialog import confirm_cpu

                        self.ui.device = "等待选择" if self.lang == "zh" else "Awaiting decision"
                        self.log(reason)
                        consent = confirm_cpu(self.root, self.lang, reason, count)
                    finally:
                        response.put(consent)
                else:
                    self.lang_button.configure(state="normal")
                    self.inferencebox.configure(state="readonly")
                    self.running = False
                    self.progress.stop()
                    self.run_button.configure(state="normal")
                    self.methodbox.configure(state="readonly")
                    self.enablebox.configure(state="normal")
                    self.orderlist.configure(state="normal")
                    self.output_entry.configure(state="normal")
                    for widget in self.controls:
                        widget.configure(state="normal")
                    for box in self.role_boxes.values():
                        box.configure(state="readonly" if self.current() else "disabled")
                    if kind == "done":
                        self.last = value
                    self.ui.finished(kind, value)
                    if kind == "cancelled":
                        message = "已取消计算。" if self.lang == "zh" else "Analysis cancelled."
                        self.status.set(message)
                        self.log(message)
                        self.joint_job_dir = None
                        if (
                            self.ui.last_task == "easy"
                            and self.ui.quick.rows
                            and getattr(self.ui.quick, "path_label", None) is not None
                            and self.ui.quick.path_label.winfo_exists()
                        ):
                            self.ui.quick.display_output()
                    elif self.joint_job_dir and kind in ("verified", "error"):
                        self.last = self.joint_job_dir
                        audit = Path(self.last) / (
                            "输入核查.xlsx" if self.lang == "zh" else "Input audit.xlsx"
                        )
                        if kind == "verified":
                            msg = (
                                "核对通过，已保存核查表。"
                                if self.lang == "zh"
                                else "Verification passed. Audit saved."
                            )
                            self.status.set(msg)
                            messagebox.showinfo(
                                "BioEntropy", msg + "\n" + self.last, parent=self.root
                            )
                        else:
                            self.status.set("分析未完成，请查看日志。")
                            self.log(value)
                            messagebox.showerror(
                                "BioEntropy", value.splitlines()[-1], parent=self.root
                            )
                        if audit.is_file():
                            try:
                                os.startfile(str(audit.parent))
                            except OSError:
                                self.log(str(audit))
                    elif kind == "done":
                        self.last = value
                        self.status.set("计算完成：" + value)
                        self.log(
                            "Analysis complete. Open Results to view figures and tables."
                            if self.lang == "en"
                            else "计算完成，可在结果浏览中查看图表。"
                        )
                        messagebox.showinfo("分析完成", "结果已保存：\n" + value, parent=self.root)
                    else:
                        self.status.set("分析未完成，请查看日志。")
                        self.log(value)
                        messagebox.showerror("分析未完成", value.splitlines()[-1], parent=self.root)
                    self.persist()
        except queue.Empty:
            pass
        self.root.after(150, self.poll)

    def persist(self):
        if not self.running:
            self.commit()
        write_json(
            SETTINGS,
            dict(
                geometry=self.root.geometry(),
                output=self.output.get(),
                output_base=str(self.output_base),
                automatic_output=self.automatic_output,
                method=self.method.get(),
                inference=self.inference.get(),
                language=self.lang,
                last=self.last,
                experiments=[e.record() for e in self.experiments],
            ),
        )

    def restore(self):
        try:
            config = SETTINGS if SETTINGS.is_file() else PREVIOUS_SETTINGS
            data = json.loads(config.read_text("utf-8"))
            self.automatic_output = data.get("automatic_output", True)
            if not self.automatic_output:
                self.output_base = Path(data.get("output_base") or data["output"])
                self.set_output(available_output(self.output_base))
            if data.get("method") in METHODS:
                self.method.set(data["method"])
            if data.get("inference") in INFERENCE_OPTIONS:
                self.inference.set(data["inference"])
            if data.get("geometry"):
                import re

                old = re.fullmatch(r"(\d+)x(\d+)([+-]\d+)([+-]\d+)", data["geometry"])
                if old:
                    width, height, x, y = map(int, old.groups())
                    sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
                    width = min(sw - 32, width)
                    height = min(sh - 90, height)
                    self.root.geometry(
                        f"{width}x{height}+{max(0, min(x, sw - width - 12))}+{max(12, min(y, sh - height - 82))}"
                    )
            desired_language = self._requested_language or data.get("language", "zh")
            if desired_language in ("zh", "en") and desired_language != self.lang:
                self.toggle_language()
            self.last = data.get("last")
            self.experiments = [
                Experiment(**x)
                for x in data.get("experiments", [])
                if all(Path(p).is_file() for p in x["files"])
            ]
            self.inputs = [p for e in self.experiments for p in e.files]
            self.render_catalog()
            self.refresh_output()
            if self.experiments:
                self.log(
                    "Restored group settings and display order."
                    if self.lang == "en"
                    else "已恢复上次的分组和显示顺序。"
                )
        except (OSError, ValueError, TypeError, KeyError, tk.TclError):
            pass

    def close(self):
        if self.running and (
            not messagebox.askyesno("正在计算", "关闭将中断计算，是否关闭？", parent=self.root)
        ):
            return
        self.persist()
        self.root.destroy()


def launch(execute, smoke=None, language=None):
    Desktop(execute, smoke, language)
