import json
import math

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, NamedStyle, PatternFill
from openpyxl.utils import get_column_letter

from joint_statistics import EXTRA, PRIMARY
from joint_visits import study_title

ZH = {
    "Study": "数据库",
    "Control": "对照组",
    "Mode": "计算模式",
    "Origin": "校准来源",
    "SourceStudy": "校准库",
    "Signature": "统一参数校验码",
    "ReferenceVisit": "基线访视",
    "VisitIndex": "访视顺序",
    "Trial": "来源试验",
    "baseline": "数据库基线",
    "normal": "共同 Normal",
    "Week": "访视",
    "Group": "初始分组",
    "ID": "编号",
    "USUBJID": "患者编号",
    "Side": "来源",
    "Issue": "核对结果",
    "Marker": "指标",
    "Expected": "计算核对值",
    "Decimals": "对数小数位",
    "Entropy": "熵",
    "Distance": "距离",
    "File": "文件",
    "Sheet": "工作表",
    "Records": "记录数",
    "Unit": "单位",
    "EntropyHeader": "熵列名",
    "DistanceHeader": "距离列名",
    "OK": "相符",
    "Rounded": "舍入后相符",
    "Missing": "两侧均缺失",
    "Failed": "不符项数",
    "Included": "共同纳入",
    "MissingMarkers": "未纳入原因或缺失指标",
    "Normal": "Normal",
    "Placebo": "原安慰剂组",
    "N": "纳入人数",
    "NMD": "马氏距离",
    "Energy": "能量距离",
    "Shannon": "Shannon熵",
    "Renyi2": "Rényi二阶熵",
    "Gaussian": "协方差高斯熵",
    "NumericSE": "Shannon积分标准误",
    "SelfFraction": "Rényi自配对占比",
    "Metric": "指标",
    "Contrast": "检验类型",
    "Difference": "组间差",
    "Observed": "置换所用观察差",
    "P": "未校正P",
    "Holm": "Holm校正P",
    "Tests": "校正项数",
    "Significance": "标记",
    "Permutations": "置换次数",
    "Nodes": "当次每核节点数",
    "Extreme": "极端次数",
    "MC_Low": "置换P区间下限",
    "MC_High": "置换P区间上限",
    "change": "相对基线变化之差",
    "raw": "当次组间差",
    "Baseline": "本组基线",
    "Change": "相对基线变化",
    "Display": "显示指数",
    "Value": "当次组估计",
    "NormalN": "Normal人数",
    "NormalEntropy": "Normal组熵",
    "SignedGap": "组熵减Normal熵",
    "AbsoluteGap": "熵绝对差",
    "GapChange": "熵绝对差相对基线变化",
    "GroupN": "当次人数",
    "Available": "该列校准有效数",
    "Center": "熵校准均值",
    "SD": "熵校准标准差",
    "Bandwidth": "固定带宽",
    "NormalMean": "距离Normal均值",
    "NormalSD": "距离Normal标准差",
    "Shrinkage": "协方差收缩系数",
    "Complete": "熵校准完整人数",
    "Section": "项目",
    "Details": "说明",
    "Cohort": "共同纳入",
    "Variable": "方法",
    "Min": "变化最小值",
    "Max": "变化最大值",
    "Overall": "总计",
    "VisitRecords": "当次记录数",
    "Excluded": "当次排除",
    "Absent": "无访视记录",
    "ID missing at baseline or group changed": "缺基线或跨周分组不一致",
    "One value missing": "单侧缺值",
    "Record missing": "单侧缺记录",
    "Group mismatch": "分组不一致",
    "Log mismatch": "对数值不符",
    "Value mismatch": "同尺度数值不符",
    "Log input must be positive": "取对数的原值必须大于0",
    "No visit in either table": "两侧均无该次访视",
    "Raw value required for different log bases": "两侧底数不同，需提供原始值核对",
    "Raw value outside valid range": "原始值超出有效范围",
    "Marker mismatch": "指标列不一致",
    "Input scale mismatch": "输入尺度不一致",
    "Unit mismatch": "单位不一致",
    "EntropyScale": "熵输入尺度",
    "DistanceScale": "距离输入尺度",
}
for side in ["Entropy", "Distance"]:
    for col, label in [("Row", "行号"), ("Cell", "位置"), ("File", "文件"), ("Value", "输入值")]:
        ZH[side + col] = ZH[side] + label
for m in PRIMARY:
    for col, label in [
        ("Change", "相对基线变化"),
        ("Score", "样本分数"),
        ("Display", "显示指数"),
        ("ChangeP", "变化校正P"),
        ("RawP", "当次校正P"),
    ]:
        ZH[m + col] = ZH[m] + label
ZH.update(
    RawP="当次 Holm 校正P",
    ChangeP="变化 Holm 校正P",
    Check="核对方式",
    Decision="处理",
    Outcome="核查状态",
    LogPairs="原值与对数相符数",
    SameScalePairs="同尺度相符数",
    Block="停止计算",
    Accept="按输入值计算",
    Pass="通过",
    Stop="停止",
    Total="核对数",
)
ZH["Visit file missing"] = "缺少访视表"
ZH.update(NMDScore="个体马氏距离", EnergyScore="能量距离贡献分数", ShannonScore="Shannon信息分数")


ZH.update(
    ShannonCheck="Shannon复核值",
    Analysis="分析类型",
    ReferenceVisit="参照周",
    ArmN="本组人数",
    ControlN="对照人数",
    ArmValue="本组估计",
    ControlValue="对照估计",
    ArmBase="本组基线",
    ControlBase="对照基线",
    BaseN1="本组基线人数",
    BaseN2="对照基线人数",
    CheckDifference="复核差值",
    CheckP="复核原始P",
    CheckHolm="复核Holm P",
    ReviewNodes="复核积分点",
    Threshold="校正后跨阈值",
    RawFlag="原始P跨阈值",
    EarlyHolm="前期Holm P",
    EarlyReviewHolm="前期复核Holm P",
    EarlyFlag="前期跨阈值",
    EarlyTests="前期校正项数",
    Plan="置换方案",
    Actual="实际占比",
    BaselineShare="基线权重",
    LabelHash="分组序列摘要",
    FollowupN="随访人数",
    PairedN="配对人数",
    FollowupValue="随访组值",
    ReferenceValue="参照周组值",
    within="组内配对",
    Tests="校正项数",
    Primary="主要组间",
    Full="全周期",
    Extension="延长期组内",
    Weighted="加权",
    Fixed="全程固定",
    Paired="配对",
    Visit="当周原值",
)


def label(value, lang):
    if lang == "en":
        if isinstance(value, str) and value.endswith(("RawP", "ChangeP")):
            return (
                value.replace("RawP", " level Holm P").replace("ChangeP", " change Holm P").strip()
            )
        return value
    if isinstance(value, str) and value.startswith(("Distance: ", "Entropy: ")):
        side, reason = value.split(": ", 1)
        return ZH[side] + "侧" + ZH.get(reason, reason)
    return ZH.get(value, value)


def workbook(path, tables, lang):
    wb = Workbook(write_only=True)
    for style, fill, fg, bold in [
        ("header", "234664", "FFFFFF", True),
        ("a", "F0F6F9", "20364C", False),
        ("b", "FFFFFF", "20364C", False),
    ]:
        s = NamedStyle(
            name=style,
            font=Font(name="Microsoft YaHei", size=10, color=fg, bold=bold),
            fill=PatternFill("solid", fgColor=fill),
            alignment=Alignment(vertical="center"),
        )
        wb.add_named_style(s)
    for zh, en, data in tables:
        frame = data if isinstance(data, pd.DataFrame) else pd.DataFrame(data)
        ws = wb.create_sheet(zh if lang == "zh" else en)
        ws.freeze_panes = "C2"
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.sheet_properties.tabColor = "008B78" if len(wb.worksheets) < 5 else "54728C"
        fields = list(frame.columns)
        for j, key in enumerate(fields, 1):
            width = max(17, len(str(label(key, lang))) * (2 if lang == "zh" else 1.1) + 4)
            if key.endswith("File") or key in ["Details", "SHA256", "Signature"]:
                width = 86
            if key in ["Expected", "DistanceValue", "EntropyValue"]:
                width = 32
            if key in [
                "ID",
                "USUBJID",
                "Marker",
                "Issue",
                "DistanceHeader",
                "EntropyHeader",
                "MissingMarkers",
            ]:
                width = 42
            if key in [
                "Group",
                "Control",
                "SourceStudy",
                "Study",
                "Section",
                "Contrast",
                "Metric",
                "Variable",
                "EntropyCell",
                "DistanceCell",
            ]:
                width = 26
            ws.column_dimensions[get_column_letter(j)].width = width

        def cell(val, style, key):
            if pd.isna(val) or isinstance(val, float) and not math.isfinite(val):
                val = None
            if isinstance(val, str):
                if key == "Study":
                    val = study_title(val)
                if key in (
                    "Analysis",
                    "Origin",
                    "Variable",
                    "Contrast",
                    "Metric",
                    "Side",
                    "MissingMarkers",
                    "Issue",
                    "Decision",
                    "Outcome",
                    "Header",
                ):
                    val = label(val, lang)
            c = WriteOnlyCell(ws, value=val)
            if isinstance(val, str):
                c.data_type = "s"
            c.style = style
            if isinstance(val, float):
                c.number_format = (
                    "0.00000000"
                    if key not in ["Expected", "EntropyValue", "DistanceValue"]
                    else "0.###############"
                )
            if key == "Details":
                c.alignment = Alignment(wrap_text=True, vertical="center")
            return c

        ws.row_dimensions[1].height = 27
        ws.append([cell(k, "header", "Header") for k in fields])
        for i, rec in enumerate(frame.itertuples(index=False, name=None)):
            if "Details" in fields:
                ws.row_dimensions[i + 2].height = 55
            ws.append([cell(v, "a" if i % 2 == 0 else "b", key) for key, v in zip(fields, rec)])
        ws.auto_filter.ref = f"A1:{get_column_letter(len(fields))}{len(frame) + 1}"
    wb.save(path)


def audit_report(out, audit, lang):
    conflicts = pd.DataFrame(audit.issues)
    if not conflicts.empty:
        conflicts.insert(2, "Decision", np.where(conflicts.Issue == "Rounded", "Accept", "Block"))
    if conflicts.empty:
        conflicts = pd.DataFrame(
            columns=[
                "Study",
                "Week",
                "Issue",
                "ID",
                "Marker",
                "Expected",
                "EntropyFile",
                "EntropyRow",
                "DistanceFile",
                "DistanceRow",
            ]
        )
    tabs = [("差异明细", "Differences", conflicts)]
    for zh, en, rows in [
        ("逐列核对", "Column audit", audit.checks),
        ("输入来源", "Sources", audit.manifest),
    ]:
        if rows:
            tabs.append((zh, en, rows))
    overview = []
    for t in dict.fromkeys(x["Study"] for x in [*audit.checks, *audit.issues]):
        checked = [x for x in audit.checks if x["Study"] == t]
        issues = [x for x in audit.issues if x["Study"] == t and x["Issue"] != "Rounded"]
        same = sum(x["OK"] for x in checked if x["EntropyScale"] == x["DistanceScale"])
        logs = sum(x["OK"] for x in checked if x["EntropyScale"] != x["DistanceScale"])
        overview.append(
            dict(
                Study=t,
                Outcome="Stop" if issues else "Pass",
                SameScalePairs=same,
                LogPairs=logs,
                Rounded=sum(x["Rounded"] for x in checked),
                Missing=sum(x["Missing"] for x in checked),
                Failed=len(issues),
            )
        )
    if overview:
        tabs.insert(1 if audit.issues else 0, ("核查概览", "Summary", overview))
    workbook(out / ("输入核查.xlsx" if lang == "zh" else "Input audit.xlsx"), tabs, lang)


def summarize(result, audit):
    g, points, tests, refs = result
    g = g.reset_index(drop=True)
    stats = {
        (row.Study, row.Group, row.Metric, row.Contrast, row.Week): row.Holm
        for row in tests.itertuples()
    }
    arms = {t: list(dict.fromkeys(rows.Group)) for t, rows in g.groupby("Study", sort=False)}

    ref = refs.set_index("Study")
    r = pd.DataFrame(audit.roster)
    metrics = []
    bounds = {}
    groups = g.copy()
    groups["Control"] = g.Study.map({t: a[-1] if len(a) > 1 else "" for t, a in arms.items()})
    points = points.rename(columns={m: m + "Score" for m in PRIMARY})
    pi = points.set_index(["Study", "Group", "Week"]).index
    for m in (*PRIMARY, *EXTRA):
        b = g.groupby(["Study", "Group"], sort=False)[m].transform(lambda s: s.iloc[0])
        changes = g[m] - b
        bystudy = changes.groupby(g.Study, sort=False)
        lo = bystudy.transform("min")
        hi = bystudy.transform("max")
        for t, vals in bystudy:
            bounds.setdefault(t, {})[m] = (vals.min(), vals.max())
        span = (hi - lo).replace(0, np.nan)
        disp = (100 * (changes - lo) / span).where(hi.ne(lo), changes * 0 + 50)
        if m in PRIMARY:
            groups[m + "Display"] = disp
            pb = b.set_axis(g.set_index(["Study", "Group", "Week"]).index).loc[pi].to_numpy()
            point_change = points[m + "Score"].to_numpy() - pb
            low = points.Study.map({t: v[m][0] for t, v in bounds.items()})
            high = points.Study.map({t: v[m][1] for t, v in bounds.items()})
            points[m + "Display"] = (
                100 * (point_change - low) / (high - low).replace(0, np.nan)
            ).where(high.ne(low), 50.0)
            points[m + "Change"] = point_change
            groups[m + "Change"] = changes
        for i, row in g.iterrows():
            t = row.Study
            w = row.Week
            d = dict(
                Study=t,
                Week=w,
                Group=row.Group,
                N=int(row.N),
                Metric=m,
                Value=row[m],
                Control=arms[t][-1] if len(arms[t]) > 1 else "",
                Baseline=b[i],
                Change=changes[i],
                Display=disp[i],
            )
            if m in PRIMARY:
                for mode, kind in [("raw", "Raw"), ("change", "Change")]:
                    arm = arms[t][0] if len(arms[t]) == 2 else row.Group
                    p = stats.get((t, arm, m, mode, w), np.nan)
                    d[kind + "P"] = p
                    groups.loc[i, m + kind + "P"] = p
            if m in ("Shannon", *EXTRA):
                v = ref.loc[t, m]
                gap = row[m] - v
                d.update(
                    NormalN=int(ref.loc[t, "N"]),
                    NormalEntropy=v,
                    SignedGap=gap,
                    AbsoluteGap=abs(gap),
                    GapChange=abs(gap) - abs(b[i] - v),
                )
            metrics.append(d)
    counts = []
    for row in g.itertuples():
        rr = r[(r.Study == row.Study) & (r.Week == row.Week) & (r.Group == row.Group)]
        valid = points[
            (points.Study == row.Study) & (points.Week == row.Week) & (points.Group == row.Group)
        ]
        assert len(valid) == row.N == rr.Included.sum()
        assert set(zip(rr[rr.Included].Trial, rr[rr.Included].ID)) == set(
            zip(valid.Trial, valid.USUBJID)
        )
        present = rr.EntropyRow.notna().sum()
        counts.append(
            dict(
                Study=row.Study,
                Week=row.Week,
                Group=row.Group,
                VisitRecords=present,
                Cohort=row.N,
                Excluded=present - row.N,
                Absent=len(rr) - present,
            )
        )
    return groups, points, pd.DataFrame(metrics), pd.DataFrame(counts), bounds


def write_results(out, cases, audit, scales, result, summary, lang):
    zh = lang == "zh"
    groups, points, metrics, counts, bounds = summary
    _, _, tests, refs = result
    params = []
    profile_scale = next(iter(scales.values()))
    mode = profile_scale["mode"]
    for name, c in cases.items():
        scale = scales[name]
        for j, f in enumerate(c.features):
            params.append(
                dict(
                    Study=name,
                    Marker=f,
                    Unit=c.units[f],
                    EntropyScale=c.scales[0][f],
                    DistanceScale=c.scales[1][f],
                    Center=scale["center"][j],
                    SD=scale["sd"][j],
                    Available=scale["valid"][j],
                    BaselineAvailable=int(np.isfinite(c.x[:, 0, j]).sum()),
                    AvailableMean=np.nanmean(c.x[:, 0, j]),
                    AvailableSD=np.nanstd(c.x[:, 0, j], ddof=1),
                    ExcludedMarkers=", ".join(k for k in c.all_features if k not in c.features),
                    TransitionVisit=c.phase,
                    Complete=scale["complete"],
                    Bandwidth=scale["h"],
                    NormalMean=c.mu[j],
                    NormalSD=c.sd[j],
                    Shrinkage=c.shrink,
                    Mode=mode,
                    Origin=scale["origin"],
                    SourceStudy=study_title(scale["source"]),
                    Signature=scale["signature"],
                    ReferenceVisit=c.weeks[0],
                    Control=c.arms[-1] if len(c.arms) > 1 else "",
                )
            )
    perm = 0 if tests.empty else int(tests.Permutations.max())
    notes = [
        (
            "输入与核对",
            "Inputs",
            f"临床联合分析。按试验、受试者编号、访视及分组核对患者，按编号核对健康人。使用各工作簿实际数值。舍入后相符 {audit.rounded} 项，详见输入核查。",
            f"Patients matched by trial, USUBJID, visit and group. Reference records matched by ID. Values used as supplied. Rounded matches: {audit.rounded}. See the audit.",
        ),
        (
            "共同纳入",
            "Eligibility",
            "每次访视两侧指标完整且马氏距离有效的记录用于三项结果。缺失影响本次访视。Normal 采用双方完整记录。",
            "All three measures use the same complete records with valid NMD per visit. Normal uses complete records shared by both files.",
        ),
        (
            "距离",
            "Distances",
            "距离侧 Normal 的均值和样本标准差用于标准化。采用 Ledoit–Wolf 收缩协方差计算马氏距离，取个体距离的均值。能量距离的组内项排除自身配对。",
            "NMD averages individual distances using a Ledoit–Wolf covariance. Energy distance excludes self pairs. Both use the distance reference for scaling.",
        ),
        (
            "熵",
            "Entropy",
            "A 按各库基线合并组别校准。B 按共同 Normal 或指定库基线校准。校准列均值、样本标准差和完整人数确定的带宽固定用于各组、全部访视及 Normal。熵单位 nats。详见计算参数。",
            "A uses each study baseline across groups. B uses common Normal or a selected baseline. Column means, sample SDs and bandwidth based on complete calibration count are fixed for groups, visits and Normal. Units: nats.",
        ),
        (
            "健康参照",
            "Normal",
            "Normal 熵为描述性参照。差值为组熵减健康组熵。绝对差变化为当次绝对差减基线绝对差。组规模会影响熵估计。",
            "Normal entropy is descriptive. Gap = group entropy minus reference entropy. Change in absolute gap uses the group baseline. Entropy estimates depend on sample size.",
        ),
        (
            "检验",
            "Tests",
            f"各组减指定对照组，各试验内按整名患者置换（{perm:,} 次）。当周值与基线变化分别做双侧探索性检验，按库和分析类型对各组比较、访视和三项指标统一做 Holm 校正。分期后只展示变化趋势。延长期组内配对检验与全周期核查另表列出。",
            f"Two-sided exploratory within-trial trajectory permutations ({perm:,}). Holm across visits, arms and measures per study, separately for levels and changes. Post-transition trends shown descriptively. Paired extension tests and full-period checks are separate.",
        ),
        (
            "积分",
            "Integration",
            "每个样本核使用 1,024 个 Sobol 点，复核使用 2,048 点。真实与置换分组共用相同规则。† 表示校正 P 值跨越标注阈值。",
            "1,024 Sobol points per kernel, checked at 2,048 using identical allocations. A dagger marks an adjusted P threshold crossing.",
        ),
        (
            "散点与指数",
            "Points",
            "Shannon 散点为样本信息分数。能量距离散点为样本贡献分数。指数按各库内组变化极差换算，各组减自身基线。散点可超出 0–100。B 模式对齐图直接显示变化量。跨库比较请使用原值或变化量。",
            "Points show individual NMD, Shannon information and energy contributions. Indices use within-study changes. Points can exceed 0–100. Mode B aligned plots use changes. Use values or changes across studies.",
        ),
        (
            "补充熵",
            "Additional entropy",
            "Rényi 二阶熵含自配对，高斯熵来自样本协方差。样本量不足或矩阵奇异时高斯熵留空。两项仅提供描述性估计。",
            "Rényi order 2 includes self pairs. Gaussian entropy uses sample covariance and is blank for insufficient or singular data. Both are descriptive.",
        ),
    ]
    notes.append(
        (
            "复核",
            "Review",
            "AvailableMean、AvailableSD 仅记录本库基线各列实测值的均值及标准差。跨 0.05 时按临界结果解读，核对两档精度的数值。",
            "AvailableMean and AvailableSD describe baseline observations by column. Treat crossings at 0.05 as borderline and review both resolutions.",
        )
    )
    notes.insert(
        0,
        (
            "分析模式",
            "Analysis mode",
            "A  每库使用本库基线共同个体校准。"
            if mode == "A"
            else "B  统一校准。"
            + (
                "共同 Normal。"
                if profile_scale["origin"] == "normal"
                else "校准库基线 " + study_title(profile_scale["source"]) + "。"
            )
            + "参数文件 BioEntropy_B.json。",
            "A · Eligible baseline participants in each study."
            if mode == "A"
            else "B · Common scale. "
            + (
                "Shared Normal."
                if profile_scale["origin"] == "normal"
                else "Baseline of " + study_title(profile_scale["source"]) + "."
            )
            + " Profile: BioEntropy_B.json.",
        ),
    )
    info = [dict(Section=a if zh else b, Details=c if zh else d) for a, b, c, d in notes]
    tabs = [
        ("组结果", "Group results", groups),
        ("逐周轨迹", "Trajectories", metrics),
        ("Normal组熵", "Normal entropy", refs),
        ("统计检验", "Comparisons", tests),
        ("纳入人数", "Counts", counts),
        ("共同样本清单", "Eligibility", audit.roster),
        ("样本散点", "Sample scores", points),
        ("计算参数", "Parameters", params),
        (
            "显示范围",
            "Index bounds",
            [
                dict(Study=t, Metric=k, Min=v[0], Max=v[1])
                for t, items in bounds.items()
                for k, v in items.items()
            ],
        ),
        ("方法", "Methods", info),
    ]
    if any(getattr(c, "internal", None) for c in cases.values()):
        groups["Energy_distance"] = groups.Energy
        tabs.append(("原值与显示值", "Levels and display", metrics))
    workbook(out / ("结果表.xlsx" if zh else "Results.xlsx"), tabs, lang)
    payload = dict(
        analysis="Clinical joint",
        version="V1.0",
        language=lang,
        studies=list(cases),
        permutations=perm,
        matched_rounding=audit.rounded,
        rows=len(points),
        scale_mode=mode,
        parameters={
            t: dict(
                variables=c.features,
                visits=list(c.weeks),
                transition=c.phase,
                internal_reference=getattr(c, "internal", None),
                arms=list(c.arms),
                control=c.arms[-1] if len(c.arms) > 1 else None,
                source=scales[t]["source"],
                origin=scales[t]["origin"],
                complete=scales[t]["complete"],
                bandwidth=scales[t]["h"],
                signature=scales[t]["signature"],
            )
            for t, c in cases.items()
        },
    )
    (out / "analysis.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf8")
