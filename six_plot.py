import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm, ticker as mt
import os, math
from pathlib import Path
from matplotlib.lines import Line2D
import json

here = Path(__file__).resolve().parent
fonts = Path(os.getenv("WINDIR")) / "Fonts"
STYLE = dict(
    {
        "text.usetex": False,
        "font.family": "Arial",
        "font.size": 13,
        "axes.linewidth": 1.18,
        "axes.spines.right": False,
        "axes.spines.top": False,
        "pdf.fonttype": 42,
        "svg.fonttype": "none",
        "axes.unicode_minus": True,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "axes.labelcolor": "#141414",
        "xtick.color": "#141414",
        "ytick.color": "#141414",
        "text.color": "#111111",
        "axes.edgecolor": "#101010",
        "mathtext.fontset": "custom",
        "mathtext.rm": "Arial",
        "mathtext.it": "Arial:italic",
        "mathtext.bf": "Arial:bold",
    }
)


def sig(p):
    if p < 0.0001:
        return r"$P_{\mathrm{Holm}} < 0.0001$"
    return r"$P_{\mathrm{Holm}} = " + f"{p:.5f}" + r"$"


def signed(z, n=3):
    return f"{z:.{n}f}".replace("-", "−")


def chart(summary, out, stem):
    with plt.rc_context(STYLE):
        _chart(summary, out, stem)


def _chart(summary, out, stem):
    fig = plt.figure(figsize=(12.6, 5.35))
    modelnames = ["Hamster", "KK-Ay", "db/db"]
    labels = ["Weight", "Glucose", "Lipid", "Insulin", "Liver", "Kidney", r"Pooled $G$"]
    colors = ["#88088E", "#0753A9", "#078544"]
    series = [m["rows"] for m in summary]
    low = min([x["g"] for r in series for x in r] + [r[-1]["lo"] for r in series])
    high = max([x["g"] for r in series for x in r] + [r[-1]["hi"] for r in series])
    xr = (min(-0.5, math.floor((low - 0.09) * 2) / 2), max(2.1, math.ceil((high + 0.08) * 10) / 10))
    for i, (m, title, rows, co) in enumerate(zip(summary, modelnames, series, colors)):
        at = 0.106 + 0.333 * i
        ax = fig.add_axes([at, 0.190, 0.203, 0.577])
        ax.set_xlim(*xr)
        ax.set_ylim(-0.6, 6.65)
        ax.set_yticks(range(6, -1, -1), labels)
        ax.set_xlabel(r"Hedges’ $g$", labelpad=5.8, fontsize=14)
        ax.set_xticks(np.arange(np.ceil(xr[0]), xr[1] + 1e-9, 1))
        ax.xaxis.set_minor_locator(mt.MultipleLocator(0.5))
        ax.xaxis.set_major_formatter(
            mt.FuncFormatter(lambda x, _: "0.0" if abs(x) < 1.0e-8 else f"{x:.1f}")
        )
        ax.tick_params(axis="y", length=3.1, width=1.05, pad=5, labelsize=13.2)
        ax.tick_params(axis="x", length=6.4, width=1.08, pad=3, labelsize=11.6)
        ax.tick_params(which="minor", length=3.4, width=0.86, axis="x")
        ax.scatter(
            [x["g"] for x in rows[:6]],
            np.arange(6, 0, -1),
            s=57,
            facecolor="#FF393A",
            edgecolors="none",
            zorder=4,
        )
        pool = rows[-1]
        ax.plot(pool["g"], 0, "o", ms=7.2, color=co, zorder=5)
        if pool["Ready"]:
            ax.plot([pool["lo"], pool["hi"]], [0, 0], color=co, lw=1.15, marker="|")
        center = 0.17 + 0.333 * i
        fig.text(
            center,
            0.935,
            title,
            fontsize=16.0,
            fontstyle="italic" if i == 2 else "normal",
            fontweight="bold",
            ha="center",
            va="center",
        )
        fig.text(center, 0.87, sig(pool["adj"]), fontsize=12.6, ha="center", va="center")
        fig.text(
            center,
            0.812,
            r"Pooled $G$ = "
            + signed(pool["g"], 2)
            + (
                " [" + signed(pool["lo"]) + ", " + signed(pool["hi"]) + "]"
                if pool["Ready"]
                else "   CI pending"
            ),
            ha="center",
            va="center",
            fontsize=12.5,
        )
    fig.text(
        0.5,
        0.031,
        "HTD1801 vs PM   |   Positive values favor HTD1801 under the assigned directions.    Bars show exploratory 95% bootstrap CIs for pooled G.",
        ha="center",
        va="center",
        fontsize=10.25,
        color="#3f444b",
    )
    for ext in ["png", "svg", "pdf"]:
        fig.savefig(
            out / (stem + "." + ext),
            dpi=360,
            metadata={"Creator": "", "Title": "Domain effect sizes in three animal models"},
        )
    plt.close(fig)
