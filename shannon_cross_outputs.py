from pathlib import Path
from html import escape
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from openpyxl.styles import Font, PatternFill


def notes(settings, english):
    if english:
        return [
            (
                "Contrast",
                "Comparator minus treatment Shannon entropy (nats). Positive values indicate lower entropy in the treatment arm. Each model retains its own panel, scale and bandwidth.",
            ),
            (
                "Inclusion",
                "The existing animal Shannon workflow selects the panel and scale from the complete experiment workbook. Complete panel records with finite NMD are shared; groups need at least two common records. All groups contribute to the fixed bandwidth sample count. The two selected arms enter the contrast.",
            ),
            (
                "Intervals",
                f"Exploratory percentile 95% intervals from {settings.bootstrap:,} within-arm whole-animal bootstrap draws; bandwidth, panel, scale, reference and inclusion are fixed. Coverage has not been validated. Intervals are not used to calculate the joint P value.",
            ),
            (
                "Per-model P",
                f"Two-sided whole-animal label permutation ({settings.permutations:,} draws), with Holm correction across the included model comparisons. Every allocation recomputes both group Shannon estimates.",
            ),
            (
                "Overall test",
                "Equal model weights. Rank-normal scores of each model's signed entropy differences are summed and divided by sqrt(k). The observed allocation is included in the ranks. The two-sided P value is calibrated against joint permutations, with the plus-one correction.",
            ),
            (
                "Assumptions",
                "The exploratory joint test assumes exchangeable group labels within each model and independent models. Panel, scale and bandwidth are fixed before resampling. A pooled entropy effect size is not estimated; entropy differences are interpreted within each model.",
            ),
            (
                "Sensitivity",
                "Drop each model and repeat the same joint combination using the retained permutation scores. These P values are sensitivity results, without additional multiplicity correction. Overall significance does not establish significance in every model.",
            ),
            (
                "Numerical checks",
                "Point estimates use the production Shannon integrator. Resampling uses deterministic Sobol integration; a fixed subset is recomputed at higher resolution. Numeric checks and Monte Carlo P intervals are exported separately.",
            ),
            (
                "Excel",
                "Model contrasts: DeltaH, CI_low, CI_high and P_Holm. Joint tests: P_joint_two_sided. Inclusion, panels, bootstrap draws and numerical checks provide calculation details. All numeric cells retain full precision.",
            ),
        ]
    return [
        (
            "熵差方向",
            "比较组减治疗组的Shannon熵，单位nats；正值表示治疗组熵较低。每个模型保留自身的指标、尺度和带宽。",
        ),
        (
            "个体纳入",
            "沿用动物Shannon主分析：由完整实验工作簿确定指标和尺度，保留熵面板完整且NMD有效的共同个体，每组至少两只。全部组的共同个体数用于固定带宽；选定的两个组进入熵差比较。",
        ),
        (
            "探索性区间",
            f"组内按整只动物有放回重抽样{settings.bootstrap:,}次，计算百分位95%区间。指标、尺度、带宽、正常参照和纳入条件固定；覆盖率尚未验证。区间不参与总体P值计算。",
        ),
        (
            "各模型P值",
            f"在模型内部打乱整只动物的组标签{settings.permutations:,}次，每次重新计算两组Shannon熵。采用双侧检验，对本次各模型比较进行Holm校正。",
        ),
        (
            "总体检验",
            "各模型等权。对各模型带方向的熵差进行秩正态转换，再求和并除以模型数的平方根。原始分组参与排序；总体双侧P值由联合置换分布计算，并采用加一修正。",
        ),
        (
            "适用条件",
            "探索性总体检验要求各模型内部组标签可交换、模型之间相互独立；重抽样前固定指标、尺度和带宽。熵差大小在模型内解释；总体汇总的是方向性检验证据。",
        ),
        (
            "删除模型检查",
            "逐一去掉一个模型，保留其他模型的置换分数，重复同一总体检验。此项作为敏感性分析，P值未另行多重校正。总体显著不表示每个模型分别显著。",
        ),
        (
            "数值核查",
            "点估计使用主分析Shannon积分函数。重抽样使用固定Sobol数值积分，并在预定子集上提高积分精度核查；另导出P值蒙特卡洛误差区间。",
        ),
        (
            "Excel取数",
            "各模型熵差表：DeltaH为熵差，CI_low/CI_high为探索性区间，P_Holm为校正P值；总体检验表：P_joint_two_sided为总体双侧P值。共同个体清单、尺度、重抽样值和数值核查分别列出，数值保留完整精度。",
        ),
    ]


def plot_results(out, models, joint, settings, en):
    with plt.rc_context():
        _plot_results(out, models, joint, settings, en)


def _plot_results(out, models, joint, settings, en):
    font_path = Path("C:/Windows/Fonts/msyh.ttc")
    font = FontProperties(fname=str(font_path)) if font_path.exists() else FontProperties()
    plt.rcParams.update(
        {"font.family": font.get_name(), "axes.unicode_minus": False, "font.size": 11}
    )
    k = len(models)
    fig = plt.figure(figsize=(17, max(9, 5.5 + 0.8 * k)), facecolor="white")
    ax = fig.add_axes([0.13, 0.34, 0.34, 0.41])
    bx = fig.add_axes([0.71, 0.34, 0.24, 0.41])
    ink, blue, pale = "#203044", "#335f83", "#96adc1"
    title = (
        "Shannon entropy contrasts and cross-model sensitivity"
        if en
        else "Shannon熵组间比较及跨模型稳健性分析"
    )
    fig.text(0.035, 0.94, title, fontsize=22, color=ink, weight="bold")
    fig.text(
        0.035,
        0.885,
        "Existing panels, scales and common records; selected comparator minus treatment"
        if en
        else "保留主分析的指标、尺度与共同个体；熵差方向：选定比较组 − 治疗组",
        color="#5e6f80",
        fontsize=12,
    )
    fig.text(
        0.035,
        0.8,
        "A  Model-specific entropy contrasts" if en else "A  各模型的熵差",
        fontsize=18,
        weight="bold",
        color=ink,
    )
    fig.text(
        0.62,
        0.8,
        "B  Joint test and model deletion" if en else "B  总体检验与删除模型检查",
        fontsize=18,
        weight="bold",
        color=ink,
    )
    lo = min(0.0, float(models.CI_low.min()))
    hi = max(0.0, float(models.CI_high.max()))
    span = max(hi - lo, 0.05)
    ax.set_xlim(lo - 0.12 * span, hi + 0.15 * span)
    ys = np.arange(k)[::-1]
    for y, row in zip(ys, models.to_dict("records")):
        ax.plot([row["CI_low"], row["CI_high"]], [y, y], color=pale, linestyle="--", lw=2)
        ax.plot([row["CI_low"], row["CI_high"]], [y, y], "|", color=pale, ms=12)
        ax.scatter(row["DeltaH"], y, s=90, color=blue, zorder=3)
        ax.annotate(
            f"{row['DeltaH']:+.3f}",
            (row["DeltaH"], y),
            xytext=(0, 15),
            textcoords="offset points",
            ha="center",
            color=blue,
            weight="bold",
        )
        ax.text(
            1.06,
            y,
            f"{row['P_Holm']:.5f}",
            transform=ax.get_yaxis_transform(),
            va="center",
            color=ink,
        )
    ax.text(1.03, 1.06, "Holm P" if en else "校正P值", transform=ax.transAxes, color="#5e6f80")
    labels = [
        f"{r.Model}\n{r.Comparator} − {r.Treatment}\n{r.N_comparator} / {r.N_treatment}"
        for r in models.itertuples()
    ]
    ax.set_yticks(ys, labels, fontsize=10)
    ax.set_ylim(-0.5, k - 0.3)
    ax.axvline(0, color="#5e6f80", ls="--", lw=1)
    ax.set_xlabel("Shannon entropy difference (nats)" if en else "Shannon熵差（nats）", labelpad=12)
    by = np.arange(len(joint))[::-1]
    for y, row in zip(by, joint.to_dict("records")):
        primary = row["Analysis"] == "All"
        color = blue if primary else pale
        bx.scatter(
            row["P_joint_two_sided"],
            y,
            s=90 if primary else 65,
            color=color,
            edgecolor="#5e6f80",
            zorder=3,
        )
        bx.annotate(
            f"{row['P_joint_two_sided']:.5f}",
            (row["P_joint_two_sided"], y),
            xytext=(0, 14),
            textcoords="offset points",
            ha="center",
            color=blue if primary else "#5e6f80",
            weight="bold" if primary else "normal",
        )
    bx.set_xscale("log")
    bx.set_xlim(
        max(
            1 / (settings.permutations + 1) / 2,
            min(0.001, float(joint.P_joint_two_sided.min()) / 3),
        ),
        max(0.12, min(1.5, float(joint.P_joint_two_sided.max()) * 2)),
    )
    bx.axvline(0.05, color="#5e6f80", ls="--", lw=1)
    bx.text(0.05, len(joint) - 0.25, "P = 0.05", ha="center", fontsize=10, color="#5e6f80")
    jl = [
        ("All models" if en else "全部模型") if s == "All" else s if en else "去掉" + s[5:]
        for s in joint.Analysis
    ]
    bx.set_yticks(by, jl, fontsize=10)
    bx.set_ylim(-0.5, len(joint) - 0.15)
    bx.set_xlabel(
        "Two-sided joint permutation P (log scale)" if en else "双侧联合置换P值（对数刻度）",
        labelpad=12,
    )
    for a in [ax, bx]:
        a.grid(axis="x", alpha=0.16)
        a.set_axisbelow(True)
        for side in ["top", "right", "left"]:
            a.spines[side].set_visible(False)
        a.tick_params(axis="y", length=0)
    if en:
        lines = [
            f"Dashed intervals: exploratory bootstrap 95% intervals ({settings.bootstrap:,} whole-animal resamples); coverage has not been validated.",
            f"Overall test: equal weights, directional rank-normal scores; {settings.permutations:,} joint permutations. Intervals do not enter this test.",
            "Deletion results are sensitivity analyses. Overall significance does not imply significance in each model.",
            "Model-specific panels differ; interpret entropy contrast magnitude within each model. Counts are comparator / treatment.",
            "Exploratory inference assumes exchangeable labels within each model and independent models.",
        ]
    else:
        lines = [
            f"虚线区间：探索性Bootstrap 95%区间（{settings.bootstrap:,}次整只动物重抽样）；覆盖率尚未验证。",
            f"总体检验：等权、保留方向的秩正态联合置换，{settings.permutations:,}次；上述区间不参与总体P值计算。",
            "删除模型为敏感性分析；总体显著不代表每个模型分别显著。",
            "各模型指标面板不同，熵差大小用于模型内解释。个体数量顺序：比较组 / 治疗组。",
            "探索性推断要求模型内组标签可交换，且模型相互独立。",
        ]
    for i, line in enumerate(lines):
        fig.text(0.13, 0.24 - i * 0.038, line, fontsize=10, color="#5e6f80")
    for extension in ["png", "pdf"]:
        fig.savefig(out / ("Shannon_cross_model." + extension), dpi=180)
    plt.close(fig)


def export_results(out, models, joint, records, panels, numeric, boot, settings, en):
    from animal_cohort import cohort_counts

    counts = cohort_counts(records)
    counts.to_csv(out / "sample_counts.csv", index=False, encoding="utf-8-sig")
    text = notes(settings, en)
    sheets = [
        ("Model contrasts" if en else "各模型熵差", models),
        ("Joint tests" if en else "总体与删除模型检验", joint),
        ("Included records" if en else "个体纳入清单", records),
        ("Sample counts" if en else "个体纳入数量", counts),
        ("Panel and scale" if en else "指标及尺度", panels),
        ("Numerical checks" if en else "数值积分核查", numeric),
        ("Bootstrap draws" if en else "重抽样熵差", boot),
        ("Notes" if en else "说明", pd.DataFrame(text, columns=["Item", "Description"])),
    ]
    with pd.ExcelWriter(out / "Shannon_cross_model.xlsx", engine="openpyxl") as writer:
        for name, frame in sheets:
            frame.to_excel(writer, sheet_name=name, index=False)
            ws = writer.sheets[name]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="335F83")
            for col in ws.columns:
                letter = col[0].column_letter
                ws.column_dimensions[letter].width = min(
                    65, max(16, max(len(str(c.value or "")) for c in list(col)[:100]) + 2)
                )
                for cell in col[1:]:
                    if isinstance(cell.value, float):
                        cell.number_format = "0.000000"
                    elif isinstance(cell.value, str):
                        cell.data_type = "s"
    for name, frame in [
        ("model_results", models),
        ("joint_tests", joint),
        ("included_records", records),
        ("panel_scale", panels),
        ("numerical_checks", numeric),
    ]:
        frame.to_csv(out / (name + ".csv"), index=False, encoding="utf-8-sig")
    plot_results(out, models, joint, settings, en)
    title = "Shannon cross-model comparison" if en else "Shannon跨模型比较"
    (out / "methods.txt").write_text("\n\n".join(a + "\n" + b for a, b in text), "utf-8")
    html = (
        '<!doctype html><html><meta charset="utf-8"><title>'
        + title
        + '</title><body style="font-family:Arial,Microsoft YaHei;max-width:1400px;margin:30px auto"><h1>'
        + title
        + '</h1><p><a href="Shannon_cross_model.xlsx">Excel</a> · <a href="Shannon_cross_model.pdf">PDF</a> · <a href="analysis_config.json">'
        + ("Settings" if en else "计算设置")
        + '</a></p><img style="width:100%" src="Shannon_cross_model.png">'
    )
    html += (
        "".join("<h3>" + escape(a) + "</h3><p>" + escape(b) + "</p>" for a, b in text)
        + "</body></html>"
    )
    (out / "查看结果.html").write_text(html, "utf-8")
