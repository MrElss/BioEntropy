import re
import unicodedata
from pathlib import Path

from clinical_inputs import InputSelectionError


class InvalidPair(InputSelectionError):
    pass


def short(value):
    return unicodedata.normalize("NFKC", "" if value is None else str(value)).strip()


def study_id(s):
    name = short(s)
    return "105and106" if name in ("105+106", "105and106") else name


def study_title(t):
    return "105+106" if t == "105and106" else t


def visit_label(v):
    return f"{v} W" if isinstance(v, (float, int)) else str(v)


TIME = re.compile(
    r"(?:(\d+(?:\.\d+)?)\s*(w|d|m|y|h|周|天|月|年|小时)?|(w|d|m|y|h|v)(\d+(?:\.\d+)?))", re.I
)
SUFFIX = re.compile(r"^(.+?)[-_ ]+(" + TIME.pattern + r"|baseline|基线|BL)$", re.I)


def parse_time(text):
    if text.casefold() in ("baseline", "bl", "基线"):
        return 0
    match = TIME.fullmatch(text)
    if not match:
        return text
    a, b, c, d = match.groups()
    value = float(a or d)
    if value.is_integer():
        value = int(value)
    unit = (b or c or "W").upper()
    unit = {"周": "W", "天": "D", "月": "M", "年": "Y", "小时": "H"}.get(unit, unit)
    if unit == "W":
        return value
    return f"{value}{unit}"


def time_key(week):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([DMYHV])", str(week))
    if m:
        return float(m[1]), m[2]
    return float(week), "W"


def visit_files(folder, name="", order="", normal=""):
    path = Path(folder)
    if not folder or not path.is_dir():
        raise InvalidPair(f"请选择数据目录 / Select a data folder: {folder}")
    labels = [s.strip() for s in re.split(r"[,，;；]", short(order)) if s.strip()]
    if len(labels) != len(set(labels)) or "Normal" in labels:
        raise InvalidPair("访视名重复或与 Normal 重名 / Duplicate or reserved visit name")
    out = {}
    for f in sorted(path.rglob("*")):
        if f.suffix.lower() not in (".xlsx", ".xlsm") or f.name.startswith("~$"):
            continue
        stem = short(f.stem)
        if stem.casefold() == "normal" or (normal and f.resolve() == Path(normal).resolve()):
            continue
        if labels:
            candidates = [
                l for l in labels if stem == l or any(stem.endswith(sep + l) for sep in "-_ ")
            ]
            if not candidates:
                if name and any(stem.startswith(name + sep) for sep in "-_ "):
                    raise InvalidPair(f"访视未列入顺序 / Visit not listed: {f.name}")
                continue
            w = max(candidates, key=len)
            t = study_id(stem[: -len(w)].rstrip("-_ ") or name)
        elif (
            name
            and (
                stem.casefold().startswith(name.casefold() + "-")
                or stem.casefold().startswith(name.casefold() + "_")
            )
            and (
                TIME.fullmatch(stem[len(name) + 1 :])
                or stem[len(name) + 1 :].casefold() in ("baseline", "bl", "基线")
            )
        ):
            t, w = name, parse_time(stem[len(name) + 1 :])
        elif m := SUFFIX.fullmatch(stem):
            t, w = study_id(m[1]), parse_time(m[2])
        elif TIME.fullmatch(stem) or stem.casefold() in ("baseline", "bl", "基线"):
            t, w = name, parse_time(stem)
        elif m := re.fullmatch(r"(105and106|105\+106|105|106)(\d+)W", stem, re.I):
            t, w = study_id(m[1]), int(m[2])
        elif name and any(stem.startswith(name + sep) for sep in "-_ "):
            raise InvalidPair(f"请填写完整访视顺序 / Specify visit order: {f.name}")
        else:
            continue
        visits = out.setdefault(t or path.name, {})
        if w in visits:
            raise InvalidPair(f"重复访视 / Duplicate visit: {visits[w]} | {f}")
        visits[w] = f
    if not out:
        raise InvalidPair(f"未找到访视表 / No visit files (Study-0W.xlsx): {path}")
    for t, visits in out.items():
        if labels:
            if set(labels) != set(visits):
                raise InvalidPair(f"{t} 缺访视 / Missing visit: {set(labels) - set(visits)}")
            keys = labels
        else:
            units = {time_key(v)[1] for v in visits if time_key(v)[0] != 0}
            keys = sorted(visits, key=time_key)
            if len(units) > 1 or len({time_key(k)[0] for k in keys}) != len(keys):
                raise InvalidPair(f"{t} 访视单位混用或重复，请指定顺序 / Specify visit order")
            if time_key(keys[0])[0] != 0 and len(keys) > 1:
                raise InvalidPair(
                    f"{t} 缺基线表，请补充或指定顺序 / Missing baseline or specify order"
                )
        out[t] = {w: visits[w] for w in keys}
    return out


def visits_for(folder, t, spec, side):
    if "paths" in spec:
        mapping = {int(n): Path(p) for n, p in spec["paths"].items()}
        if not mapping or min(mapping) != 0 or len(mapping) != len(spec["paths"]):
            raise InvalidPair(t + " 请核对访视与基线 / Verify visits and baseline.")
        return dict(sorted(mapping.items()))
    tables = visit_files(folder, t, spec.get("visits", ""), spec.get(side + "_normal", ""))
    if t not in tables or len(tables) != 1:
        raise InvalidPair(f"{t} 目录内应只有本库 / Expected one matching study: {list(tables)}")
    return tables[t]


def find_normal(folder):
    if not folder:
        return ""
    normals = [
        p for p in Path(folder).rglob("*") if p.name.lower() in ("normal.xlsx", "normal.xlsm")
    ]
    return str(normals[0]) if len(normals) == 1 else ""


def study_preset(root):
    path = Path(root)
    spec = {}
    for sub in sorted(path.iterdir(), key=lambda p: (p.name == "105and106", p.name.casefold())):
        if not sub.is_dir():
            continue
        a, b = ([p for p in sub.glob(prefix + "_*") if p.is_dir()] for prefix in ("02", "03"))
        if not a and not b:
            continue
        if len(a) != 1 or len(b) != 1:
            raise InvalidPair(f"{sub} / 02_* + 03_* 请选择唯一目录 / Expected one folder each")
        t = study_id(sub.name)
        if t in spec:
            raise InvalidPair(f"重复数据库 / Duplicate: {t}")
        spec[t] = dict(
            entropy=str(a[0]),
            distance=str(b[0]),
            entropy_normal=find_normal(a[0]),
            distance_normal=find_normal(b[0]),
        )
    if not spec:
        raise InvalidPair("未找到 数据库/02_* 和 03_* / Expected study folders with 02_* and 03_*")
    return spec
