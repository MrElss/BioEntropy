import hashlib
import math
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import openpyxl
from openpyxl.utils import get_column_letter

from clinical_columns import UNITS
from clinical_inputs import WEEKS, InputSelectionError
from clinical_patient_ids import resolve_trial
from input_scales import split_header
from joint_visits import InvalidPair, find_normal, short, study_id, visits_for
from joint_visits import study_preset as study_preset
from joint_visits import visit_files as visit_files

MISSING = {"", "na", "nan", "n/a", "null", "none"}
IDS = {
    "健康人id",
    "normalid",
    "sampleid",
    "usubjid",
    "id",
    "编号",
    "健康人编号",
    "样本编号",
    "受试者编号",
    "患者编号",
    "患者id",
    "subjectid",
    "受试者id",
    "样本id",
    "健康人样本id",
}
CONTROL = {"placebo", "原安慰剂组", "安慰剂组", "安慰剂"}
LOGS = {"ln": math.log, "log10": math.log10, "log2": math.log2}
ARM_IDS = {"group", "arm", "组别", "分组", "治疗组", "组名", "实验分组"}
TRIAL_IDS = {"trial", "study", "studyid", "来源试验", "试验编号", "来源研究"}


def canon(v):
    return re.sub(r"\s+", "", short(v)).lower()


def digest(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()


def parse_header(v, base):
    h = short(v)
    h = re.sub(r"^(ln|log10|log2|log)[ _]+", r"\1_", h, flags=re.I)
    text, scale = split_header(h)
    if scale == "log":
        if base not in LOGS:
            raise InvalidPair(f"请指定 log_ 的底数 / Select a base for log_: {h}")
        scale = base
    elif re.match(r"^(?:log\d*|ln)\s*[\(\-]", text, re.I):
        raise InvalidPair(f"对数列请标记 ln_、log2_ 或 log10_ / Use a scale prefix: {h}")
    text = re.sub(r"-(?:(?:105|106)-)?AD[A-Za-z0-9]+$", "", text).strip()
    match = re.match(r"^(.*?)\s*\(([^()]*)\)$", text)
    label, unit = match.groups() if match else (text, "")
    unit = canon(unit).replace("^", "")
    label = label.strip()
    if not label:
        raise InvalidPair(f"缺指标名 / Missing marker: {h}")
    key = {name: name for name in UNITS}.get(label) or {
        "空腹血糖": "空腹血浆血糖",
        "bmi": "BMI",
        "whtr": "WHTR",
        "腰围身高比": "WHTR",
        "腰高比": "WHTR",
        "c-反应蛋白": "超敏C反应蛋白",
    }.get(canon(label), label)
    return key, unit, scale


def parse_precision(text):
    if text is None or text == "":
        return {}
    result = {}
    for item in re.split("[,，;；]", str(text)):
        k, _, v = item.rpartition("=")
        if not v.strip().isdigit() or not 0 <= int(v) <= 15 or k.strip() in result:
            raise InvalidPair("小数位请填 0–15 或 指标=位数 / Enter 0–15 or marker=digits")
        result[k.strip()] = int(v)
    return result


def match_values(raw, value, sx, sy, digits=None):
    if raw is None or value is None:
        return ("Missing" if raw is value else "One value missing"), None
    if sx == sy:
        return (
            "OK" if math.isclose(raw, value, rel_tol=1e-13, abs_tol=1e-12) else "Value mismatch"
        ), raw
    if "raw" not in (sx, sy):
        return "Raw value required for different log bases", None
    if sy == "raw":
        raw, value, sx, sy = value, raw, sy, sx
    if raw <= 0:
        return "Log input must be positive", None
    expected = LOGS[sy](raw)
    if math.isclose(value, expected, rel_tol=1e-13, abs_tol=1e-12):
        return "OK", expected
    if digits is not None:
        rounded = float(
            Decimal(str(expected)).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
        )
        if math.isclose(value, rounded, abs_tol=1.0e-12, rel_tol=0):
            return "Rounded", expected
    return "Log mismatch", expected


@dataclass
class Record:
    row: int
    group: str
    data: dict


@dataclass
class Table:
    path: Path
    columns: dict
    rows: dict
    sheet: str
    sha: str


def read_table(path, t, normal, base):
    path = Path(path)
    if not path.is_file():
        raise InvalidPair(f"文件不存在 / File missing: {path}")
    sha = digest(path)
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book.active
        with ZipFile(path) as archive:
            sheet_data = archive.read(sheet._worksheet_path)
        if re.search(rb"<(?:[a-zA-Z]+:)?f(?:[ />])", sheet_data):
            original = openpyxl.load_workbook(path, read_only=True, data_only=False)
            try:
                for formula_row, cached_row in zip(
                    original.active.iter_rows(), sheet.iter_rows(), strict=True
                ):
                    for formula, cached in zip(formula_row, cached_row, strict=True):
                        if formula.data_type == "f" and cached.value is None:
                            raise InvalidPair(
                                f"{path} {sheet.title}!{formula.coordinate} 公式结果为空，请重算保存或粘贴为数值 / Recalculate and save the workbook or paste values"
                            )
            finally:
                original.close()
        rows = iter(sheet.iter_rows())
        head = next(rows, ())
        headers = [short(x.value) for x in head]
        names = [canon(h) for h in headers]

        def column(tags):
            cols = [j for j, v in enumerate(names) if v in tags]
            if len(cols) != 1:
                raise InvalidPair(
                    f"{path.name} 需唯一编号或分组列 / Expected one column: {sorted(tags)}"
                )
            return cols[0]

        if normal:
            idcol = column(IDS)
            unused = {idcol}
        else:
            idcol = column({"usubjid"} if "usubjid" in names else IDS)
            armcol = column(ARM_IDS)
            trialcol = column(TRIAL_IDS) if set(names) & TRIAL_IDS else None
            unused = {idcol, armcol} | {j for j, n in enumerate(names) if n == "sampleid"}
            if trialcol is not None:
                unused.add(trialcol)
        cols = {}
        for j, h in enumerate(headers):
            if j in unused or not h:
                continue
            name, unit, scale = parse_header(h, base)
            if name in cols:
                raise InvalidPair(f"{path.name} 重复指标 / Duplicate marker: {name}")
            cols[name] = (j, unit, scale, h)
        if not cols:
            raise InvalidPair(f"{path.name} 未找到指标 / No markers")
        data = {}
        for ri, cells in enumerate(rows, 2):
            if all(c.value is None for c in cells):
                continue

            def fail(j, why):
                raise InvalidPair(f"{path}  {sheet.title}!{get_column_letter(j + 1)}{ri}  {why}")

            for j, cell in enumerate(cells):
                if j >= len(headers) or not headers[j]:
                    if cell.value is not None:
                        fail(j, "数据列缺表头 / Missing column header")
            vals = {}
            for key, (j, unit, sc, _) in cols.items():
                cell = cells[j]
                v = cell.value
                if cell.data_type == "e":
                    fail(j, "Excel 错误 / Cell error")
                if v is None or str(v).strip().lower() in MISSING:
                    vals[key] = None
                    continue
                try:
                    value = float(v)
                except (ValueError, TypeError):
                    fail(j, "请填写数值 / Numeric value required")
                if isinstance(v, bool) or not math.isfinite(value):
                    fail(j, "无效数值 / Invalid number")
                vals[key] = value
            raw = cells[idcol].value
            if raw is None or not str(raw).strip() or cells[idcol].data_type == "e":
                fail(idcol, "缺少编号 / Missing ID")
            if normal:
                key = ("Normal", str(raw).strip())
                arm = -1
            else:
                if (
                    t in ("105", "106", "105and106")
                    and names[idcol] == "usubjid"
                    and (
                        t == "105and106"
                        and trialcol is None
                        or re.search(r"PCT(105|106)-", str(raw))
                    )
                ):
                    uid, source = resolve_trial(raw, t, path, ri)
                    if trialcol is not None and short(cells[trialcol].value) != source:
                        fail(trialcol, "来源试验与编号不符 / Trial mismatch")
                else:
                    uid = str(raw).strip()
                    source = short(cells[trialcol].value) if trialcol is not None else t
                    if not source:
                        fail(trialcol, "缺少来源试验 / Missing trial")
                key = (source, uid)
                arm = short(cells[armcol].value)
                if not arm or cells[armcol].data_type == "e":
                    fail(armcol, "分组为空 / Missing group")
            if key in data:
                fail(idcol, f"重复编号 / Repeat ID (row {data[key].row})")
            data[key] = Record(ri, arm, vals)
        if not data:
            raise InvalidPair(f"{path.name} 空表 / Empty sheet")
        if digest(path) != sha:
            raise InvalidPair(f"{path.name} 读取中发生修改 / Input changed")
        return Table(path, cols, data, sheet.title, sha)
    finally:
        book.close()


class Audit:
    def __init__(self):
        self.issues = []
        self.checks = []
        self.roster = []
        self.manifest = []
        self.failed = 0
        self.rounded = 0

    def log(self, t, w, issue, x=None, y=None, key=None, mark="", expected=None, places=None):
        row = dict(
            Study=t,
            Week=w,
            Issue=issue,
            ID=key[1] if key else "",
            Marker=mark,
            Expected=expected,
            Decimals=places,
        )
        for tab, side in [(x, "Entropy"), (y, "Distance")]:
            if tab is None:
                continue
            row[side + "File"] = str(tab.path)
            rec = tab.rows.get(key)
            row[side + "Row"] = rec.row if rec else None
            col = tab.columns.get(mark)
            if col and not key:
                row[side + "Cell"] = f"{tab.sheet}!{get_column_letter(col[0] + 1)}1"
                row[side + "Value"] = col[3]
            if rec and issue == "Group mismatch":
                row[side + "Value"] = rec.group
            if rec and col:
                row[side + "Cell"] = f"{tab.sheet}!{get_column_letter(col[0] + 1)}{rec.row}"
                row[side + "Value"] = rec.data[mark]
                row[side + "Scale"] = col[2]
        self.issues.append(row)
        if issue == "Rounded":
            self.rounded += 1
        else:
            self.failed += 1


def check_pair(t, w, x, y, features, units, scales, prec, audit):
    for tab, side in [(x, "Entropy"), (y, "Distance")]:
        audit.manifest.append(
            dict(
                Study=t,
                Week=w,
                Side=side,
                File=str(tab.path),
                SHA256=tab.sha,
                Sheet=tab.sheet,
                Records=len(tab.rows),
            )
        )
    start = audit.failed
    for tab, ref, side in [(x, scales[0], "Entropy"), (y, scales[1], "Distance")]:
        for mark in sorted(set(features) | set(tab.columns)):
            col = tab.columns.get(mark)
            if mark not in units or not col:
                reason = "Marker mismatch"
            elif col[1] != units[mark]:
                reason = "Unit mismatch"
            elif col[2] != ref.get(mark):
                reason = "Input scale mismatch"
            else:
                continue
            audit.log(t, w, side + ": " + reason, x, y, mark=mark)
    if start < audit.failed:
        return
    ids = list(x.rows)
    for key in list(dict.fromkeys([*ids, *y.rows])):
        if key not in x.rows or key not in y.rows:
            audit.log(t, w, "Record missing", x, y, key)
        elif x.rows[key].group != y.rows[key].group:
            audit.log(t, w, "Group mismatch", x, y, key)
    common = [uid for uid in ids if uid in y.rows]
    for mark in features:
        sx, sy = x.columns[mark][2], y.columns[mark][2]
        places = prec.get(mark, prec.get(""))
        counts = {"OK": 0, "Rounded": 0, "Missing": 0, "Failed": 0}
        for uid in common:
            a = x.rows[uid].data[mark]
            b = y.rows[uid].data[mark]
            status, expect = match_values(a, b, sx, sy, places)
            counts[status if status in counts else "Failed"] += 1
            if status not in ("OK", "Missing"):
                audit.log(t, w, status, x, y, uid, mark, expect, places)
        audit.checks.append(
            dict(
                Study=t,
                Week=w,
                Marker=mark,
                Unit=units[mark],
                EntropyHeader=x.columns[mark][3],
                DistanceHeader=y.columns[mark][3],
                EntropyScale=sx,
                DistanceScale=sy,
                Decimals=places,
                **counts,
            )
        )


def load_case(t, spec, opts, audit):

    earlier = audit.failed
    base = opts.get("base", "")
    prec = parse_precision(opts.get("precision"))
    folder = spec["entropy"]
    folder2 = spec["distance"]
    left = visits_for(folder, t, spec, "entropy")
    right = visits_for(folder2, t, spec, "distance")
    weeks = tuple(left)
    for w in dict.fromkeys([*left, *right]):
        if w not in left or w not in right:
            audit.log(t, w, "Visit file missing")
            for side, mp, fd in [("Entropy", left, folder), ("Distance", right, folder2)]:
                audit.issues[-1][side + "File"] = str(mp.get(w, Path(fd) / f"{t}-{w}W.xlsx"))
    if not (left.keys() & right.keys()):
        return
    left["Normal"] = Path(spec.get("entropy_normal") or find_normal(folder))
    right["Normal"] = Path(spec.get("distance_normal") or find_normal(folder2))
    if not left["Normal"].is_file() or not right["Normal"].is_file():
        raise InvalidPair(f"{t} 请分别选择对应的 Normal 文件 / Select both Normal files")
    tables = {}
    paired_weeks = [wk for wk in weeks if wk in left and wk in right]
    for w in [*paired_weeks, "Normal"]:
        inner = spec.get("internal")
        if inner:
            if left[w] != right[w] or left["Normal"] != left[weeks[0]]:
                raise InvalidPair(
                    "内部参照仅适用于同一套分周表 / Internal reference requires one series."
                )
            v = read_table(left[w], t, False, base)
            subset = {
                key: rec for key, rec in v.rows.items() if (rec.group == inner) == (w == "Normal")
            }
            x = y = Table(v.path, v.columns, subset, v.sheet, v.sha)
        else:
            x = read_table(left[w], t, w == "Normal", base)
            y = read_table(right[w], t, w == "Normal", base) if left[w] != right[w] else x
        if not tables:
            features = list(x.columns)
            units = {f: v[1] for f, v in x.columns.items()}
            scales = [{f: v[2] for f, v in a.columns.items()} for a in (x, y)]
            unknown = set(prec) - set(features) - {""}
            if unknown:
                raise InvalidPair("小数位设置含未知指标 / Unknown markers: " + ",".join(unknown))
        check_pair(t, w, x, y, features, units, scales, prec, audit)
        tables[w] = (x, y)
    if audit.failed > earlier:
        return
    all_features = features[:]
    markers = spec.get("markers", all_features)
    if not markers or not set(markers) <= set(features) or len(set(markers)) != len(markers):
        raise InvalidPair(f"{t} 请核对所选指标 / Review selected markers: {markers}")
    features = [f for f in all_features if f in markers]
    units = {k: units[k] for k in features}
    scales = [{k: s[k] for k in features} for s in scales]
    keys = list(tables[weeks[0]][0].rows)
    if t == "105and106" and {s for s, _ in keys} != {"105", "106"}:
        raise InvalidPair("合库需同时包括 105 和 106 / Both trials required")
    lookup = {key: i for i, key in enumerate(keys)}
    shape = (len(keys), len(weeks), len(features))
    X = np.full(shape, np.nan)
    Y = np.full(shape, np.nan)
    groups = np.array([r.group for r in tables[weeks[0]][0].rows.values()])
    found = list(dict.fromkeys(groups.tolist()))
    chosen = short(spec.get("control", ""))
    defaults = [
        a for a in found if canon(a) in CONTROL | {"control", "对照", "对照组", "vehicle", "ctrl"}
    ]
    if len(found) == 1:
        chosen = found[0]
    if not chosen:
        if len(defaults) == 1:
            chosen = defaults[0]
        else:
            raise InvalidPair(f"{t} 请指定对照组 / Select a control from: {found}")
    if chosen not in found:
        raise InvalidPair(f"{t} 无此对照组 / Unknown control: {chosen} {found}")
    arms = tuple([a for a in found if a != chosen] + [chosen])
    present = np.zeros(shape[:2], bool)
    for w, (x, y) in tables.items():
        normal = w == "Normal"
        rx = []
        ry = []
        for key, rec in x.rows.items():
            drec = y.rows[key]
            if not normal and (key not in lookup or groups[lookup[key]] != rec.group):
                audit.log(t, w, "ID missing at baseline or group changed", x, y, key)
                continue
            a = np.array([rec.data[f] for f in features], float)
            b = np.array([drec.data[f] for f in features], float)
            missing = ~(np.isfinite(a) & np.isfinite(b))
            for values, which in [(a, 0), (b, 1)]:
                for j, f in enumerate(features):
                    if scales[which][f] == "raw" and f in (
                        "空腹血浆血糖",
                        "糖化血红蛋白",
                        "甘油三酯",
                        "高密度脂蛋白胆固醇",
                        "低密度脂蛋白胆固醇",
                        "丙氨酸氨基转移酶",
                        "天门冬氨酸氨基转移酶",
                        "γ-谷氨酰转肽酶",
                        "超敏C反应蛋白",
                        "BMI",
                        "WHTR",
                    ):
                        if values[j] < 0 or (f == "糖化血红蛋白" and values[j] > 100):
                            audit.log(t, w, "Raw value outside valid range", x, y, key, f)
            audit.roster.append(
                dict(
                    Study=t,
                    Week=w,
                    Trial=key[0],
                    ID=key[1],
                    Group="Normal" if normal else rec.group,
                    EntropyRow=rec.row,
                    DistanceRow=drec.row,
                    Included=not missing.any(),
                    MissingMarkers=", ".join(np.array(features)[missing]),
                )
            )
            if normal:
                if not missing.any():
                    rx.append(a)
                    ry.append(b)
            else:
                i = lookup[key]
                k = weeks.index(w)
                X[i, k] = a
                Y[i, k] = b
                present[i, k] = True
        if not normal:
            for key in keys:
                if key not in x.rows:
                    audit.roster.append(
                        dict(
                            Study=t,
                            Week=w,
                            Trial=key[0],
                            ID=key[1],
                            Group=groups[lookup[key]],
                            Included=False,
                            MissingMarkers="No visit in either table",
                        )
                    )
    keep = np.isfinite(X).all(2) & np.isfinite(Y).all(2)
    if audit.failed > earlier:
        return
    if len(rx) < 3:
        raise InvalidPair(f"{t} 完整 Normal 不足 3 人 / Fewer than three complete Normal records")
    for i in arms:
        for k, w in enumerate(weeks):
            if keep[groups == i, k].sum() < 2:
                raise InvalidPair(f"{t} {w} {i} 共同记录不足 2 人 / Fewer than two common records")
    if spec.get("phase") is not None and spec["phase"] not in weeks[1:-1]:
        raise InvalidPair(t + " 请核对分期访视 / Invalid transition visit")
    return SimpleNamespace(
        name=t,
        internal=spec.get("internal"),
        features=features,
        all_features=all_features,
        phase=spec.get(
            "phase",
            24 if (tuple(weeks) == tuple(WEEKS) and set(arms) == {"HTD1801", "Placebo"}) else None,
        ),
        units=units,
        scales=scales,
        ids=np.array([key[1] for key in keys]),
        study=np.array([key[0] for key in keys]),
        group=np.array([arms.index(g) for g in groups]),
        arms=arms,
        weeks=weeks,
        legacy=(
            t in ("105", "106", "105and106")
            and weeks == WEEKS
            and set(arms) == {"HTD1801", "Placebo"}
        ),
        keep=keep,
        present=present,
        x=X,
        y=Y,
        rx=np.array(rx),
        ry=np.array(ry),
        normal_keys=[
            key
            for key, r in tables["Normal"][0].rows.items()
            if all(r.data[f] is not None for f in features)
        ],
    )


def load_inputs(opts, audit, progress=print, lang="zh"):
    cases = {}
    for t, spec in opts["studies"].items():
        if not t or study_id(t) != t:
            raise InvalidPair(f"数据库名称无效 / Invalid study name: {t}")
        progress(("核对患者与 Normal  " if lang == "zh" else "Matching patients and Normal  ") + t)
        try:
            c = load_case(t, opts["studies"][t], opts, audit)
        except (ValueError, InputSelectionError, OSError) as exc:
            audit.log(t, "", str(exc))
            continue
        if c is not None:
            cases[t] = c
    if audit.failed:
        raise InvalidPair(
            f"{audit.failed} 处不一致，请查看输入核查 / Input conflicts: {audit.failed}"
        )
    if not cases:
        raise InvalidPair("请选择数据库 / Select a study")
    if "105and106" in cases:
        pool = cases["105and106"]
        for t, c in cases.items():
            if t not in ("105", "106"):
                continue
            if c.weeks != pool.weeks or c.units != pool.units or c.scales != pool.scales:
                raise InvalidPair(
                    f"{t} 单库与合库访视或指标不一致 / Pooled visits or markers mismatch"
                )
            order = [pool.features.index(f) for f in c.features]
            idx = {uid: j for j, uid in enumerate(pool.ids) if pool.study[j] == t}
            if set(c.ids) != set(idx):
                raise InvalidPair(f"{t} 单库与合库编号不一致 / Pooled IDs differ")
            ix = [idx[u] for u in c.ids]
            for field in ("group", "present", "x", "y"):
                v, u = getattr(c, field), getattr(pool, field)[ix]
                if field == "group":
                    ok = np.array_equal(np.asarray(c.arms)[v], np.asarray(pool.arms)[u])
                else:
                    if field in ("x", "y"):
                        u = u[:, :, order]
                    ok = np.array_equal(v, u, equal_nan=True)
                if not ok:
                    raise InvalidPair(f"{t} 单库与合库记录不一致 / Pooled study mismatch: {field}")
    return cases
