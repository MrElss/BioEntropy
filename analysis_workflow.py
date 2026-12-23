from pathlib import Path
import json, datetime, platform
import pandas as pd
from analysis_engine import animal, sha, csv, write_json, VERSION
from clinical_inputs import InputSelectionError

from animal_inputs import read_animal
from experiment_config import discover, save_project, NONE
from output_paths import desktop_directory
from metric_selection import validate_method


def joint_options(experiments):
    from experiment_config import EXTERNAL
    from joint_visits import study_id

    studies = {}
    for e in experiments:
        if not e.enabled:
            continue
        e.validate()
        if e.kind != "clinical":
            raise InputSelectionError(
                "请将动物与临床数据分开运行 / Run clinical and animal studies separately."
            )
        internal = (
            e.reference
            if not e.normal_files
            and e.reference in e.groups
            and e.reference not in (e.comparator, e.treatment)
            else None
        )
        if len(e.normal_files) != 1 and not internal:
            raise InputSelectionError(
                e.name
                + " 请选择一份 Normal，双表请使用临床联合分析 / Select one Normal or use Clinical joint analysis."
            )
        k = study_id(e.name)
        if k in studies:
            raise InputSelectionError(k + " 重复数据库 / Duplicate study")
        paths = {int(w): str(Path(f).resolve()) for w, f in zip(e.weeks, e.files)}
        normal = paths[0] if internal else e.normal_files[0]
        folder = str(Path(e.files[0]).parent)
        entry = dict(
            distance=folder,
            entropy=folder,
            distance_normal=normal,
            entropy_normal=normal,
            paths=paths,
            control=e.comparator if e.comparator != NONE else "",
        )
        if internal:
            entry["internal"] = internal
        if e.markers is not None:
            entry["markers"] = e.markers
        studies[k] = entry
    return dict(scale_mode="A", studies=studies)


def preflight(experiments):

    from supplementary import range_bounds
    from reference_data import read_reference
    from experiment_config import EXTERNAL

    active = [e for e in experiments if e.enabled]
    if not active:
        raise InputSelectionError("请至少勾选一个实验。")
    if len({e.name for e in active}) != len(active):
        raise InputSelectionError("重复实验名称。")
    if any(e.kind == "clinical" for e in active):
        from joint_inputs import load_inputs, Audit
        from joint_scales import make_scales

        options = joint_options(active)
        cases = load_inputs(options, Audit(), lambda x: None, "zh")
        make_scales(cases, options)
        return [f"{t} · {len(c.features)} " + ", ".join(c.features) for t, c in cases.items()]
    notes = []
    for e in active:
        e.validate()
        if e.kind == "animal":
            d = read_animal(e.files[0], e.reference, e.markers)
            if e.reference == EXTERNAL:
                read_reference(e.normal_files, d["features"])
        if e.range_files:
            range_bounds(e.range_files)
        notes.append(
            e.name
            + "："
            + ("单时间点分组数据" if e.kind == "animal" else "多时间点/患者数据")
            + "，"
            + str(len(e.groups))
            + "组，"
            + str(len(e.weeks))
            + "个时间点"
        )
    return notes


def _calculate_project(experiments, output, display="Shannon", progress=print, permutations=9999):
    from plots import create_report
    from compact_outputs import joint_figures
    from table_exports import write_viewer

    validate_method(display)
    active = [e for e in experiments if e.enabled]
    for note in preflight(active):
        progress("输入核查：" + note)
    output = Path(output).resolve()
    if output.exists() and any(output.iterdir()):
        raise InputSelectionError("请选择空的结果目录。")
    paths = list(
        dict.fromkeys(p for e in active for p in [*e.files, *e.normal_files, *e.range_files])
    )
    for p in paths:
        parent = Path(p).resolve().parent
        if output == parent or parent in output.parents:
            if not (parent == desktop_directory().resolve() and output.parent == parent):
                raise InputSelectionError("结果目录应在原始数据目录之外，避免混入输入。")
    sources = {p: sha(p) for p in paths}
    output.mkdir(parents=True, exist_ok=True)
    detail = output / "计算明细"
    detail.mkdir()
    write_json(output / "运行状态.json", dict(status="running", version=VERSION))
    save_project(output / "本次分析设置.json", experiments, display, str(output), permutations)
    results = []
    try:
        animals = [
            e
            for e in active
            if e.kind == "animal"
            and e.reference != NONE
            and e.treatment != NONE
            and e.comparator != NONE
        ]
        animal_qc = None
        if animals and display in ("Shannon", "Energy", "none"):
            from animal_plan import calculate as plans

            animal_qc = plans(animals, permutations, progress)
        for e in active:
            progress(e.name + "：按所选方法计算，并按设定顺序排列图表")
            options = dict(e.record(), _method=display)
            if display == "Energy":
                from energy_analysis import animal_energy

                r = animal_energy(e.files[0], detail / e.name, progress, options)
            else:
                r = animal(e.files[0], detail / e.name, progress, options)
            r["selected_method"] = display
            if display == "none":
                for row in r["summary"]:
                    for key in ("N_entropy", "p_entropy", "Bandwidth", "N_paired_baseline"):
                        row.pop(key, None)
            r["roles"] = dict(treatment=e.treatment, comparator=e.comparator, reference=e.reference)
            from analysis_outputs import enhance_result

            if animal_qc and e in animals:
                r["_animal_qc"] = animal_qc
            enhance_result(r, detail / e.name, progress, permutations)
            r["_source_observations"] = [dict(x) for x in r["observations"]]
            rank = {g: i for i, g in enumerate(e.order)}
            r["summary"].sort(key=lambda row: (rank[row["Group"]], row["Week"]))
            r["observations"].sort(key=lambda row: (rank[row["Group"]], row.get("Week", 0)))
            df = pd.DataFrame(r["summary"])
            csv(df, detail / e.name / "组结果.csv")
            from openpyxl import load_workbook

            book = load_workbook(detail / e.name / "结果表.xlsx")
            ws = book["组结果"]
            ws.delete_rows(2, ws.max_row)
            for row in df.itertuples(index=False, name=None):
                ws.append([None if pd.isna(x) else x for x in row])
                for c in ws[ws.max_row]:
                    if isinstance(c.value, str):
                        c.data_type = "s"
            book.save(detail / e.name / "结果表.xlsx")
            book.close()
            r["folder"] = "计算明细/" + r["folder"]
            cfgpath = output / r["folder"] / "计算配置与来源.json"
            cfg = json.loads(cfgpath.read_text("utf-8"))
            cfg["user_configuration"] = e.record()
            cfg["selected_method"] = display
            write_json(cfgpath, cfg)
            results.append(r)
        csv(
            pd.concat([pd.DataFrame(r["summary"]) for r in results], ignore_index=True),
            output / "全部实验_原始结果.csv",
        )
        progress("生成主结果图及绘图数据")
        create_report(output, results, display)
        joint_figures(output, results)
        from export_catalog import write_traceability

        (output / "数据表").mkdir(exist_ok=True)
        write_traceability(output, results)
        for path, digest in sources.items():
            if sha(path) != digest:
                raise InputSelectionError("计算期间原始文件发生变化：" + path)
        write_json(
            output / "输入文件核验.json",
            [dict(path=p, sha256=v, unchanged=True) for p, v in sources.items()],
        )
        write_json(
            output / "运行状态.json",
            dict(
                status="completed",
                version=VERSION,
                mode="auto",
                experiments=[e.name for e in active],
                original_files_unchanged=True,
                python=platform.python_version(),
                completed=datetime.datetime.now().isoformat(),
            ),
        )
        return results
    except Exception as exc:
        write_json(output / "运行状态.json", dict(status="failed", version=VERSION, error=str(exc)))
        raise


def run_auto(inputs, output, display="Shannon", progress=print, permutations=9999):
    return run_project(discover(inputs), output, display, progress, permutations)


def run_project(
    experiments, output, display="Shannon", progress=print, permutations=9999, language="zh"
):
    if any(e.enabled and e.kind == "clinical" for e in experiments):
        from joint_analysis import run_joint

        return run_joint(joint_options(experiments), output, progress, permutations, language)
    from compact_outputs import run_compact

    return run_compact(
        _calculate_project, experiments, output, display, progress, permutations, language
    )
