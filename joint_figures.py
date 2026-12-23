import math
from html import escape
from itertools import groupby

import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

from clinical_prism import filename as prism_filename
from joint_statistics import PRIMARY
from joint_visits import study_title, visit_label
from plots import plt, setup

INK = "#18384F"
MUTED = "#48647B"
TEAL = "#008475"
STYLES = [("#176CA4", "o", "-"), ("#D45E27", "s", "--")]


def decorate(ax):
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#DFE8EF", linewidth=0.7)
    ax.tick_params(colors=MUTED, labelsize=9, length=0, pad=5)
    for s in ("bottom", "left"):
        ax.spines[s].set_color("#C8D5E0")
    ax.yaxis.set_major_locator(MaxNLocator(nbins=4))


@plt.rc_context()
def figures(out, cases, result, summary, lang, progress):
    setup()
    plt.rcParams["text.parse_math"] = False
    tr = lambda a, b: a if lang == "zh" else b
    groups, points, metrics, counts, bounds = summary
    tests = result[2]
    nperm = 0 if tests.empty else int(tests.Permutations.max())
    lookup = tests.set_index(
        ["Study", "Group", "Week", "Metric", "Contrast"]
    ).Significance.to_dict()
    root = out / "figures"
    root.mkdir(exist_ok=True)
    labels = dict(
        NMD=tr("马氏距离", "Mahalanobis distance"),
        Energy=tr("能量距离", "Energy distance"),
        Shannon=tr("Shannon 熵", "Shannon entropy"),
        Gaussian=tr("协方差高斯熵", "Gaussian entropy"),
        Renyi2=tr("Rényi 二阶熵", "Rényi entropy of order 2"),
    )
    mode = next(iter(cases.values())).mode
    aligned = (
        tr("基线对齐指数", "Aligned indices")
        if mode == "A"
        else tr("相对基线变化量", "Changes from baseline")
    )
    foot = (
        (
            f"{nperm:,} "
            + tr("次置换，Holm 校正", "permutations, Holm adjustment")
            + tr("  † 复核跨阈值", "  † threshold crossed")
            + "     * P < 0.05     ** P < 0.01     *** P < 0.001     ns P ≥ 0.05"
        )
        if nperm
        else tr("本次仅计算数值。", "Estimates only.")
    )
    entries = []

    def text(fig, x, y, s, fs=10, bold=False, color=MUTED, width=0.90):
        artist = fig.text(
            x, y, s, fontsize=fs, weight="bold" if bold else "normal", va="center", color=color
        )
        length = artist.get_window_extent(renderer=fig.canvas.get_renderer()).width
        if length > width * fig.bbox.width:
            artist.set_fontsize(max(6, fs * width * fig.bbox.width / length))
        return artist

    def header(fig, title, sub, arms, normal=False):
        text(fig, 0.042, 0.946, title, 18, True, INK, 0.59)
        text(fig, 0.042, 0.888, sub, 10.3)
        lines = [
            Line2D([], [], color=c, marker=m, ls=l, markersize=6, lw=1.7) for c, m, l in STYLES
        ]
        if arms[-1] is None:
            arms = arms[:1]
            lines = lines[:1]
        legends = [
            tr("原安慰剂组", "Original placebo")
            if x == "Placebo" and all(c.legacy for c in cases.values())
            else x
            for x in arms
        ]
        if normal:
            lines.append(Line2D([], [], color=TEAL, ls=":", lw=2))
            legends.append("Normal")
        lg = fig.legend(
            lines,
            legends,
            frameon=False,
            ncol=len(lines),
            loc="center right",
            bbox_to_anchor=(0.98, 0.946),
            fontsize=10,
            labelcolor=INK,
        )
        width = lg.get_window_extent(renderer=fig.canvas.get_renderer()).width / fig.bbox.width
        if width > 0.34:
            for a in lg.get_texts():
                a.set_fontsize(max(6, 10 * 0.32 / width))

    def save(fig, title, filename):
        entries.append((title, filename))
        fig.savefig(root / (filename + ".png"), dpi=160)
        pdf.savefig(fig, dpi=160)
        plt.close(fig)

    def trend(pairs, measures, raw, name, title):
        fig, grid = plt.subplots(len(pairs), 3, figsize=(16, 4 + 2.35 * len(pairs)), squeeze=False)
        fig.subplots_adjust(left=0.095, right=0.98, bottom=0.16, top=0.79, hspace=0.6, wspace=0.215)
        normal = raw and any(m in ("Shannon", "Renyi2", "Gaussian") for m in measures)
        if raw:
            sub = tr(
                "当次组估计，点线为健康参照组熵。",
                "Visit estimates. Dotted lines indicate Normal entropy.",
            )
        elif mode == "B":
            sub = tr(
                "使用共同校准参数，各组减自身基线，保留原单位。",
                "Common calibration. Changes from each group's baseline in original units.",
            )
        else:
            sub = tr(
                "每组减自身基线，按库内各指标变化范围换算为 0–100。",
                "Changes from each group's baseline, scaled to 0–100 within each study and measure.",
            )
        if all(cases[t].phase == 24 for t, _, _ in pairs):
            sub += tr(
                "    灰底为 24 周转药后随访。",
                "    Shading marks follow-up after the week 24 switch.",
            )
        header(fig, title, sub, pairs[0][1:], normal)
        for i, (t, arm, ctrl) in enumerate(pairs):
            case = cases[t]
            weeks = case.weeks
            n = len(weeks)
            for j, metric in enumerate(measures):
                ax = grid[i, j]
                decorate(ax)
                if case.phase is not None:
                    wk = weeks.index(case.phase)
                    ax.axvspan(wk, n - 0.75, color="#F0F4F7", zorder=-3)
                    ax.axvline(wk, color="#9CB4C7", linestyle=":", lw=1)
                part = metrics[(metrics.Study == t) & (metrics.Metric == metric)]
                if i == 0:
                    ax.set_title(
                        labels[metric]
                        + (
                            "  (nats)"
                            if (raw or mode == "B") and metric not in ("NMD", "Energy")
                            else ""
                        ),
                        loc="left",
                        fontsize=13,
                        pad=9,
                        color=INK,
                        weight="bold",
                    )
                if j == 0:
                    a = study_title(t)
                    ax.text(
                        -0.165,
                        0.5,
                        a,
                        rotation=90,
                        va="center",
                        ha="center",
                        transform=ax.transAxes,
                        weight="bold",
                        color=INK,
                        fontsize=max(6, min(12, 130 / max(len(a), 1))),
                    )
                if (
                    raw
                    and metric not in ("NMD", "Energy")
                    and np.isfinite(part.NormalEntropy.iloc[0])
                ):
                    ax.axhline(part.NormalEntropy.iloc[0], ls=":", lw=1.8, color=TEAL)
                for grp, (c, m, l) in zip((arm, ctrl) if ctrl is not None else (arm,), STYLES):
                    d = part[part.Group == grp]
                    field = "Value" if raw else ("Display" if mode == "A" else "Change")
                    ax.plot(
                        range(n),
                        d[field],
                        color=c,
                        marker=m,
                        ls=l,
                        lw=2,
                        ms=6,
                        mec="white",
                        mew=0.7,
                    )
                idx = list(range(0, n, math.ceil(n / 12)))
                if n - 1 not in idx:
                    idx.append(n - 1)
                tick = [visit_label(weeks[k]) for k in idx]
                ax.set_xticks(
                    idx, tick, rotation=30 if len(idx) > 9 or max(map(len, tick)) > 6 else 0
                )
                ax.set_xlim(-0.3, n - 0.7)
                if not raw and mode == "A":
                    ax.set_ylim(-8, 120)
                    ax.set_yticks([0, 25, 50, 75, 100])
                else:
                    ax.margins(y=0.28)
                    if not raw:
                        ax.axhline(0, ls=":", color=MUTED, lw=0.8)
                if metric in PRIMARY and nperm:
                    for k, w in enumerate(weeks):
                        star = lookup.get((t, arm, w, metric, "raw" if raw else "change"), "—")
                        if star.startswith("*") or "†" in star:
                            ax.text(
                                k,
                                0.93,
                                star,
                                color=TEAL,
                                weight="bold",
                                ha="center",
                                va="center",
                                transform=ax.get_xaxis_transform(),
                            )
                if not np.any(np.isfinite(part[field])):
                    ax.text(
                        0.5, 0.5, tr("无法估计", "Unavailable"), ha="center", transform=ax.transAxes
                    )
        caption = (
            tr("当次组间比较", "Between-group differences")
            if raw
            else tr("相对基线变化的组间比较", "Between-group differences in changes")
        )
        if pairs[0][2] is None:
            caption = tr("单组描述性结果", "Single group")
            caption_foot = ""
        else:
            caption_foot = foot
        if measures != PRIMARY:
            caption += tr(
                "    Rényi 与高斯熵仅作描述。", "    Rényi and Gaussian estimates are descriptive."
            )
        text(fig, 0.042, 0.048, caption + "    " + caption_foot, 9.5)
        save(
            fig,
            title
            + " · "
            + ", ".join(study_title(t) for t, _, _ in pairs)
            + " · "
            + " / ".join(x for x in pairs[0][1:] if x is not None),
            name,
        )

    def joint(t, arm, ctrl, xmetric, individual, weeks, filename, page):
        case = cases[t]
        data = groups[groups.Study == t]
        dots = points[points.Study == t]
        title = (
            study_title(t)
            + "   /   "
            + labels[xmetric]
            + " × "
            + labels["NMD"]
            + "   /   "
            + (
                tr("样本与组估计", "Samples and groups")
                if individual
                else tr("组轨迹", "Group trajectory")
            )
            + page
        )
        fig, axes = plt.subplots(
            2,
            len(weeks),
            figsize=(max(13, 2.08 * len(weeks)), 8.4),
            sharex="row",
            sharey="row",
            squeeze=False,
        )
        fig.subplots_adjust(
            left=0.092, right=0.98, bottom=0.185, top=0.75, wspace=0.15, hspace=1.07
        )
        sub = (
            tr("横轴为", "X = ")
            + labels[xmetric]
            + tr("，纵轴为马氏距离。", " and Y = Mahalanobis distance. ")
        )
        if individual:
            sub += tr("小点为同次访视的个体距离与", "Small points pair NMD with ") + (
                tr("样本信息分数。", "information scores.")
                if xmetric == "Shannon"
                else tr("能量距离贡献分数。", "energy contributions.")
            )
        if case.phase == 24:
            sub += tr(
                "    灰底为 24 周转药后随访。",
                "    Shading marks follow-up after the week 24 switch.",
            )
        header(fig, title, sub, [arm, ctrl])
        for i, contrast in enumerate(("change", "raw")):
            field = ("Display" if mode == "A" else "Change") if i == 0 else ""
            top = axes[i, 0].get_position().y1
            caption = (
                aligned + tr("  ·  相对基线变化的组间比较", "  ·  Differences in changes")
                if i == 0
                else tr("当次原值  ·  当次组间比较", "Original estimates  ·  Visit differences")
            )
            if ctrl is None:
                caption = aligned if i == 0 else tr("当次原值", "Estimates")
            text(fig, 0.042, top + 0.064, caption, 12, True, INK)
            for k, w in enumerate(weeks):
                ax = axes[i, k]
                decorate(ax)
                ax.grid(axis="x", color="#E9EFF3", linewidth=0.6)
                ax.xaxis.set_major_locator(MaxNLocator(nbins=3))
                if case.phase is not None and weeks.index(w) > weeks.index(case.phase):
                    ax.set_facecolor("#F1F5F8")
                ax.set_title(visit_label(w), fontsize=11, pad=6, color=INK, weight="bold")
                g = (
                    data[data.Week == w]
                    .set_index("Group")
                    .loc[[arm, ctrl] if ctrl is not None else [arm]]
                )
                x = g[xmetric + field]
                y = g["NMD" + field]
                ax.plot(x.to_numpy(), y.to_numpy(), color="#9BB1C0", lw=1.3, zorder=3)
                for j, (a, (c, m, _)) in enumerate(
                    zip((arm, ctrl) if ctrl is not None else (arm,), STYLES)
                ):
                    if individual:
                        pts = dots[(dots.Week == w) & (dots.Group == a)]
                        ax.scatter(
                            pts[xmetric + (field or "Score")],
                            pts["NMD" + (field or "Score")],
                            s=7,
                            marker=m,
                            color=c,
                            alpha=0.22,
                            edgecolors="none",
                            rasterized=True,
                        )
                    ax.plot(
                        x.iloc[j],
                        y.iloc[j],
                        marker=m,
                        color=c,
                        markersize=11 if j == 0 else 6.5,
                        mec="white",
                        mew=0.9,
                        zorder=4 + j,
                    )
                ax.margins(0.14)
                if not individual and field == "Display":
                    ax.set(
                        xlim=(-10, 110),
                        ylim=(-10, 110),
                        xticks=(0, 50, 100),
                        yticks=(0, 25, 50, 75, 100),
                    )
                for u, metric in enumerate(("NMD", xmetric)):
                    sign = lookup.get((t, arm, w, metric, contrast), "—")
                    h = -0.22 - 0.125 * u
                    if k == 0:
                        ax.text(
                            -0.11,
                            h,
                            metric,
                            transform=ax.transAxes,
                            ha="right",
                            va="center",
                            weight="bold",
                            fontsize=9,
                            color=MUTED,
                        )
                    ax.text(
                        0.5,
                        h,
                        sign,
                        ha="center",
                        va="center",
                        transform=ax.transAxes,
                        fontsize=11,
                        color=TEAL if sign.startswith("*") else MUTED,
                        weight="bold" if sign.startswith("*") else "normal",
                    )
        text(
            fig,
            0.042,
            0.036,
            tr("单组描述性结果", "Single group")
            if ctrl is None
            else foot
            + "    "
            + tr(
                "横线表示未检验。两行标记分别对应纵轴和横轴。",
                "A dash indicates no test. Labels refer to Y and X separately.",
            ),
            9.5,
        )
        save(fig, title + " · " + arm + (" / " + ctrl if ctrl is not None else ""), filename)

    def overview(t, case, index, raw):
        n = len(case.arms)
        cols = 3 if max(map(len, case.arms)) > 15 else 5
        fig, axes = plt.subplots(1, 3, figsize=(16, 6.2 + 0.34 * math.ceil(n / cols)))
        fig.subplots_adjust(
            left=0.061,
            right=0.975,
            top=0.78,
            bottom=(1.15 + 0.34 * math.ceil(n / cols)) / fig.get_figheight(),
            wspace=0.22,
        )
        cap = tr("当次原值", "Estimates") if raw else aligned
        title = study_title(t) + "   /   " + tr("各组概览", "All groups") + "   /   " + cap
        text(fig, 0.042, 0.945, title, 18, True, INK)
        text(
            fig,
            0.042,
            0.879,
            tr("对照组为 ", "Control group · ")
            + case.arms[-1]
            + tr(
                "。各组与对照的检验见对应分图。",
                "  ·  Tests are shown on the corresponding comparison panels.",
            ),
        )
        field = "Value" if raw else ("Display" if mode == "A" else "Change")
        for ax, m in zip(axes, PRIMARY):
            decorate(ax)
            ax.set_title(labels[m], fontsize=13, weight="bold", color=INK, loc="left")
            for j, arm in enumerate(case.arms):
                part = metrics[
                    (metrics.Study == t) & (metrics.Group == arm) & (metrics.Metric == m)
                ]
                ctrl = j == n - 1
                ax.plot(
                    range(len(part)),
                    part[field],
                    color="#31485A" if ctrl else plt.cm.tab10(j % 10),
                    label=arm,
                    ls="--" if ctrl else "-",
                    marker="s" if ctrl else "o^DXP"[j % 5],
                    lw=2,
                    ms=5,
                    mec="white",
                    mew=0.7,
                )
            ids = list(range(0, len(case.weeks), max(1, math.ceil(len(case.weeks) / 10))))
            if ids[-1] != len(case.weeks) - 1:
                ids.append(len(case.weeks) - 1)
            ax.set_xticks(ids, [visit_label(case.weeks[j]) for j in ids], rotation=25)
            if field == "Display":
                ax.set_ylim(-6, 106)
            elif not raw:
                ax.axhline(0, ls=":", lw=0.7, color=MUTED)
        fig.legend(
            *axes[0].get_legend_handles_labels(),
            loc="lower center",
            ncol=cols,
            frameon=False,
            bbox_to_anchor=(0.5, 0.03),
        )
        save(fig, title, f"overview_{index}_{int(raw)}")

    pairs = [
        (t, arm, c.arms[-1] if len(c.arms) > 1 else None)
        for t, c in cases.items()
        for arm in (c.arms[:-1] or c.arms)
    ]
    pages = []
    for _, same in groupby(pairs, key=lambda x: x[1:]):
        same = list(same)
        pages.extend(same[n : n + 3] for n in range(0, len(same), 3))
    with PdfPages(out / "Figures.pdf") as pdf:
        for i, (t, c) in enumerate(cases.items(), 1):
            if len(c.arms) > 2:
                for raw in (False, True):
                    overview(t, c, i, raw)
        for i, rows in enumerate(pages):
            suffix = "" if len(pages) == 1 else f"_{i + 1}"
            for raw in (False, True):
                cap = tr("原值", "Estimates") if raw else aligned
                if len(pages) > 1:
                    cap += f"   {i + 1}/{len(pages)}"
                for measures, kind, desc in [
                    (PRIMARY, "clinical", tr("临床指标", "Clinical measures")),
                    (
                        ("Shannon", "Renyi2", "Gaussian"),
                        "entropy",
                        tr("三种熵", "Entropy measures"),
                    ),
                ]:
                    trend(
                        rows,
                        measures,
                        raw,
                        kind + "_" + str(int(raw)) + suffix,
                        desc + f"   /   {mode}   /   " + cap,
                    )
        for i, (t, arm, ctrl) in enumerate(pairs):
            progress(tr("绘制联合图  ", "Plotting  ") + study_title(t) + " · " + arm)
            prefix = t if cases[t].legacy else f"pair_{i + 1:03d}"
            visits = cases[t].weeks
            for xmetric in ("Shannon", "Energy"):
                for samples in (False, True):
                    for j in range(0, len(visits), 9):
                        page = (
                            f"  {j // 9 + 1}/{math.ceil(len(visits) / 9)}"
                            if len(visits) > 9
                            else ""
                        )
                        filename = (
                            prefix
                            + "_"
                            + xmetric
                            + ("_samples" if samples else "_groups")
                            + (f"_{j // 9 + 1}" if page else "")
                        )
                        joint(t, arm, ctrl, xmetric, samples, visits[j : j + 9], filename, page)
    nav = "".join(f'<a href="#{f}">{escape(title)}</a>' for title, f in entries)
    panels = "".join(
        f'<section id="{f}"><a href="figures/{f}.png"><img loading="lazy" src="figures/{f}.png" alt="{escape(title)}"></a></section>'
        for title, f in entries
    )
    html = (
        '<!doctype html><meta charset="utf-8"><title>BioEntropy</title><style>body{background:#edf3f7;margin:2%;font:16px "Microsoft YaHei",sans-serif;color:#18384f}a{display:inline-block;padding:8px;color:#146897;text-decoration:none}section{margin:20px 0;background:white}img{width:100%}</style><h2>BioEntropy   /   '
        + tr("临床联合分析", "Clinical joint analysis")
        + " · "
        + mode
        + '</h2><a href="Figures.pdf">PDF</a>'
        + f'<a href="{prism_filename(lang)}">{tr("GraphPad 绘图数据", "GraphPad plot data")}</a>'
        + nav
        + panels
    )
    (out / tr("查看结果.html", "Results.html")).write_text(html, "utf-8")
