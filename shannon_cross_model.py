from dataclasses import asdict, dataclass
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd
from scipy.stats import beta, norm, rankdata
from threadpoolctl import threadpool_limits
from animal_inputs import read_animal, nmd_animal
from animal_cohort import select_common, selection_reason
from entropy_methods import fixed_bandwidth, shannon_animal
from entropy_resampling import weighted_entropy
from comparison_statistics import entropy_labelings, holm
from experiment_config import NONE, EXTERNAL, VERSION
from clinical_inputs import InputSelectionError


@dataclass(frozen=True)
class Settings:
    permutations: int = 19999
    bootstrap: int = 5000
    permutation_power: int = 14
    bootstrap_power: int = 11
    bootstrap_reps: int = 4
    allocation_seed: int = 20261112
    bootstrap_seed: int = 20261111


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def permutation_probability(values):
    v = np.asarray(values, float)
    if v.ndim != 1 or len(v) < 2 or not np.isfinite(v).all():
        raise ValueError("Invalid permutation statistics")
    extreme = int(np.sum(np.abs(v[1:]) >= abs(v[0]) - 1e-12))
    n = len(v) - 1
    low = 0.0 if extreme == 0 else float(beta.ppf(0.025, extreme, n - extreme + 1))
    high = 1.0 if extreme == n else float(beta.ppf(0.975, extreme + 1, n - extreme))
    return (extreme + 1) / (n + 1), extreme, low, high


def directional_scores(values):
    v = np.asarray(values, float)
    if not np.isfinite(v).all():
        raise ValueError("Nonfinite model statistics")
    return norm.ppf((rankdata(v, method="average") - 0.5) / len(v))


def joint_results(names, scores):
    z = np.asarray(scores, float)
    if z.ndim != 2 or len(names) != len(z) or len(names) < 2:
        raise ValueError("At least two independent models are required")
    subsets = [("All", list(range(len(names))))]
    subsets += [
        ("Drop " + name, [i for i in range(len(names)) if i != j]) for j, name in enumerate(names)
    ]
    rows = []
    for name, indices in subsets:
        t = z[indices].sum(axis=0) / np.sqrt(len(indices))
        pv, count, lo, hi = permutation_probability(t)
        rows.append(
            dict(
                Analysis=name,
                Models="; ".join(names[i] for i in indices),
                K=len(indices),
                Statistic=float(t[0]),
                P_joint_two_sided=pv,
                Extreme_count=count,
                P_MC_low=lo,
                P_MC_high=hi,
                Role="Overall exploratory" if name == "All" else "Leave-one-model-out sensitivity",
            )
        )
    return pd.DataFrame(rows)


def prepare(experiments):
    selected = [e for e in experiments if e.enabled]
    if len(selected) < 2:
        raise InputSelectionError("Select at least two animal models / 请至少选择两个动物模型。")
    prepared, hashes, names, inputs, contents = [], {}, set(), set(), set()
    for e in selected:
        e.validate()
        if e.kind != "animal" or len(e.files) != 1:
            raise InputSelectionError(
                e.name + ": select one animal workbook / 请选择动物分组工作簿。"
            )
        path = str(Path(e.files[0]).resolve())
        digest = file_hash(path)
        if e.name in names or path in inputs or digest in contents:
            raise InputSelectionError(
                "Duplicate model or workbook / 同一模型或工作簿不能重复纳入。"
            )
        names.add(e.name)
        inputs.add(path)
        contents.add(digest)
        if e.treatment == NONE or e.comparator == NONE or e.reference == NONE:
            raise InputSelectionError(
                e.name
                + ": select treatment, comparator and Normal / 请指定治疗组、比较组和正常参照。"
            )
        if e.reference in (e.treatment, e.comparator):
            raise InputSelectionError(
                e.name
                + ": Normal must be separate from the treatment comparison / 正常组应与治疗比较组分开。"
            )
        d = read_animal(path, e.reference, e.markers)
        if e.reference == EXTERNAL:
            from reference_data import read_reference

            d["reference_x"] = read_reference(e.normal_files, d["features"])
        nmd, original_nmd, keep, status, normal = select_common(d)
        h = fixed_bandwidth(int(keep.sum()), len(d["features"]))
        mask = keep & d["groups"].isin([e.comparator, e.treatment]).to_numpy()
        x = d["z"].loc[mask].to_numpy(float)
        label = d["groups"].loc[mask].eq(e.comparator).to_numpy()
        if min(int(label.sum()), int((~label).sum())) < 2:
            raise InputSelectionError(
                e.name
                + ": each arm needs at least two common records / 每个比较组至少需要两个共同纳入个体。"
            )
        if not np.isfinite(x).all():
            raise InputSelectionError(e.name + ": nonfinite standardized values / 标准化数值无效。")
        for file in [path, *e.normal_files]:
            hashes[str(Path(file).resolve())] = file_hash(file)
        prepared.append((e, d, nmd, original_nmd, keep, h, mask, x, label))
    return prepared, hashes


def run_cross_model(experiments, destination, progress=print, language="zh", settings=None):
    settings = settings or Settings()
    if settings.permutations < 19 or settings.bootstrap < 20 or settings.bootstrap_reps < 2:
        raise ValueError("Insufficient resampling settings")
    en = language == "en"
    msg = lambda zh, eng: progress(eng if en else zh)
    prepared, hashes = prepare(experiments)
    out = Path(destination)
    out.mkdir(parents=True, exist_ok=True)
    if (out / "Shannon_cross_model.xlsx").exists():
        raise InputSelectionError("Choose an empty output folder / 请选择新的结果目录。")
    config = dict(
        version=VERSION,
        settings=asdict(settings),
        language=language,
        models=[e.record() for e, *_ in prepared],
        input_sha256=hashes,
        contrast="Comparator minus treatment",
        point_method="KDE 16384, review 65536 per kernel",
        fixed=[
            "panel",
            "pooled-experiment center and SD",
            "bandwidth",
            "Normal reference",
            "common inclusion",
        ],
        bootstrap="Within-arm whole-animal multinomial resampling; weighted KDE; percentile 95% interval",
        combination="Equal-weight directional rank-normal Stouffer; empirical joint permutation calibration",
        score="Phi^-1((rank(delta)-0.5)/(B+1)); observed allocation included",
        null="Exchangeability of whole-animal group labels within each independent model",
        multiplicity="Holm across individual-model Shannon comparisons; leave-one-model-out is sensitivity analysis",
        status="running",
    )
    write_config = lambda: (out / "analysis_config.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2), "utf-8"
    )
    write_config()
    results, records, panels, numeric, boot_rows, zs, deltas = [], [], [], [], [], [], []
    from dual_entropy import evaluate, scores
    from trial_tests import flag

    high_z = []
    high_delta = []
    with threadpool_limits(limits=4):
        for mi, (e, d, nmd, raw_nmd, keep, h, mask, x, label) in enumerate(prepared):
            msg(
                f"{e.name}：共同个体 {int(label.sum())}/{int((~label).sum())}，计算Shannon熵和探索性区间。",
                f"{e.name}: {int(label.sum())}/{int((~label).sum())} common records; Shannon estimates and exploratory intervals.",
            )
            arms = []
            for gi, (group, select) in enumerate([(e.comparator, label), (e.treatment, ~label)]):
                xx = x[select]
                n = len(xx)
                estimate, point_se = scores(xx, h, 16)[:, 0].mean(), np.nan
                rng = np.random.default_rng(settings.bootstrap_seed + 100 * mi + gi)
                counts = rng.multinomial(n, np.ones(n) / n, size=settings.bootstrap)
                weights = np.vstack([np.ones((1, n)) / n, counts / n])
                val, numse = weighted_entropy(
                    xx, h, weights, settings.bootstrap_power, settings.bootstrap_reps
                )
                subset = np.unique(
                    np.r_[
                        0, 1 + np.arange(0, settings.bootstrap, max(1, settings.bootstrap // 128))
                    ]
                )
                high, _ = weighted_entropy(
                    xx, h, weights[subset], settings.bootstrap_power + 3, settings.bootstrap_reps
                )
                errors = high - val[subset]
                numeric.append(
                    dict(
                        Model=e.name,
                        Stage="Bootstrap",
                        Group=group,
                        Production_estimate=estimate,
                        Point_numeric_SE=point_se,
                        Low_resolution_estimate=val[0],
                        Validation_n=len(subset),
                        Validation_max_abs_error=float(abs(errors).max()),
                        Validation_RMSE=float(np.sqrt(np.mean(errors**2))),
                    )
                )
                arms.append((estimate, val[1:]))
                msg(
                    f"{e.name} {group}：区间重抽样完成。", f"{e.name} {group}: bootstrap completed."
                )
            draws = arms[0][1] - arms[1][1]
            low, high = np.quantile(draws, [0.025, 0.975])
            boot_rows.extend(
                dict(
                    Model=e.name,
                    Replicate=i + 1,
                    H_comparator=float(a),
                    H_treatment=float(b),
                    DeltaH=float(a - b),
                )
                for i, (a, b) in enumerate(zip(arms[0][1], arms[1][1]))
            )
            rng = np.random.default_rng(settings.allocation_seed + 1009 * mi)
            assignments = np.empty((len(x), settings.permutations + 1), float)
            assignments[:, 0] = label
            for b in range(1, settings.permutations + 1):
                assignments[:, b] = rng.permutation(label)
            msg(
                f"{e.name}：开始 {settings.permutations:,} 次组标签置换，耗时可能较长。",
                f"{e.name}: starting {settings.permutations:,} label permutations; this stage may take several minutes.",
            )
            dd, review = evaluate(x, h, assignments, 16)
            indices = np.arange(len(dd))
            err = review - dd
            high_z.append(directional_scores(review))
            high_delta.append(review)
            delta = arms[0][0] - arms[1][0]
            numeric.append(
                dict(
                    Model=e.name,
                    Stage="Permutation",
                    Group=e.comparator + " - " + e.treatment,
                    Production_estimate=delta,
                    Low_resolution_estimate=dd[0],
                    Validation_n=len(indices),
                    Validation_max_abs_error=float(abs(err).max()),
                    Validation_RMSE=float(np.sqrt(np.mean(err**2))),
                )
            )
            pv, count, plo, phi = permutation_probability(dd)
            z = directional_scores(dd)
            zs.append(z)
            deltas.append(dd)
            results.append(
                dict(
                    Model=e.name,
                    Comparator=e.comparator,
                    Treatment=e.treatment,
                    N_comparator=int(label.sum()),
                    N_treatment=int((~label).sum()),
                    Dimension=x.shape[1],
                    Bandwidth_n=int(keep.sum()),
                    Bandwidth=h,
                    H_comparator=arms[0][0],
                    H_treatment=arms[1][0],
                    DeltaH=delta,
                    ReviewDelta=review[0],
                    ReviewP=permutation_probability(review)[0],
                    CI_low=float(low),
                    CI_high=float(high),
                    CI_type="Exploratory bootstrap percentile 95%",
                    P_raw=pv,
                    Permutation_extreme=count,
                    P_MC_low=plo,
                    P_MC_high=phi,
                    Directional_Z=float(z[0]),
                    Permutations=settings.permutations,
                    Bootstrap=settings.bootstrap,
                )
            )
            for i, idx in enumerate(d["x"].index):
                full = bool(d["complete"].iloc[i])
                reason = selection_reason(full, raw_nmd[i], keep[i])
                records.append(
                    dict(
                        Model=e.name,
                        Group=d["groups"].iloc[i],
                        Sample_ID=str(d["ids"].iloc[i]),
                        Source_file=str(Path(e.files[0]).resolve()),
                        Excel_row=int(idx) + 2,
                        Included_common=bool(keep[i]),
                        Included_comparison=bool(mask[i]),
                        NMD=nmd[i],
                        Selection_reason=reason,
                        Missing_features="; ".join(d["x"].columns[d["x"].iloc[i].isna()]),
                    )
                )
            for f in d["features"]:
                panels.append(
                    dict(
                        Model=e.name,
                        Feature=f,
                        Center=float(d["center"][f]),
                        Scale=float(d["scale"][f]),
                        Bandwidth=h,
                    )
                )
            pd.DataFrame(results).to_csv(
                out / "model_results.csv", index=False, encoding="utf-8-sig"
            )
            msg(
                f"{e.name}：熵差 {delta:.6g}，原始P值 {pv:.6g}。",
                f"{e.name}: entropy difference {delta:.6g}, raw P {pv:.6g}.",
            )
    for row, pv in zip(results, holm([r["P_raw"] for r in results])):
        row["P_Holm"] = float(pv)
    for row, rv in zip(results, holm([r["ReviewP"] for r in results])):
        row.update(
            ReviewHolm=rv,
            RawFlag=flag(row["P_raw"], row["ReviewP"]),
            Threshold=flag(row["P_Holm"], rv),
        )
    models = pd.DataFrame(results)
    joint = joint_results(list(models.Model), zs)
    joint["ReviewP"] = joint_results(list(models.Model), high_z).P_joint_two_sided
    joint["Threshold"] = [flag(a, b) for a, b in zip(joint.P_joint_two_sided, joint.ReviewP)]
    if any(file_hash(p) != digest for p, digest in hashes.items()):
        raise RuntimeError("Input changed during analysis / 分析期间输入文件发生变化。")
    from shannon_cross_outputs import export_results

    export_results(
        out,
        models,
        joint,
        pd.DataFrame(records),
        pd.DataFrame(panels),
        pd.DataFrame(numeric),
        pd.DataFrame(boot_rows),
        settings,
        en,
    )
    np.savez_compressed(
        out / "permutation_statistics.npz",
        delta=np.asarray(deltas),
        review_z=np.asarray(high_z),
        review_delta=np.asarray(high_delta),
        z=np.asarray(zs),
        models=models.Model.to_numpy(str),
    )
    config.update(status="completed", input_unchanged=True)
    write_config()
    msg("Shannon跨模型比较完成。", "Shannon cross-model comparison completed.")
    return out
