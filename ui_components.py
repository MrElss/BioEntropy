import json, os
import tkinter as tk
from tkinter import ttk, scrolledtext
from tk_localization import ChoiceVar, localized_callback

from desk_theme import INK, apply as style, fit_window


class InterfaceHelpers:
    def _style(self):
        style(self.root)

    def text(self, w, zh, en):
        self.trans.append((w, zh, en))
        w.configure(text=en if self.lang == "en" else zh)
        return w

    def button(self, parent, zh, en, command, **kw):
        return self.text(ttk.Button(parent, command=command, **kw), zh, en)

    def section(self, parent, zh, en):
        f = self.text(ttk.LabelFrame(parent, style="Card.TLabelframe", padding=10), zh, en)
        f.pack(fill="x", padx=16, pady=(0, 12))
        return f

    def toggle_language(self):
        self.lang = "en" if self.lang == "zh" else "zh"
        for w, zh, en in self.trans:
            w.configure(text=en if self.lang == "en" else zh)
        self.note_for(self.current())
        self.ui.translate()

    def log(self, text):
        self.ui.log(text)

    def show_text(self, title, text):
        w = tk.Toplevel(self.root)
        w.title(title)
        fit_window(w, self.root, 850, 560)
        w.transient(self.root)
        w.bind("<Escape>", lambda e: w.destroy())
        box = scrolledtext.ScrolledText(
            w,
            wrap="word",
            font=("Microsoft YaHei UI", 11),
            padx=22,
            pady=16,
            fg=INK,
            bd=0,
            spacing3=6,
        )
        box.pack(fill="both", expand=True)
        box.insert("1.0", text)
        box.configure(state="disabled")

    def shannon_dialog(self):
        self.ui.show("cross")

    def g_dialog(self):
        self.ui.show("g")

    def preview(self):
        self.ui.latest()


def show_preview(parent, path, default="Shannon"):
    from PIL import Image, ImageTk

    owner = getattr(parent, "_bioentropy_owner", None)
    if (path / "结果表.xlsx").is_file():
        import pandas as pd

        with pd.ExcelFile(path / "结果表.xlsx") as book:
            sheet = "图表索引" if "图表索引" in book.sheet_names else "Figure index"
            entries = pd.read_excel(
                book, sheet_name=sheet, dtype={"Experiment": str, "Method": str}
            ).to_dict("records")
    else:
        entries = json.loads((path / "图表索引.json").read_text("utf-8"))
    w = tk.Toplevel(parent)
    w.title("BioEntropy · 结果图")
    fit_window(w, parent, 1120, 820)
    available = list(dict.fromkeys(x["Method"] for x in entries if x["Method"] != "NMD")) or [
        "none"
    ]
    names = {"Shannon": "Shannon熵", "Renyi2": "Rényi二阶熵", "Energy": "能量距离", "none": "仅NMD"}
    lookup_methods = {names[key]: key for key in available}
    chosen = default if default in available else available[0]
    controls = ttk.Frame(w, padding=12)
    controls.pack(fill="x")
    exp = tk.StringVar(value=entries[0]["Experiment"])
    method = ChoiceVar(owner, value=names[chosen]) if owner else tk.StringVar(value=names[chosen])
    selected = ChoiceVar(owner) if owner else tk.StringVar()
    ttk.Label(controls, text="实验").pack(side="left")
    eb = ttk.Combobox(
        controls,
        textvariable=exp,
        values=list(dict.fromkeys(x["Experiment"] for x in entries)),
        state="readonly",
        width=24,
    )
    eb.pack(side="left", padx=(6, 18))
    ttk.Label(controls, text="本次方法").pack(side="left")
    mb = ttk.Combobox(
        controls, textvariable=method, values=list(lookup_methods), state="readonly", width=18
    )
    mb.pack(side="left", padx=(6, 18))
    row = ttk.Frame(w, padding=(12, 0, 12, 8))
    row.pack(fill="x")
    picker = ttk.Combobox(row, textvariable=selected, state="readonly", width=75)
    picker.pack(side="left")
    image_label = ttk.Label(w, anchor="center")
    image_label.pack(fill="both", expand=True, padx=10, pady=10)
    lookup = {}
    cache = {"image": None, "timer": None}

    def render(*args):
        item = lookup.get(selected.get())
        if not item:
            return
        if item["File"].endswith(".html"):
            image_label.configure(image="", text="三维交互图：点击右侧“打开当前图”可拖动旋转。")
            return
        image_label.configure(text="")
        with Image.open(path / item["File"]) as im:
            im = im.copy()
            im.thumbnail(
                (max(200, w.winfo_width() - 30), max(200, w.winfo_height() - 125)),
                Image.Resampling.LANCZOS,
            )
        cache["image"] = ImageTk.PhotoImage(im)
        image_label.configure(image=cache["image"])

    def refresh(*args):
        key = lookup_methods[method.get()]
        previous = selected.get()[:3]
        lookup.clear()
        for item in sorted(
            (x for x in entries if x["Experiment"] == exp.get() and x["Method"] in ("NMD", key)),
            key=lambda x: x["Number"],
        ):
            lookup[f"图{item['Number']:02d}  {item['Title']}"] = item
        picker.configure(values=list(lookup))
        selected.set(next((x for x in lookup if x.startswith(previous)), next(iter(lookup))))
        render()

    def resized(e):
        if e.widget != w:
            return
        if cache["timer"]:
            w.after_cancel(cache["timer"])
        cache["timer"] = w.after(120, render)

    if owner:
        refresh = localized_callback(owner, refresh)
        render = localized_callback(owner, render)
    eb.bind("<<ComboboxSelected>>", refresh)
    mb.bind("<<ComboboxSelected>>", refresh)
    picker.bind("<<ComboboxSelected>>", render)
    w.bind("<Configure>", resized)
    ttk.Button(
        row,
        text="打开当前图",
        command=lambda: os.startfile(str(path / lookup[selected.get()]["File"])),
    ).pack(side="right", padx=8)
    ttk.Button(row, text="打开结果文件夹", command=lambda: os.startfile(str(path))).pack(
        side="right"
    )
    w.update_idletasks()
    refresh()
