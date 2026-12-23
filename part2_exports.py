from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment

from table_exports import workbook


FILENAME = "Figure_Part2_pooled_G.xlsx"

POOLED_FIELDS = {
    "Model": ("模型", "Model"),
    "HTD_arm": ("治疗组（比较PM）", "Treatment (vs PM)"),
    "Pooled_G": ("Pooled G", "Pooled G"),
    "CI_low": ("探索性95%区间下限", "Exploratory 95% lower bound"),
    "CI_high": ("探索性95%区间上限", "Exploratory 95% upper bound"),
    "K": ("关键指标数", "Number of markers"),
    "N_HTD": ("HTD动物数", "HTD animals"),
    "N_PM": ("PM动物数", "PM animals"),
    "Bootstrap_total": ("重抽样总次数", "Bootstrap replicates"),
    "Bootstrap_valid": ("有效重抽样次数", "Valid replicates"),
    "Invalid_fraction": ("无效比例", "Invalid fraction"),
    "Seed": ("随机种子", "Random seed"),
    "Panel": ("纳入关键指标", "Included markers"),
    "Status": ("计算状态", "Status"),
    "Reason": ("计算说明或NA原因", "Calculation note or NA reason"),
}

ENDPOINT_FIELDS = {
    "Model": ("模型", "Model"),
    "Endpoint": ("关键指标", "Marker"),
    "g": ("Hedges g", "Hedges g"),
    "SE": ("标准误", "Standard error"),
    "CI_low": ("95%区间下限", "95% lower bound"),
    "CI_high": ("95%区间上限", "95% upper bound"),
    "N_HTD": ("HTD有效检测数", "HTD observations"),
    "N_PM": ("PM有效检测数", "PM observations"),
    "HTD_arm": ("治疗组", "Treatment"),
    "Inference": ("结果说明", "Inference"),
    "Direction_basis": ("方向依据", "Direction basis"),
}


def export_part2_values(target, tables, english=False):
    from within_model_pool import method_text

    language = int(english)

    def select(name, fields):
        frame = tables.get(name, pd.DataFrame()).reindex(columns=list(fields)).copy()
        frame.columns = [names[language] for names in fields.values()]
        return frame.astype(object).where(frame.notna(), "NA")

    notes = [
        "Source: this run's result workbook, Within-model pooled and Within-model markers sheets."
        if english
        else "来源：本次结果表.xlsx的模型内合并和模型内指标工作表。",
        "The workbook preserves computed numeric values. The lower and upper bounds are separate plotting columns."
        if english
        else "工作簿保存计算数值，区间上下限分别列出，可直接取数绘图。",
        "Animal counts identify the bootstrap animal roster; marker-specific available counts are listed with each marker."
        if english
        else "动物数为重抽样动物清单人数；各指标有效检测数单独列出。",
        "Unavailable estimates and intervals are marked NA; reasons are retained in the pooled table."
        if english
        else "无法计算的估计值及区间标为NA，具体原因保留在合并表中。",
        *method_text(english).split("\n\n"),
    ]
    path = Path(target) / FILENAME
    workbook(
        path,
        {
            "Part2 pooled G": select("模型内合并", POOLED_FIELDS),
            "Marker g" if english else "单指标g": select("模型内指标", ENDPOINT_FIELDS),
            "Notes" if english else "说明": pd.DataFrame(
                {"Description" if english else "说明": notes}
            ),
        },
        translated=False,
    )
    book = load_workbook(path)
    for sheet, fields in zip(book.worksheets[:2], [POOLED_FIELDS, ENDPOINT_FIELDS]):
        sheet.sheet_view.showGridLines = False
        sheet.row_dimensions[1].height = 42
        for column, field in enumerate(fields, 1):
            letter = sheet.cell(1, column).column_letter
            sheet.column_dimensions[letter].width = 23 if english else 22
            if field in {"Panel", "Reason", "Inference", "Direction_basis"}:
                sheet.column_dimensions[letter].width = 54
            for row in range(2, sheet.max_row + 1):
                cell = sheet.cell(row, column)
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                if isinstance(cell.value, (int, float)):
                    cell.number_format = (
                        "0.00%"
                        if field == "Invalid_fraction"
                        else "0"
                        if field
                        in {"K", "N_HTD", "N_PM", "Bootstrap_total", "Bootstrap_valid", "Seed"}
                        else "0.000000"
                    )
        for row in range(2, sheet.max_row + 1):
            longest = max(
                (len(str(sheet.cell(row, c).value or "")) for c in range(1, sheet.max_column + 1)),
                default=0,
            )
            sheet.row_dimensions[row].height = max(30, 15 * (1 + longest // 50))
    notes_sheet = book.worksheets[2]
    notes_sheet.sheet_view.showGridLines = False
    notes_sheet.column_dimensions["A"].width = 110
    for row in notes_sheet:
        cell = row[0]
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        notes_sheet.row_dimensions[cell.row].height = max(
            30, 16 * (1 + len(str(cell.value or "")) // (100 if english else 50))
        )
    book.save(path)
    return path
