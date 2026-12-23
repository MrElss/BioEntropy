import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, NamedStyle, PatternFill
from openpyxl.utils import get_column_letter, quote_sheetname
from openpyxl.worksheet.hyperlink import Hyperlink

from joint_reports import label
from joint_statistics import EXTRA, PRIMARY
from joint_visits import study_title


@dataclass(frozen=True)
class Block:
    sheet: str
    cells: str


def filename(language):
    return "GraphPad绘图数据.xlsx" if language == "zh" else "GraphPad plot data.xlsx"


def _styles(book):
    for key, fill, ink, bold in (
        ("title", "173650", "FFFFFF", True),
        ("header", "305679", "FFFFFF", True),
        ("alt", "087B77", "FFFFFF", True),
        ("link", "E5F3F4", "005C78", True),
        ("number", "FFFFFF", "173650", False),
        ("band", "EEF4FA", "173650", False),
    ):
        style = NamedStyle(name=key)
        style.font = Font(
            name="Microsoft YaHei",
            size=10,
            bold=bold,
            color=ink,
            underline="single" if key == "link" else None,
        )
        style.fill = PatternFill("solid", fgColor=fill)
        style.alignment = Alignment(
            vertical="center", horizontal="center" if key == "link" else None
        )
        book.add_named_style(style)


def _sheet(book, title, widths, freeze, color="087B77"):
    stem = re.sub(r"[\\/*?:\[\]]", "_", title).strip("' ")[:31].rstrip("'")
    actual = stem
    taken = {s.casefold() for s in book.sheetnames}
    n = 1
    while actual.casefold() in taken:
        n += 1
        suffix = f" ({n})"
        actual = stem[: 31 - len(suffix)] + suffix
    ws = book.create_sheet(actual)
    ws.sheet_properties.tabColor = color
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = freeze
    ws.sheet_format.defaultRowHeight = 19
    for j, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = min(100, width)
    return ws


def _cell(ws, value, style):
    if isinstance(value, Block):
        c = WriteOnlyCell(ws, value=value.cells)
        c.hyperlink = Hyperlink(ref="A1", location=quote_sheetname(value.sheet) + "!" + value.cells)
        c.style = "link"
        return c
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        value = value.item()
    c = WriteOnlyCell(ws, value=value)
    if isinstance(value, str):
        c.data_type = "s"
    c.style = style
    return c


def _row(ws, values, style):
    ws.append([_cell(ws, v, style) for v in values])


def _detail(book, name, frame, lang, position):
    keys = list(frame.columns)
    headers = [position if k == "RowInArm" else label(k, lang) for k in keys]
    widths = [max(22, sum(1 if c.isascii() else 2 for c in v) + 5) for v in headers]
    for k in ("Study", "Group", "Control"):
        if k in keys:
            widths[keys.index(k)] = max(
                24, max((len(str(v)) * 2 + 3 for v in frame[k].unique()), default=0)
            )
    ws = _sheet(book, name, widths, "D2", "305679")
    _row(ws, headers, "header")
    last, band = None, False
    for row in frame.itertuples(index=False, name=None):
        pair = row[0], row[2]
        if pair != last:
            band = not band
            last = pair
        _row(ws, row, "band" if band else "number")
    ws.auto_filter.ref = f"A1:{get_column_letter(len(keys))}{len(frame) + 1}"


def _ordered(cases, summary):
    groups, points, metrics = summary[:3]
    keys = [(t, a, w) for t, c in cases.items() for a in c.arms for w in c.weeks]
    order = {k: i for i, k in enumerate(keys)}

    def ordered(frame, extra):
        ranks = [order[k] for k in zip(frame.Study, frame.Group, frame.Week)]
        return (
            frame.assign(_rank=ranks)
            .sort_values(["_rank", *extra], kind="stable")
            .drop(columns="_rank")
            .reset_index(drop=True)
        )

    g = ordered(groups, [])
    m = ordered(metrics, [])
    p = ordered(points, [])

    ids = pd.Series(list(zip(p.Trial, p.USUBJID)), index=p.index)
    p["RowInArm"] = (
        ids.groupby([p.Study, p.Group], sort=False)
        .transform(lambda seq: pd.factorize(seq, sort=False)[0] + 1)
        .astype(int)
    )
    p = ordered(p, ["RowInArm"])
    fields = ["Study", "Week", "Group", "RowInArm"]
    p = p[fields + [c for c in p if c not in fields and c not in ("Trial", "USUBJID")]]
    pkey = ["Study", "Group", "Week"]
    if (
        g.duplicated(pkey).any()
        or m.duplicated(pkey + ["Metric"]).any()
        or p.duplicated(pkey + ["RowInArm"]).any()
    ):
        raise ValueError("GraphPad · 重复的分组、访视或样本 / Duplicate groups, visits or records")
    size = p.groupby(pkey, sort=False).size()
    expected = g.set_index(pkey).N
    if (
        len(p) != expected.sum()
        or not expected.eq(size.reindex(expected.index, fill_value=0)).all()
    ):
        raise ValueError("GraphPad · 散点与组人数不符 / Group and point counts differ")
    return g, m, p


def _block(ws, start, title, headings, rows, count, split=0):
    last = get_column_letter(len(headings))
    cells = f"A{start + 2}:{last}{start + count + 1}"
    ws.merged_cells.add(f"A{start}:{last}{start}")
    ws.row_dimensions[start].height = 26
    _row(ws, [f"{title}    ·    {cells}"], "title")
    ws.append(
        [
            _cell(ws, h, "alt" if split and j // split % 2 else "header")
            for j, h in enumerate(headings)
        ]
    )
    for i, row in enumerate(rows):
        _row(ws, row, "number" if i % 2 else "band")
    ws.append([])
    return Block(ws.title, cells), start + count + 3


def _plots(book, index, title, case, metrics, points, lang, tr):
    arms, visits = list(case.arms), list(case.weeks)
    w = max(26, max(len(str(a)) for a in arms) * 2 + 4)
    xy = _sheet(book, "XY " + title, [27] + [w] * len(arms), None)
    heads = [f"{a} · {v}" for a in arms for v in visits]
    dots = _sheet(
        book,
        tr("散点 ", "Points ") + title,
        [max(21, sum(1 if c.isascii() else 2 for c in v) + 5) for v in heads],
        None,
    )
    cells = metrics.set_index(["Metric", "Week", "Group"])
    vals = points.set_index(["RowInArm", "Group", "Week"])
    cols = pd.MultiIndex.from_product([arms, visits], names=["Group", "Week"])
    height = int(points.RowInArm.max())
    start = dot_start = 1
    aligned = "Display" if case.mode == "A" else "Change"
    caption = (
        tr("显示指数", "Display index")
        if case.mode == "A"
        else tr("相对基线变化", "Change from baseline")
    )
    for metric in (*PRIMARY, *EXTRA):
        name = label(metric, lang)
        entry = [title, name]
        ranges = []
        for field, desc in ((aligned, caption), ("Value", tr("原值", "Original"))):
            block = (
                cells[field]
                .xs(metric, level="Metric")
                .unstack("Group")
                .reindex(index=visits, columns=arms)
            )
            location, start = _block(
                xy,
                start,
                f"{title}   /   {name}   /   {desc}",
                [tr("访视", "Visit"), *arms],
                block.itertuples(index=True, name=None),
                len(visits),
            )
            entry.append(location)
            if metric in PRIMARY:
                suffix = "Score" if field == "Value" else field
                grid = (
                    vals[metric + suffix]
                    .unstack(["Group", "Week"])
                    .reindex(index=range(1, height + 1), columns=cols)
                )
                detail = (
                    label(metric + "Score", lang)
                    if lang == "zh"
                    else {
                        "NMD": "Individual NMD",
                        "Energy": "Energy contribution",
                        "Shannon": "Shannon information score",
                    }[metric]
                )
                location, dot_start = _block(
                    dots,
                    dot_start,
                    f"{title}   /   {detail}   /   {desc}",
                    heads,
                    grid.itertuples(index=False, name=None),
                    height,
                    len(visits),
                )
                ranges.append(location)
        _row(index, entry + ranges, "band" if metric in PRIMARY else "number")


def export(out, cases, summary, lang):
    def tr(zh, en):
        return zh if lang == "zh" else en

    g, m, p = _ordered(cases, summary)
    for df in (g, m, p):
        df["Study"] = df.Study.map(study_title)
    mode = next(iter(cases.values())).mode
    aligned = tr("显示指数", "Index") if mode == "A" else tr("基线变化", "Change")
    book = Workbook(write_only=True)
    _styles(book)
    idx = _sheet(book, tr("绘图索引", "Plot guide"), [21, 24, 22, 22, 24, 24], "A4")
    idx.merged_cells.add("A1:F1")
    idx.merged_cells.add("A2:F2")
    idx.row_dimensions[1].height = 30
    idx.row_dimensions[2].height = 24
    idx.row_dimensions[3].height = 24
    _row(
        idx,
        [
            tr("GraphPad Prism   /   临床绘图数据", "GraphPad Prism   /   Clinical plot data")
            + f"   ·   {mode}"
        ],
        "title",
    )
    _row(
        idx,
        [
            tr(
                "点击下方范围，按 Ctrl+C 复制选区，再粘贴到 Prism 表格的数据区。",
                "Click a range below, copy the selected values and paste into Prism.",
            )
        ],
        "number",
    )
    _row(
        idx,
        [
            tr("数据库", "Study"),
            tr("指标", "Measure"),
            f"XY · {aligned}",
            tr("XY · 原值", "XY · Original"),
            f"Column · {aligned}",
            tr("Column · 原值", "Column · Original"),
        ],
        "header",
    )
    position = tr("组内序号", "Row within group")
    _detail(book, tr("组结果", "Group results"), g, lang, position)
    _detail(
        book,
        tr("逐周轨迹", "Trajectories"),
        m.assign(Metric=m.Metric.map(lambda k: label(k, lang))),
        lang,
        position,
    )
    _detail(book, tr("患者散点", "Patient points"), p, lang, position)
    for t, case in cases.items():
        title = study_title(t)
        _plots(book, idx, title, case, m.loc[m.Study == title], p.loc[p.Study == title], lang, tr)
    idx.append([])
    for text in [
        tr(
            "折线图用 XY 表。第一列为访视，后面每组一列。文字访视可用作 Grouped 表的行标题。",
            "For XY, paste visit X and one Y per group. For named visits use Grouped row titles.",
        ),
        tr(
            "散点图用 Column 表。每组各次访视连续排列。组内同一行对应同一患者，缺访留空，组间行号互相独立。",
            "For Column, each group has a block of visits. Rows track patients within groups only. Missing visits stay blank.",
        ),
        tr(
            "散点依次为个体马氏距离、能量距离贡献分数和 Shannon 信息分数。组熵与能量距离请取 XY 表。",
            "Individual points are NMD, energy contributions and Shannon information scores. XY holds the group estimates.",
        ),
        tr(
            "散点变化以本组基线为参照。组内序号对应各组数据区内的行次。校正 P 值见组结果，患者编号见原结果表。",
            "Point changes use the group baseline. See Group results for adjusted P values and the main workbook for IDs.",
        ),
    ]:
        _row(idx, [text], "number")
    folder = Path(out)
    path = folder / filename(lang)
    with TemporaryDirectory(dir=folder) as tmp:
        temp = Path(tmp) / path.name
        book.save(temp)
        temp.replace(path)
    return path
