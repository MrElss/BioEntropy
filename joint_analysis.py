import json
from pathlib import Path

from joint_inputs import Audit, InvalidPair, load_inputs
from joint_reports import audit_report, summarize, write_results
from joint_scales import make_scales
from trial_tests import calculate


def run_joint(options, destination, progress=print, permutations=9999, language="zh"):
    out = Path(destination)
    zh = language == "zh"
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise InvalidPair("请选择新结果目录 / Choose a new output folder")
    audit = Audit()
    try:
        cases = load_inputs(options, audit, progress, language)
        scales, profile = make_scales(cases, options)
    except Exception as exc:
        if not audit.failed:
            audit.log("", "", str(exc))
        audit_report(out, audit, language)
        raise InvalidPair(f"{exc}   {out}") from exc
    audit_report(out, audit, language)
    if profile:
        (out / "BioEntropy_B.json").write_text(
            json.dumps(profile, ensure_ascii=False, indent=2), "utf8"
        )
    progress(
        ("逐值核对通过，舍入一致 " if zh else "Inputs verified. Rounded matches: ")
        + str(audit.rounded)
    )
    for t, c in cases.items():
        c.mode = scales[t]["mode"]
        progress(
            f"{t}  {c.mode}  Normal  {len(c.rx)}   h = {scales[t]['h']:.6f}   "
            + ", ".join(f"{w} · {z}" for w, z in zip(c.weeks, c.keep.sum(0)))
        )
    if options.get("check_only"):
        return str(out)
    progress(
        "计算 Normal、组熵、距离和组间检验"
        if zh
        else "Computing Normal, group entropy, distances and comparisons"
    )
    result = calculate(cases, scales, permutations, progress, language)
    progress("汇总共同样本与各次结果" if zh else "Compiling common records and visit results")
    from clinical_checkbook import tables

    tables(cases, out, language)
    result = publication(result)
    summary = summarize(result, audit)
    write_results(out, cases, audit, scales, result, summary, language)
    from joint_figures import figures

    figures(out, cases, result, summary, language, progress)
    from clinical_prism import export

    progress("正在按组导出 GraphPad 绘图数据" if zh else "Exporting GraphPad data by group")
    path = export(out, cases, summary, language)
    progress(("已生成 " if zh else "Saved ") + path.name)
    return str(out)


def publication(result):
    g, pts, tests, ref = result
    if "Analysis" in tests:
        tests = tests[tests.Analysis != "Full"].copy()
        review = tests.Threshold.fillna("").ne("")
        tests.loc[review, "Significance"] = tests.loc[review, "Significance"] + "†"
    return g, pts, tests, ref
