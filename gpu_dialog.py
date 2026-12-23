import tkinter as tk
from tkinter import ttk
from desk_theme import label, action, fit_window, INK, MUTED


def confirm_cpu(parent, lang, cause, count):
    zh = lang == "zh"
    popup = tk.Toplevel(parent)
    popup.withdraw()
    popup.title("选择计算设备" if zh else "Choose a compute device")
    popup.transient(parent)
    popup.resizable(False, False)
    result = False

    def finish(value):
        nonlocal result
        result = value
        popup.destroy()

    panel = ttk.Frame(popup, padding=(24, 22))
    panel.pack(fill="both", expand=True)
    width = min(
        parent.winfo_screenwidth() - 106, max(450, int(375 * parent.tk.call("tk", "scaling")))
    )
    label(panel, "请选择计算设备" if zh else "Choose a compute device", 13, INK, True).pack(
        anchor="w"
    )
    label(panel, cause, 10, INK, wraplength=width, justify="left").pack(anchor="w", pady=(12, 10))
    message = (
        f"本次临床分析包含 {count:,} 次置换。使用 CPU 可能需要数小时。继续计算将沿用本次分析参数。"
        if zh
        else f"This clinical analysis uses {count:,} permutations. CPU computation may take hours. Your analysis settings will stay the same."
    )
    label(panel, message, 10, MUTED, wraplength=width, justify="left").pack(anchor="w")
    buttons = ttk.Frame(panel)
    buttons.pack(fill="x", pady=(22, 0))
    action(
        buttons,
        "使用 CPU 继续" if zh else "Continue on CPU",
        lambda: finish(True),
        "Accent.TButton",
    ).pack(side="right")
    cancel = action(buttons, "取消计算" if zh else "Cancel analysis", lambda: finish(False))
    cancel.pack(side="right", padx=(0, 10))
    popup.bind("<Escape>", lambda e: finish(False))
    popup.protocol("WM_DELETE_WINDOW", lambda: finish(False))
    popup.update_idletasks()
    fit_window(popup, parent, popup.winfo_reqwidth() + 4, popup.winfo_reqheight() + 4)
    popup.deiconify()
    popup.lift()
    popup.grab_set()
    cancel.focus_set()
    parent.wait_window(popup)
    return result
