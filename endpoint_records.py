from contextvars import ContextVar
from pathlib import Path
import math
import pandas as pd

_records = ContextVar("endpoint_records", default=None)


def start():
    _records.set({})


def record(path, sheet, model, endpoint, group, row, column, original, value, flag):
    target = _records.get()
    if target is None:
        return
    valid = value is not None and math.isfinite(value)
    source = str(Path(path).resolve())
    key = (source, sheet, model, endpoint, group, row, column)
    target[key] = dict(
        Model=model,
        Endpoint=endpoint,
        Group=group,
        Source_file=source,
        Sheet=sheet,
        Excel_row=row,
        Excel_column=column,
        Original_value=original,
        Analysis_value=value if valid else None,
        Eligible_value=valid,
        Reason="Available measurement" if valid else flag or "Missing",
        Identity_basis="Source cell; animal IDs are listed separately for linked Part2 markers",
    )


def snapshot():
    return list((_records.get() or {}).values())


def export(directory, rows):
    frame = pd.DataFrame(rows)
    if frame.empty:
        return
    frame.to_csv(Path(directory) / "gvalue_endpoint_records.csv", index=False, encoding="utf-8-sig")
    counts = (
        frame.groupby(["Model", "Endpoint", "Group", "Source_file", "Sheet"], sort=False)
        .agg(N_valid=("Eligible_value", "sum"), N_cells=("Eligible_value", "size"))
        .reset_index()
    )
    counts["N_missing_or_invalid_cells"] = counts.N_cells - counts.N_valid
    counts.to_csv(Path(directory) / "gvalue_endpoint_counts.csv", index=False, encoding="utf-8-sig")
