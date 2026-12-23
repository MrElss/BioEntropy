from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
import os
import re
import numpy as np
import openpyxl
import pandas as pd
from experiment_config import discover
from joint_inputs import read_table, canon, CONTROL, ARM_IDS, TRIAL_IDS, IDS, parse_header
from joint_visits import visit_files, study_id, short, SUFFIX, TIME, visit_label
from animal_inputs import candidate_panel


class ImportProblem(ValueError):
    pass


@dataclass
class AnimalSet:
    folder: Path
    experiments: list
    counts: dict
    warnings: dict

    def title(self, tr):
        if self.folder.name.casefold() in ("动物", "动物实验", "动物数据", "animals", "animal"):
            return tr("常规版", "Standard set")
        return self.folder.name


@dataclass
class Study:
    name: str
    spec: dict
    weeks: tuple
    arms: tuple
    control: str
    markers: int
    files: tuple
    dual: bool


@dataclass
class Catalog:
    root: Path
    animals: list = field(default_factory=list)
    studies: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    stamps: dict = field(default_factory=dict)
    total: int = 0

    def check_studies(self, studies):
        for study in studies:
            self.check_files(study.files)
            current = set()
            for folder in {study.spec["entropy"], study.spec["distance"]}:
                for f in Path(folder).rglob("*"):
                    if (
                        f.is_file()
                        and f.suffix.lower() in {".xlsx", ".xlsm", ".xls"}
                        and not f.name.startswith("~$")
                    ):
                        current.add(f)
            if current != set(study.files):
                item = sorted(current.symmetric_difference(study.files))[0]
                raise ImportProblem(
                    f"{study.name} / {item.name}  文件清单有变化，请重新选取文件夹。 / Files changed. Reload the folder."
                )

    def check_files(self, paths):
        for path in paths:
            p = Path(path)
            if not p.is_file() or self.stamps.get(p) != stamp(p):
                raise ImportProblem(
                    f"{p.name} 已变动，请重新选择文件夹 / File changed. Reload the folder."
                )


def stamp(f):
    s = f.stat()
    return s.st_size, s.st_mtime_ns


def headers(path):
    w = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return [short(x) for x in next(w.active.values, ())]
    finally:
        w.close()


def read_clinical(side_paths, folder, name, files, tr):
    left, right = side_paths
    duo = left != right
    visits = []
    normals = []
    for path in (left, right) if duo else (left,):
        normal = [
            p for p in files if path in p.parents and re.search(r"(^|[_ -])Normal$", p.stem, re.I)
        ]
        if len(normal) != 1:
            raise ImportProblem(
                f"{path.name}  ·  "
                + tr(
                    f"找到 {len(normal)} 份 Normal，请保留一份 Normal.xlsx",
                    f"Found {len(normal)} Normal files. Provide one Normal.xlsx.",
                )
            )
        mapping = visit_files(path, name, normal=str(normal[0]))
        if len(mapping) != 1:
            raise ImportProblem(
                tr(
                    "同一目录有多个库，请分别选择。",
                    "Multiple studies found. Select each study separately.",
                )
            )
        t, records = next(iter(mapping.items()))
        if name and name != t:
            raise ImportProblem(
                tr(
                    f"库名 {name} 和文件名 {t} 不符，请确认。",
                    f"Study name {name} differs from file prefix {t}.",
                )
            )
        name = t
        normals.append(normal[0])
        visits.append(records)
    if duo and visits[0].keys() != visits[1].keys():
        missing = set(visits[0]) ^ set(visits[1])
        items = [
            f"{(left if w not in visits[0] else right).name} / {visit_label(w)}"
            for w in sorted(missing, key=str)
        ]
        raise ImportProblem(tr("请补齐访视表  ", "Missing visits  ") + "、".join(items))
    first = next(iter(visits[0].values()))
    base = read_table(first, name, False, "")
    arms = tuple(dict.fromkeys(rec.group for rec in base.rows.values()))
    controls = [
        a for a in arms if canon(a) in CONTROL | {"control", "对照", "对照组", "vehicle", "ctrl"}
    ]
    control = arms[0] if len(arms) == 1 else controls[0] if len(controls) == 1 else ""
    expected = {k: v[1] for k, v in base.columns.items()}
    paths = []
    for mp, norm in zip(visits, normals):
        scales = None
        for path in [*mp.values(), norm]:
            cols = {}
            for h in headers(path):
                if not h or canon(h) in IDS | ARM_IDS | TRIAL_IDS:
                    continue
                label, unit, kind = parse_header(h, "")
                if label in cols:
                    raise ImportProblem(
                        path.name + "  " + tr("重复列 ", "Duplicate column ") + label
                    )
                cols[label] = (unit, kind)
            if scales is None:
                scales = cols
            mismatch = [
                k
                for k in sorted(expected.keys() | cols.keys())
                if k not in cols or expected.get(k) != cols[k][0] or cols[k] != scales.get(k)
            ]
            if mismatch:
                raise ImportProblem(
                    f"{path.relative_to(folder)}  "
                    + tr("请核对指标、单位和对数标记  ", "Check columns, units and log labels  ")
                    + ", ".join(mismatch)
                )
            paths.append(path)
    unknown = set(files) - set(paths)
    if unknown:
        raise ImportProblem(
            tr("未识别的文件，请检查访视命名  ", "Check visit names  ")
            + ", ".join(p.name for p in sorted(unknown)[:4])
        )
    spec = dict(
        entropy=str(left),
        distance=str(right),
        entropy_normal=str(normals[0]),
        distance_normal=str(normals[-1]),
        visits="",
        control=control,
    )
    return Study(name, spec, tuple(visits[0]), arms, control, len(expected), tuple(paths), duo)


def animal_set(folder, files, tr):
    items = discover(sorted(files))
    if any(e.normal_files or e.range_files for e in items):
        raise ImportProblem(
            tr(
                "有单独的参照表。请在“更多功能”里的“常规分析”逐项确认。",
                "Separate reference files found. Use More tools and General analysis to assign them.",
            )
        )
    if not items or any(e.kind != "animal" for e in items):
        raise ImportProblem(
            tr("请将动物表与临床分周表分开放置。", "Keep animal and clinical workbooks separate.")
        )
    if len({e.name for e in items}) != len(items):
        raise ImportProblem(
            tr("存在同名模型，请只选一套文件。", "Duplicate model names. Select one set.")
        )
    counts = {}
    warnings = {}
    for e in items:
        f = e.files[0]
        df = pd.read_excel(f).dropna(how="all")
        if [canon(c) for c in df.columns[:2]] not in (
            ["group", "sampleid"],
            ["group", "sample_id"],
        ):
            raise ImportProblem(
                Path(f).name
                + tr(
                    "  前两列请使用 Group、Sample ID。",
                    "  Use Group and Sample ID as the first two columns.",
                )
            )
        features = candidate_panel(f)
        counts[e.name] = len(features)
        if len(features) < 2:
            raise ImportProblem(
                tr("请至少提供两项数值指标。", "At least two numeric markers are needed.")
            )
        gs = df.iloc[:, 0].astype(str).str.strip()
        gsizes = gs.groupby(gs).size()
        cover = np.isfinite(df[features].apply(pd.to_numeric, errors="coerce")).groupby(gs).sum()
        warnings[e.name] = [
            (str(c), int(cover[c].min()), int(cover[c].max()))
            for c in features
            if (cover[c] < 0.7 * gsizes).any()
        ]
    return AnimalSet(folder, items, counts, warnings)


def animal_folder(parent, root, files):
    if parent == root or len(files) != 1:
        return parent

    def key(v):
        return re.sub(r"[鼠\s_-]", "", v).casefold()

    if key(parent.name) == key(files[0].stem) and key(parent.name):
        return parent.parent
    return parent


def scan(root, english=False):
    def tr(a, b):
        return b if english else a

    root = Path(root).resolve()
    if not root.is_dir():
        raise ImportProblem(tr("找不到文件夹，请重新选择。", "Folder missing. Choose a folder."))
    cat = Catalog(root)
    books = defaultdict(list)
    sides = defaultdict(lambda: defaultdict(list))

    def note(p, err):
        cat.notes.append(f"{p.relative_to(root) if p != root else p.name}   ·   {err}")

    def problem(err):
        raise err

    for raw, dirs, files in os.walk(root, onerror=problem):
        parent = Path(raw)
        if any(
            x in files
            for x in [
                "查看结果.html",
                "Results.html",
                "本次分析设置.json",
                "Shannon_cross_model.xlsx",
                "错误信息.txt",
            ]
        ):
            if parent != root:
                dirs[:] = []
            else:
                dirs[:] = [
                    d
                    for d in dirs
                    if d not in ("图表", "绘图数据", "figures", "Figures", "Plot data")
                ]
            continue
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".")
            and not (parent / d).is_symlink()
            and not (getattr(parent / d, "is_junction", lambda: False)())
            and not d.startswith("BioEntropy_Results_")
        )
        for d in dirs:
            if d.startswith(("02_", "03_")):
                sides[parent][d[:2]].append(parent / d)
        for name in sorted(files):
            f = parent / name
            if (
                f.suffix.lower() in (".xlsx", ".xlsm", ".xls")
                and not name.startswith("~$")
                and not f.is_symlink()
            ):
                books[parent].append(f)
                cat.stamps[f] = stamp(f)
    cat.total = len(cat.stamps)
    used = set()
    for folder, by in sides.items():
        files = [
            p for p in cat.stamps if any(d in p.parents for group in by.values() for d in group)
        ]
        if not files:
            continue
        if not any(
            p.stem.casefold() == "normal" or SUFFIX.fullmatch(p.stem) or TIME.fullmatch(p.stem)
            for p in files
        ):
            continue
        used.update(files)
        try:
            if len(by["02"]) != 1 or len(by["03"]) != 1:
                raise ImportProblem(
                    tr(
                        "每库需各有一份 02_ 原始数据和 03_ 距离数据目录。",
                        "Provide one 02_ entropy folder and one 03_ distance folder per study.",
                    )
                )
            cat.studies.append(
                read_clinical([by["02"][0], by["03"][0]], folder, study_id(folder.name), files, tr)
            )
        except Exception as err:
            note(folder, err)
    animals = defaultdict(list)
    for folder, listed in books.items():
        fs = [p for p in listed if p not in used]
        if not fs:
            continue
        try:
            if any(SUFFIX.fullmatch(p.stem) or TIME.fullmatch(p.stem) for p in fs):
                if any(part.startswith(("02_", "03_")) for part in folder.parts):
                    raise ImportProblem(
                        tr(
                            "请向上选到同时包含 02_ 和 03_ 的文件夹。",
                            "Select the parent containing both 02_ and 03_.",
                        )
                    )
                cat.studies.append(read_clinical([folder, folder], folder, "", fs, tr))
                continue
            animal = []
            for p in fs:
                if p.suffix.lower() == ".xlsx" and [x.lower() for x in headers(p)[:2]] in (
                    ["group", "sample id"],
                    ["group", "sample_id"],
                ):
                    animal.append(p)
            if not animal:
                note(
                    folder,
                    tr(
                        "未找到分组表。其他格式请用“更多功能”。",
                        "No grouped data. For other formats use More tools.",
                    ),
                )
                continue
            animals[animal_folder(folder, root, animal)].extend(fs)
        except Exception as err:
            note(folder, err)
    for folder, files in sorted(
        animals.items(), key=lambda pair: (len(pair[0].parts), str(pair[0]).casefold())
    ):
        try:
            cat.animals.append(animal_set(folder, files, tr))
        except Exception as err:
            note(folder, err)
    cat.studies.sort(key=lambda c: ("and" in c.name, c.name.casefold()))
    names = [c.name for c in cat.studies]
    repeated = {name for name in names if names.count(name) > 1}
    if repeated:
        cat.studies = [c for c in cat.studies if c.name not in repeated]
        note(
            root,
            tr("同名数据库，请分别选取对应目录  ", "Duplicate studies. Pick one parent folder  ")
            + ", ".join(sorted(repeated)),
        )
    return cat
