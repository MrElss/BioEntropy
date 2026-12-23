from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageDraw, ImageTk

BG = "#F3F6FA"
INK = "#162F47"
MUTED = "#577088"
LINE = "#DDE6EF"
TEAL = "#007F79"
NAVY = "#102940"
MINT = "#52DBCA"
SOFT = "#E4F5F2"
WHITE = "#FFFFFF"
FACE = "Microsoft YaHei UI"


def font(size=10, bold=False):
    return (FACE, size, "bold" if bold else "normal")


def mix(a, b, t):
    return "#" + "".join(
        f"{round(int(a[i : i + 2], 16) * (1 - t) + int(b[i : i + 2], 16) * t):02x}"
        for i in (1, 3, 5)
    )


def rounded(w, h, r, fill, border=None):
    a = 4
    im = Image.new("RGBA", (w * a, h * a))
    ImageDraw.Draw(im).rounded_rectangle(
        (0, 0, w * a - 1, h * a - 1), r * a, fill, outline=border, width=a
    )
    return im.resize((w, h), Image.Resampling.LANCZOS)


def art(size, kind, c):
    z = size * 4 / 24
    im = Image.new("RGBA", (4 * size, 4 * size))
    d = ImageDraw.Draw(im)

    def line(*v, w=1.85):
        d.line([round(t * z) for t in v], fill=c, width=round(z * w), joint="curve")

    def box(x, y, w, h, r=1.5):
        d.rounded_rectangle(
            (x * z, y * z, (x + w) * z, (y + h) * z), radius=r * z, outline=c, width=round(z * 1.8)
        )

    def dot(x, y, r, fill=None):
        d.ellipse(((x - r) * z, (y - r) * z, (x + r) * z, (y + r) * z), fill=fill or c)

    def ring(x, y, r):
        d.ellipse(
            ((x - r) * z, (y - r) * z, (x + r) * z, (y + r) * z), outline=c, width=round(z * 1.8)
        )

    if kind == "logo":
        for i in range(46):
            r = 1.5 * math.sqrt(i + 1)
            th = i * 2.39996
            dot(
                12 + math.cos(th) * r,
                12 + math.sin(th) * r,
                0.72 + 0.065 * math.sqrt(i),
                mix("#CCFFF5", MINT, min(1, i / 32)),
            )
    elif kind == "data":
        line(8, 3, 16, 3)
        line(10, 3, 10, 10, 4, 19, 4, 21, 20, 21, 20, 19, 14, 10, 14, 3)
        line(7.5, 14, 16.5, 14)
    elif kind == "clinic":
        box(3, 4, 18, 16, 3)
        line(5, 12, 8, 12, 10, 8, 13, 16, 15, 12, 19, 12)
    elif kind == "g":
        for y, a, b, x in [(5, 4, 18, 9), (12, 8, 21, 15), (19, 3, 15, 7)]:
            line(a, y, b, y)
            line(a, y - 2, a, y + 2)
            line(b, y - 2, b, y + 2)
            dot(x, y, 2.5)
    elif kind == "cross":
        line(2, 18, 6, 18, 10, 8, 14, 18, 22, 18)
        line(2, 14, 5, 12, 8, 16, 12, 12, 16, 5, 19, 11, 22, 11, w=1.55)
        dot(16, 5, 1.6)
    elif kind in ("folder", "open"):
        line(3, 19, 3, 5, 4, 4, 10, 4, 12, 7, 20, 7, 21, 8, 21, 19, 20, 20, 4, 20, 3, 19)
        line(3, 10, 21, 10)
    elif kind == "results":
        box(3, 3, 18, 18, 2.4)
        line(7.5, 16, 7.5, 11)
        line(12, 16, 12, 7)
        line(16.5, 16, 16.5, 13)
    elif kind in ("sheet", "load", "doc"):
        line(5, 21, 5, 3, 14, 3, 19, 8, 19, 21, 5, 21)
        line(14, 3, 14, 8, 19, 8)
        if kind == "sheet":
            box(8, 11, 8, 7, 0.4)
            line(12, 11, 12, 18, w=1.4)
            line(8, 14.5, 16, 14.5, w=1.4)
        elif kind == "load":
            line(12, 10, 12, 18)
            line(9, 15, 12, 18, 15, 15)
        else:
            line(8, 12, 16, 12)
            line(8, 16, 16, 16)
    elif kind == "log":
        box(3, 4, 18, 16, 2.5)
        line(6.5, 9, 10, 12, 6.5, 15)
        line(12, 15, 17, 15)
    elif kind == "guide":
        line(12, 6, 8, 4, 3, 4, 3, 18, 8, 18, 12, 20, 16, 18, 21, 18, 21, 4, 16, 4, 12, 6, 12, 20)
    elif kind == "save":
        line(4, 4, 16, 4, 20, 8, 20, 20, 4, 20, 4, 4)
        line(8, 4, 8, 10, 15, 10, 15, 4)
        line(8, 20, 8, 14, 16, 14, 16, 20)
    elif kind == "play":
        d.polygon([(7 * z, 4 * z), (20 * z, 12 * z), (7 * z, 20 * z)], fill=c)
    elif kind in ("check", "ok"):
        ring(12, 12, 9)
        line(7.5, 12, 11, 15.5, 16.8, 9)
    elif kind == "clock":
        ring(12, 12, 9)
        line(12, 6, 12, 12, 16, 14)
    elif kind == "error":
        ring(12, 12, 9)
        line(12, 6.5, 12, 13)
        dot(12, 16.6, 1.2)
    elif kind == "plus":
        line(4, 12, 20, 12)
        line(12, 4, 12, 20)
    elif kind == "arrow":
        line(4, 12, 19, 12)
        line(13, 6, 19, 12, 13, 18)
    elif kind == "switch":
        line(4, 8, 20, 8, 16, 4)
        line(20, 16, 4, 16, 8, 20)
    elif kind == "gear":
        for y, x in [(5, 9), (12, 16), (19, 7)]:
            line(3, y, x - 2.6, y)
            line(x + 2.6, y, 21, y)
            ring(x, y, 2.6)
    elif kind == "lang":
        ring(12, 12, 9)
        line(3, 12, 21, 12)
        d.ellipse((8 * z, 3 * z, 16 * z, 21 * z), outline=c, width=round(z * 1.65))
    elif kind == "close":
        line(6, 6, 18, 18)
        line(6, 18, 18, 6)
    elif kind == "chart":
        line(3, 4, 3, 20, 21, 20)
        line(6, 15, 10, 9, 14, 12, 20, 5)
    elif kind == "copy":
        box(8, 8, 12, 13)
        line(6, 16, 4, 16, 4, 3, 15, 3, 15, 6)
    elif kind == "down":
        line(12, 3, 12, 16)
        line(7, 11, 12, 16, 17, 11)
        line(4, 16, 4, 20, 20, 20, 20, 16)
    elif kind == "order":
        line(3, 8, 7, 4, 11, 8)
        line(7, 4, 7, 20)
        line(13, 16, 17, 20, 21, 16)
        line(17, 20, 17, 4)
    elif kind == "up":
        line(4, 15, 12, 7, 20, 15)
    return im.resize((size, size), Image.Resampling.LANCZOS)


def wave(w=460, h=196):
    scale = 3
    im = Image.new("RGB", (w * scale, h * scale), WHITE)
    d = ImageDraw.Draw(im)

    def point(x, z):
        u = x - 0.17 * (z - 0.5)
        f = math.exp(-(((u - 0.48 - 0.09 * math.sin(4 * z)) / 0.145) ** 2))
        g = math.exp(-(((u - 0.84 + 0.14 * z) / 0.19) ** 2))
        return x * w * scale, (
            0.60
            + 0.30 * z
            - (0.52 - 0.25 * z) * f
            - (0.24 + 0.12 * z) * g
            + 0.03 * math.sin(x * 15 + z * 6)
        ) * h * scale

    for j in range(33):
        z = j / 32
        base = mix("#2D659D", "#00AC9C", z)
        for k in range(94):
            x = k / 94
            weight = max(0, min(1, x * 3.8, (1 - x) * 6)) * max(0.04, min(1, 1.8 - j / 24))
            if j % 5 == 0:
                d.line(
                    [point(x, z), point((k + 1) / 94, z)],
                    fill=mix(WHITE, base, 0.30 * weight),
                    width=2,
                )
            p, q = point(x, z)
            r = (0.45 + 0.8 * weight) * scale
            d.ellipse(
                (p - r, q - r, p + r, q + r),
                fill=mix(WHITE, base, weight * (0.9 if j % 2 else 0.56)),
            )
    for x, z in [
        (0.22, 0.38),
        (0.37, 0.73),
        (0.47, 0.22),
        (0.57, 0.42),
        (0.69, 0.16),
        (0.77, 0.68),
        (0.87, 0.31),
    ]:
        p, q = point(x, z)
        for r, colour in [(18, "#E9F8F8"), (11, mix("#3B77AD", "#00A69A", z))]:
            d.ellipse((p - r, q - r, p + r, q + r), fill=colour)
    return im.resize((w, h), Image.Resampling.LANCZOS)


def icon(parent, k, c=INK, size=18):
    root = parent._root()
    if not hasattr(root, "_art"):
        root._art = {}
    key = (k, c, size)
    if key not in root._art:
        root._art[key] = ImageTk.PhotoImage(art(size, k, c), master=root)
    return root._art[key]


def apply(root):
    st = ttk.Style(root)
    st.theme_use("clam")
    root.configure(bg=BG)
    root._surfaces = []
    root.option_add("*Font", font())
    root.option_add("*TCombobox*Listbox.font", font())
    root.option_add("*TCombobox*Listbox.selectBackground", TEAL)
    root.option_add("*TCombobox*Listbox.selectForeground", WHITE)
    st.configure(
        ".",
        font=font(),
        foreground=INK,
        background=WHITE,
        selectbackground="#D9EFEE",
        selectforeground=INK,
        focuscolor=TEAL,
    )
    st.configure("TFrame", background=WHITE)
    st.configure("TLabel", background=WHITE, foreground=INK)
    for name, bg in [("Page", BG), ("Card", WHITE), ("Rail", NAVY)]:
        st.configure(name + ".TFrame", background=bg)
        st.configure(name + ".TLabel", background=bg, foreground=INK)

    def tile(bg, border, r):
        w, h = (372, 190) if r >= 12 else (142, 54)
        img = ImageTk.PhotoImage(rounded(w, h, r, bg, border), master=root)
        root._surfaces.append(img)
        return img

    def surface(key, style, r, bg, bd, states, children):
        st.element_create(
            key,
            "image",
            tile(bg, bd, r),
            *[(s, tile(b, border, r)) for s, b, border in states],
            border=r + 1,
            padding=2 if r < 12 else 0,
            width=6,
            height=8,
            sticky="nsew",
        )
        st.layout(style, [(key, dict(sticky="nsew", children=children))])

    for key, colour, edge in [
        ("Panel", WHITE, LINE),
        ("Inset", "#F4F9FC", "#E6EEF4"),
        ("Mint", SOFT, "#CDEBE6"),
    ]:
        surface(
            key + ".surface",
            key + ".TFrame",
            12,
            colour,
            edge,
            [],
            [("Frame.padding", {"sticky": "nsew"})],
        )
        st.configure(key + ".TFrame", background=BG if key == "Panel" else WHITE)
    for name, bg, border, fg, over, hit in [
        ("", WHITE, "#CBD9E4", INK, "#F0F8FA", "#E2EFF2"),
        ("Accent.", TEAL, TEAL, WHITE, "#026D69", "#035A55"),
        ("Quiet.", WHITE, WHITE, MUTED, "#EEF4F8", "#DAE9F0"),
        ("Soft.", "#E8F6F4", "#E8F6F4", "#006D69", "#D6EEEB", "#C6E9E6"),
        ("Danger.", WHITE, WHITE, "#A44441", "#FDEEEE", "#F7DFDF"),
        ("Small.", WHITE, "#D6E2E9", INK, "#EDF7F8", "#DCEDEF"),
    ]:
        acc = name == "Accent."
        sm = name in ("Quiet.", "Small.", "Danger.")
        key = name + "TButton"
        surfstates = [
            ("disabled", "#B3CECD" if acc else "#F5F7FA", "#B3CECD" if acc else "#E5EBF1"),
            ("pressed", hit, hit if acc else "#7DBCB7"),
            ("active", over, over if acc else "#9ECBC9"),
            ("focus", bg, "#479FD6"),
        ]
        surface(
            name + "Control.face",
            key,
            7,
            bg,
            border,
            surfstates,
            [
                (
                    "Button.padding",
                    dict(sticky="nsew", children=[("Button.label", {"sticky": "nsew"})]),
                )
            ],
        )
        st.configure(
            key,
            foreground=fg,
            background=WHITE,
            anchor="center",
            font=font(10, acc),
            padding=(10, 6) if sm else (15, 10),
            width=-1,
            relief="flat",
            borderwidth=0,
        )
        st.map(
            key,
            background=[("disabled", WHITE), ("active", WHITE), ("!disabled", WHITE)],
            foreground=[
                ("disabled", WHITE if acc else "#91A1AF"),
                ("active", fg),
                ("!disabled", fg),
            ],
        )
    for name in ("TEntry", "TCombobox"):
        st.configure(
            name,
            background=WHITE,
            fieldbackground=WHITE,
            foreground=INK,
            arrowcolor=MUTED,
            lightcolor=WHITE,
            darkcolor=WHITE,
            bordercolor="#C7D6E3",
            padding=(8, 6),
            arrowsize=15,
            insertcolor=INK,
        )
        st.map(
            name,
            background=[("disabled", "#F1F4F7"), ("active", "#F1F9F9"), ("!disabled", WHITE)],
            fieldbackground=[("disabled", "#F1F4F7"), ("!disabled", WHITE)],
            bordercolor=[("focus", TEAL), ("active", "#88B8BE")],
            foreground=[("disabled", "#768DA2"), ("!disabled", INK)],
            selectbackground=[("readonly", WHITE)],
            selectforeground=[("readonly", INK)],
        )
    for kind in ("TCheckbutton", "TRadiobutton"):
        st.configure(kind, background=WHITE, padding=(0, 3), font=font(), focuscolor=WHITE)
        st.map(
            kind,
            background=[("active", WHITE)],
            foreground=[("disabled", "#869AAD"), ("active", TEAL)],
        )
        kind0 = "Checkbutton" if kind == "TCheckbutton" else "Radiobutton"

        def mark(on, disabled):
            im = Image.new("RGBA", (76, 76))
            d = ImageDraw.Draw(im)
            color = "#AAC1CB" if disabled else TEAL
            d.rounded_rectangle(
                (4, 4, 67, 67),
                13 if kind == "TCheckbutton" else 32,
                fill=color if on and kind == "TCheckbutton" else WHITE,
                outline=color if on else "#9EB4C4",
                width=5,
            )
            if on:
                if kind == "TCheckbutton":
                    d.line((17, 35, 30, 48, 55, 22), width=8, fill=WHITE, joint="curve")
                else:
                    d.ellipse((19, 19, 52, 52), fill=color)
            pic = ImageTk.PhotoImage(im.resize((19, 19), Image.Resampling.LANCZOS), master=root)
            root._surfaces.append(pic)
            return pic

        st.element_create(
            kind0 + ".badge",
            "image",
            mark(False, False),
            ("disabled", "selected", mark(True, True)),
            ("selected", mark(True, False)),
            ("disabled", mark(False, True)),
        )
        st.layout(
            kind,
            [
                (
                    kind0 + ".padding",
                    {
                        "sticky": "nswe",
                        "children": [
                            (kind0 + ".badge", {"side": "left", "sticky": ""}),
                            (
                                kind0 + ".focus",
                                {
                                    "side": "left",
                                    "sticky": "w",
                                    "children": [(kind0 + ".label", {"sticky": "nswe"})],
                                },
                            ),
                        ],
                    },
                )
            ],
        )
        st.map(kind, focuscolor=[("focus", TEAL)])
    st.configure(
        "Treeview",
        background=WHITE,
        fieldbackground=WHITE,
        foreground=INK,
        borderwidth=0,
        rowheight=max(32, int(root.winfo_fpixels("1i") * 0.30)),
        font=font(),
    )
    st.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    st.map("Treeview", background=[("selected", "#DDF3EF")], foreground=[("selected", "#075E5C")])
    st.configure(
        "Treeview.Heading",
        font=font(9, True),
        foreground="#48647D",
        background="#EEF4F8",
        bordercolor="#EEF4F8",
        borderwidth=0,
        lightcolor="#EEF4F8",
        darkcolor="#EEF4F8",
        padding=(4, 7),
        relief="flat",
    )
    st.map("Treeview.Heading", background=[("active", "#E6EFF4")])
    st.configure(
        "TScrollbar",
        troughcolor="#F2F6F9",
        background="#C7D6E1",
        bordercolor=WHITE,
        arrowcolor=MUTED,
        lightcolor=WHITE,
        darkcolor=WHITE,
        arrowsize=12,
    )
    st.configure("TLabelframe", background=WHITE, bordercolor=LINE, relief="solid", borderwidth=1)
    st.configure("TLabelframe.Label", background=WHITE, foreground=INK, font=font(10, True))
    st.configure(
        "TNotebook", background=BG, bordercolor=LINE, borderwidth=0, tabmargins=(0, 0, 0, 0)
    )
    st.configure(
        "TNotebook.Tab",
        padding=(9, 8),
        font=font(10, True),
        lightcolor=LINE,
        bordercolor=LINE,
        background=BG,
        foreground=MUTED,
    )
    st.map(
        "TNotebook.Tab",
        foreground=[("selected", TEAL)],
        background=[("selected", WHITE), ("active", "#E3F0F4")],
    )
    st.configure(
        "TProgressbar",
        background=TEAL,
        troughcolor="#E4F0F2",
        bordercolor=WHITE,
        lightcolor=TEAL,
        darkcolor=TEAL,
        thickness=4,
    )
    root.bind_class(
        "TButton",
        "<Enter>",
        lambda ev: (
            ev.widget.configure(cursor="hand2") if not ev.widget.instate(["disabled"]) else None
        ),
        add="+",
    )
    root.bind_class("TButton", "<Return>", lambda e: (e.widget.invoke(), "break")[1])
    for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind_class("TCombobox", event, lambda e: "break")


def action(parent, text, command, style="TButton", symbol=None, **kw):
    if symbol:
        col = WHITE if style == "Accent.TButton" else TEAL if style == "Soft.TButton" else MUTED
        kw.update(image=icon(parent, symbol, col, 17), compound="left")
        text = "  " + text
    return ttk.Button(parent, text=text, command=command, style=style, cursor="hand2", **kw)


def label(parent, text, size=10, colour=INK, bold=False, **kw):
    return ttk.Label(parent, text=text, font=font(size, bold), foreground=colour, **kw)


def fit_window(win, owner, w, h, minw=680, minh=430):
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    w, h = min(sw - 36, w), min(sh - 94, h)
    win.minsize(min(w, minw), min(h, minh))
    x = owner.winfo_rootx() + (owner.winfo_width() - w) // 2
    y = owner.winfo_rooty() + (owner.winfo_height() - h) // 2
    win.geometry(f"{w}x{h}+{max(0, min(sw - w - 12, x))}+{max(32, min(sh - h - 60, y))}")


class Scroll(ttk.Frame):
    def __init__(self, host, colour=BG):
        super().__init__(host, style="Page.TFrame")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.view = tk.Canvas(
            self, bd=0, highlightthickness=0, background=colour, yscrollincrement=24
        )
        self.view.grid(row=0, column=0, sticky="nsew")
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.view.yview)
        self.bar.grid(row=0, column=1, sticky="ns")
        self.view.configure(yscrollcommand=self.track)
        self.content = ttk.Frame(self.view, style="Page.TFrame" if colour == BG else "Card.TFrame")
        self.slot = self.view.create_window(0, 0, window=self.content, anchor="nw")
        self.view.bind("<Configure>", self.update_width)
        self.content.bind(
            "<Configure>", lambda e: self.view.configure(scrollregion=self.view.bbox("all"))
        )
        self.view._scroll_area = self

    def update_width(self, event):
        self.view.itemconfigure(self.slot, width=event.width)

    def track(self, a, b):
        self.bar.set(a, b)
        if float(a) <= 0 and float(b) >= 1:
            self.bar.grid_remove()
        else:
            self.bar.grid()


def wheel(e):
    w = e.widget
    if not isinstance(w, tk.Misc):
        return
    while w:
        if isinstance(w, (tk.Text, tk.Listbox, ttk.Treeview, ttk.Combobox)):
            return
        if hasattr(w, "_scroll_area"):
            if w.bbox("all") and w.winfo_height() < w.bbox("all")[3]:
                w.yview_scroll(-int(e.delta / 120), "units")
            return
        w = w.master
