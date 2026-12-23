from pathlib import Path
import numpy as np
import pandas as pd
from animal_inputs import read_animal, nmd_animal
from animal_cohort import select_common
from experiment_config import EXTERNAL, NONE
from entropy_methods import fixed_bandwidth
from dual_entropy import scores, evaluate
from comparison_statistics import assignments, permutation_p, holm, stars
from energy_distance import prepare_reference, energy_u, labelings
from trial_tests import flag
from joint_reports import workbook
from reference_data import read_reference
from analysis_engine import sha

metrics = ["NMD", "Energy_distance", "Entropy_Shannon"]


def get_data(e):
    d = read_animal(e.files[0], e.reference, e.markers)
    ref = (
        read_reference(e.normal_files, d["features"])
        if e.reference == EXTERNAL
        else d["x"].loc[d["groups"] == e.reference].to_numpy(float)
    )
    if len(ref) == 0:
        raise ValueError(e.name + " 请选择健康参照 / Select Normal")
    d["reference_x"] = ref[np.isfinite(ref).all(1)]
    val, ori, keep, st, meta = select_common(d)
    d["z"] = (d["x"] - d["x"][keep].mean()) / d["x"][keep].std(ddof=1)
    h = fixed_bandwidth(int(keep.sum()), len(d["features"]))
    ref = ref[np.isfinite(ref).any(1)]
    extra = np.where(np.isfinite(ref), ref, np.nanmedian(ref, 0))
    return d, keep, h, val, extra


def analyze(e, n, progress):
    d, keep, h, v, extra = get_data(e)
    g = d["groups"].to_numpy()
    x = d["x"].to_numpy(float)
    z = d["z"].to_numpy(float)
    norm = d["reference_x"]
    ref, u, sd, msg = prepare_reference(norm)
    if ref is None:
        raise ValueError(msg)
    y = (x - u) / sd
    ref2, u2, sd2, msg = prepare_reference(extra)
    if ref2 is None:
        raise ValueError(msg)
    y2 = (x - u2) / sd2
    v2 = nmd_animal(dict(d, reference_x=extra))[0]
    rows = []
    groups = []
    people = []
    coverage = []
    raw = d["raw"]
    info = np.full(len(x), np.nan)
    ec = info.copy()
    allc = raw.columns[2:]
    for arm in e.order:
        mask = g == arm
        s = keep & mask
        for col in allc:
            coverage.append(
                dict(
                    Model=e.name,
                    Group=arm,
                    Feature=col,
                    Selected=col in d["features"],
                    Measured=raw.loc[mask, col].count(),
                    N=int(mask.sum()),
                    Coverage=raw.loc[mask, col].count() / mask.sum(),
                    Common=int(s.sum()),
                )
            )
        if s.sum() < 2:
            continue
        sh = scores(z[s], h, 16)
        info[s] = sh[:, 0]
        ed, ec[s] = energy_u(y[s], ref, True)
        ed2 = energy_u(y2[s], ref2)
        groups.append(
            dict(
                Model=e.name,
                Group=arm,
                N=int(s.sum()),
                NMD=v[s].mean(),
                Energy_distance=ed,
                Entropy_Shannon=sh[:, 0].mean(),
                Review_Shannon=sh[:, 1].mean(),
                NMD_median=v2[s].mean(),
                Energy_median=ed2,
                Normal_N=len(norm),
                Normal_median_N=len(extra),
                Bandwidth=h,
            )
        )
    for i in range(len(x)):
        miss = [f for j, f in enumerate(d["features"]) if not np.isfinite(x[i, j])]
        people.append(
            dict(
                Model=e.name,
                Group=g[i],
                ID=str(d["ids"].iloc[i]),
                Included=bool(keep[i]),
                Reason=" | ".join(miss) or ("" if keep[i] else "N < 2"),
                NMD=v[i] if keep[i] else np.nan,
                NMD_median=v2[i] if keep[i] else np.nan,
                Shannon_score=info[i],
                Energy_score=ec[i],
                ExcelRow=raw.index[i] + 2,
            )
        )
    t, b, r = e.treatment, e.comparator, e.reference
    model = e.model_group or next(
        (s for s in e.groups if s.strip().casefold() in ("model control", "model", "模型组")), None
    )
    if model == "-":
        model = None
    if t == r or b == r:
        if t == b:
            raise ValueError(e.name + " 重复分组 / Duplicate group")
    if t == NONE or b == NONE:
        raise ValueError(e.name + " 请先选择两个实验组 / Choose treatment and comparison")
    pairs = [(t, b, "Direct")]
    if model and model not in [t, b, r]:
        pairs.extend([(t, model, "Model"), (b, model, "Model")])
    if model and r in e.groups and model != r and {model, r} != {t, b}:
        pairs.append((model, r, "Reference"))
    for left, right, family in pairs:
        progress(f"{e.name}   {left} vs {right}    {n:,}")
        sel = keep & np.isin(g, [left, right])
        cls = g[sel] == left
        if min(cls.sum(), (~cls).sum()) < 2:
            raise ValueError(
                f"{e.name} {left} vs {right} 共同动物不足 / Insufficient common animals"
            )
        lab = assignments(cls, ["animal"] * len(cls), n)
        ct = lab.sum(0)
        H = evaluate(z[sel], h, lab, 16)
        data = {"Entropy_Shannon": (H[0], H[1], None)}
        if r not in (left, right):

            def distances(y, v, ref):
                ed = labelings(y[sel], ref, lab)
                return v[sel] @ lab / ct - v[sel] @ (1 - lab) / (len(cls) - ct), ed[:, 0] - ed[:, 1]

            base = distances(y, v, ref)
            alt = base if np.array_equal(norm, extra) else distances(y2, v2, ref2)
            for j in range(2):
                data[metrics[j]] = (base[j], base[j], alt[j])
        for key, (arr, high, other) in data.items():
            p, lo, hi, num = permutation_p(arr)
            rows.append(
                dict(
                    Experiment=e.name,
                    Treatment=left,
                    Comparator=right,
                    Metric=key,
                    Week=0,
                    Contrast="raw",
                    Family=family,
                    Original_statistic=arr[0],
                    Permutation_statistic=arr[0],
                    Numeric_difference=0.0,
                    P_raw=p,
                    P_MC_lower=lo,
                    P_MC_upper=hi,
                    Permutations=n,
                    Extreme_count=num,
                    Nodes_per_kernel=16384 if key == metrics[-1] else 0,
                    N_Treatment=int(cls.sum()),
                    N_Comparator=int((~cls).sum()),
                    Status="Exploratory" if n else "Estimates only",
                    Review_value=high[0],
                    Review_P=permutation_p(high)[0],
                    Review_nodes=65536 if key == metrics[-1] else 0,
                    Median_value=other[0] if other is not None else arr[0],
                    Median_P=permutation_p(other)[0] if other is not None else p,
                    Inference_source="常规",
                    Figure_scope="Animal",
                    Software_version="V1.0",
                )
            )
    centers = [
        dict(
            Model=e.name,
            Marker=f,
            Mean=d["center"][f],
            SD=d["scale"][f],
            AvailableMean=d["x"][f].mean(),
            AvailableSD=d["x"][f].std(ddof=1),
            NormalMean=u[j],
            NormalSD=sd[j],
            MedianMean=u2[j],
            MedianSD=sd2[j],
            File=str(e.files[0]),
            SHA256=sha(e.files[0]),
        )
        for j, f in enumerate(d["features"])
    ]
    return rows, groups, people, coverage, centers


def calculate(active, n, progress):
    output = [analyze(e, n, progress) for e in active]
    tables = [[v for x in output for v in x[j]] for j in range(5)]
    rows = tables[0]

    def adjust(part, label, key, new):
        for z, p in zip(part, holm([v[key] for v in part])):
            z[new] = float(p)
            z[label] = len(part)

    for fam in ["Direct", "Model", "Reference"]:
        part = [r for r in rows if r["Family"] == fam]
        for key, new in [
            ("P_raw", "P_Holm"),
            ("P_MC_lower", "P_Holm_MC_lower"),
            ("P_MC_upper", "P_Holm_MC_upper"),
            ("Review_P", "Review_Holm"),
            ("Median_P", "Median_Holm"),
        ]:
            adjust(part, "Family_size", key, new)
    allrows = [r for r in rows if r["Family"] != "Reference"]
    adjust(allrows, "Combined_N", "P_raw", "Combined_Holm")
    adjust(allrows, "Combined_N", "Review_P", "Combined_Review")
    for r in rows:
        p = r["P_Holm"]
        r.update(
            Initial_P_Holm=p,
            Annotation=stars(p),
            Caution=flag(p, r["Review_Holm"]),
            RawFlag=flag(r["P_raw"], r["Review_P"]),
            CombinedFlag=flag(r.get("Combined_Holm", np.nan), r.get("Combined_Review", np.nan)),
        )
        if r["Caution"]:
            r["Annotation"] = f"p={p:.4g}†"
    return tables


def use(r, rows, n):
    tests = [dict(v) for v in rows if v["Experiment"] == r["name"] and v["Family"] == "Direct"]
    want = {"Shannon": metrics[-1], "Energy": metrics[1]}.get(r.get("selected_method"))
    tests = [t for t in tests if t["Metric"] in (metrics[0], want)]
    if not tests:
        raise ValueError(r["name"] + " Missing comparisons")
    r.update(
        comparisons=tests,
        comparisons_all=tests,
        comparisons_visit=[],
        permutation_numeric_checks=tests,
        inference_settings=dict(
            permutations=n, scope="Holm within question", primary_nodes=16384, review_nodes=65536
        ),
    )


def export(target, tables, en):
    names = [
        ("检验与复核", "Comparisons"),
        ("共同动物组值", "Group values"),
        ("动物名单", "Animal roster"),
        ("指标覆盖率", "Coverage"),
        ("尺度与来源", "Scales"),
    ]
    tables = list(tables)
    names.append(("分组与校正", "Families"))
    fam = []
    for label, rule, goal in [
        ("Direct", "Treatment vs comparator", 9),
        ("Model", "Both vs disease control", 18),
        ("Reference", "Model vs Normal, Shannon only", 3),
    ]:
        applied = [v for v in tables[0] if v["Family"] == label]
        fam.append(
            dict(
                Family=label,
                Comparison=rule,
                Models=", ".join(dict.fromkeys(r["Experiment"] for r in applied)),
                Tests=len(applied),
                ProjectSize=goal,
                Scope=("Selected experiments only" if len(applied) != goal else "Project size"),
                Method="Holm",
                Check="Review both P values. A crossing at 0.05 is borderline.",
            )
        )
    tables.append(fam)
    workbook(
        target / ("Animal_statistics.xlsx" if en else "动物三指标_检验与核查.xlsx"),
        [(a, b, pd.DataFrame(q)) for (a, b), q in zip(names, tables)],
        "en" if en else "zh",
    )
