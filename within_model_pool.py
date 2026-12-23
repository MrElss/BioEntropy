from pathlib import Path
import hashlib
import json

import numpy as np
import openpyxl
import pandas as pd

REPLICATES = 20000
SEEDS = {"DB": 20261112, "KK-ay": 20261215, "地鼠": 20261318}


def effects(a, b, sign):
    def summary(x):
        n = np.isfinite(x).sum(axis=-2)
        mean = np.nansum(x, axis=-2) / n
        var = np.nansum((x - np.expand_dims(mean, -2)) ** 2, axis=-2) / (n - 1)
        return n, mean, var

    with np.errstate(divide="ignore", invalid="ignore"):
        na, ma, va = summary(a)
        nb, mb, vb = summary(b)
        df = na + nb - 2
        sd = np.sqrt(((na - 1) * va + (nb - 1) * vb) / df)
        value = (1 - 3 / (4 * df - 1)) * (ma - mb) / sd * sign
        return np.where((na >= 2) & (nb >= 2) & (sd > 0) & np.isfinite(value), value, np.nan)


def read_rows(path, sheet=None):
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return list((book[sheet] if sheet else book.active).values)
    finally:
        book.close()


def read_wide(path, engine):
    rows = read_rows(path)
    if not rows or len(rows[0]) < 3:
        raise ValueError("Reference workbook requires group, animal ID and marker columns")
    columns = {}
    for i, header in enumerate(rows[0][2:], 2):
        if header is None:
            continue
        marker = engine.canonical_endpoint(header)
        if marker in columns:
            raise ValueError(f"Duplicate reference marker: {marker}")
        columns[marker] = i
    groups = {}
    for number, row in enumerate(rows[1:], 2):
        if row[0] is None:
            continue
        if row[1] is None:
            if any(engine.coerce_value(v)[0] is not None for v in row[2:]):
                raise ValueError(f"Missing animal ID at reference row {number}")
            continue
        arm = engine.canonical_group(row[0])
        records = groups.setdefault(arm, [])
        sid = str(row[1])
        if any(r["ID"] == sid for r in records):
            raise ValueError(f"Duplicate animal ID: {arm}/{sid}")
        records.append(
            {
                "ID": sid,
                "Excel_row": number,
                **{m: engine.coerce_value(row[i])[0] for m, i in columns.items()},
            }
        )
    return groups, columns


def _bound_file(root, name, expected_hash):
    path = (root / name).resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError("Animal ID link references an unavailable file within the input directory")
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
        raise ValueError(f"Animal ID link requires reconfirmation: file changed ({path.name})")
    return path


def _add_confirmed_marker(root, reference, endpoint, marker, arms, groups, engine):
    config = root / "part2_animal_id_links.json"
    if not config.exists():
        raise ValueError(f"Animal IDs unavailable for {marker}; supply a verified ID link")
    data = json.loads(config.read_text(encoding="utf-8-sig"))
    if data.get("schema") != 1:
        raise ValueError("Unsupported animal ID link schema")
    matches = [
        r
        for r in data.get("links", [])
        if (root / r.get("endpoint_file", "")).resolve() == endpoint.resolve()
    ]
    if len(matches) != 1:
        raise ValueError(f"Exactly one confirmed animal ID link required for {marker}")
    link = matches[0]
    if link.get("mode") != "group_row_order_preserve_missing" or not link.get("confirmation"):
        raise ValueError("Animal ID link requires confirmed groupwise order with missing positions")
    _bound_file(root, link["endpoint_file"], link["endpoint_sha256"])
    if _bound_file(root, link["reference_file"], link["reference_sha256"]) != reference.resolve():
        raise ValueError("Animal ID link reference differs from the selected reference workbook")
    rows = read_rows(endpoint)
    headers = [engine.canonical_group(v) if v is not None else "" for v in rows[0]]
    for arm in arms:
        if arm not in link.get("groups", []) or headers.count(arm) != 1:
            raise ValueError(f"Unconfirmed or ambiguous group in animal ID link: {arm}")
        column = headers.index(arm)
        values = [engine.coerce_value(row[column])[0] for row in rows[1:]]
        records = groups[arm]
        if len(values) < len(records) or any(v is not None for v in values[len(records) :]):
            raise ValueError(f"Animal ID link row count mismatch: {arm}/{marker}")
        for i, record in enumerate(records):
            record[marker] = values[i]


def calculate(root, model, items, files, engine):
    root = Path(root).resolve()
    panel = [item.metric for item in items]
    points = np.asarray([item.htd_vs_pm.g for item in items])
    seed = SEEDS.get(model, 20261112)
    result = dict(
        Model=model,
        K=len(panel),
        Pooled_G=float(points.mean()),
        CI_low=np.nan,
        CI_high=np.nan,
        Bootstrap_total=REPLICATES,
        Bootstrap_valid=0,
        Invalid_fraction=np.nan,
        Seed=seed,
        Weight="1/K",
        Status="point_only",
        Reason="",
        N_HTD=0,
        N_PM=0,
        Panel="; ".join(panel),
        Interval="Exploratory 95% percentile bootstrap",
        Reference_file="",
        Reference_sha256="",
    )
    checks, ledger = [], []
    try:
        if len(set(panel)) != len(panel) or len(files) != len(panel):
            result["Pooled_G"] = np.nan
            raise ValueError("Duplicate or uncomputable key marker; fixed panel cannot be pooled")
        doses = {item.htd_label for item in items}
        if len(doses) != 1:
            raise ValueError("Key markers use different treatment arms")
        dose = doses.pop()
        result["HTD_arm"] = dose
        arms = [dose, "PM"]
        folder = engine._optional_subdir(str(root), "4")
        if not folder:
            raise ValueError("Animal ID reference workbook missing (input section 4)")
        token = {"DB": "DB", "KK-ay": "KK", "地鼠": "地鼠"}.get(model, model)
        candidates = [
            p
            for p in Path(folder).glob("*.xlsx")
            if not p.name.startswith("~$") and token.casefold() in p.stem.casefold()
        ]
        if len(candidates) != 1:
            raise ValueError(f"Expected one animal ID reference workbook for {model}")
        reference = candidates[0]
        result.update(
            Reference_file=str(reference),
            Reference_sha256=hashlib.sha256(reference.read_bytes()).hexdigest(),
        )
        groups, columns = read_wide(reference, engine)
        if any(arm not in groups for arm in arms):
            raise ValueError("Treatment or PM group absent from animal ID reference")
        for item in items:
            marker = item.metric
            endpoint = Path(files[marker])
            basis = "Animal ID reference workbook"
            if marker not in columns:
                _add_confirmed_marker(root, reference, endpoint, marker, arms, groups, engine)
                basis = "Hash-bound user-confirmed group row order; missing positions preserved"
            observed, _ = engine.read_groups(
                str(endpoint),
                sheet="KIM-1" if model == "DB" and marker == "KIM-1" else None,
                model=model,
                endpoint=marker,
            )
            for arm in arms:
                actual = np.asarray(engine._finite(observed.get(arm, [])), dtype=float)
                linked = np.asarray(
                    [r[marker] for r in groups[arm] if r.get(marker) is not None], dtype=float
                )
                linked = linked[np.isfinite(linked)]
                match = len(actual) == len(linked) and np.allclose(
                    np.sort(actual), np.sort(linked), rtol=1e-10, atol=1e-10
                )
                checks.append(
                    dict(
                        Model=model,
                        Marker=marker,
                        Group=arm,
                        N_endpoint=len(actual),
                        N_reference=len(linked),
                        Match=bool(match),
                        Mapping_basis=basis,
                        Endpoint_file=str(endpoint),
                        Endpoint_sha256=hashlib.sha256(endpoint.read_bytes()).hexdigest(),
                    )
                )
                if not match:
                    raise ValueError(
                        f"Endpoint values differ from animal ID reference: {marker}/{arm}"
                    )
        arrays = []
        for arm in arms:
            records = groups[arm]
            x = np.asarray(
                [[np.nan if r.get(m) is None else r[m] for m in panel] for r in records],
                dtype=float,
            )
            mask = np.isfinite(x).any(axis=1)
            for i, r in enumerate(records):
                ledger.append(
                    dict(
                        Model=model,
                        Group=arm,
                        Animal_ID=r["ID"],
                        Reference_row=r["Excel_row"],
                        Included=bool(mask[i]),
                        Observed_markers=int(np.isfinite(x[i]).sum()),
                        **{m: x[i, j] for j, m in enumerate(panel)},
                    )
                )
            arrays.append(x[mask])
        a, b = arrays
        sign = np.asarray(
            [1 if item.direction_basis.startswith("higher_better") else -1 for item in items]
        )
        if not np.allclose(effects(a, b, sign), points, rtol=1e-12, atol=1e-12):
            raise ValueError("Linked-animal g differs from original endpoint g")
        rng = np.random.default_rng(seed)
        ia = rng.integers(len(a), size=(REPLICATES, len(a)))
        ib = rng.integers(len(b), size=(REPLICATES, len(b)))
        draws = effects(a[ia], b[ib], sign)
        valid = np.isfinite(draws).all(axis=1)
        result.update(
            Bootstrap_valid=int(valid.sum()),
            Invalid_fraction=float(1 - valid.mean()),
            N_HTD=len(a),
            N_PM=len(b),
        )
        from g_policy import within_checks

        qa = within_checks(
            model,
            panel,
            points,
            draws,
            np.isfinite(a[ia]).sum(axis=1),
            np.isfinite(b[ib]).sum(axis=1),
        )
        result.update(qa)
        if not qa["Ready"]:
            raise ValueError("CI held for review. Minimum 19800 valid. " + qa["Failure"])
        low, high = np.quantile(draws[valid].mean(axis=1), [0.025, 0.975])
        result.update(
            CI_low=float(low),
            CI_high=float(high),
            Status="exploratory_bootstrap",
            Reason="Whole-animal resampling within arm; fixed directions and panel; valid replicates only; coverage not validated",
        )
    except (ValueError, KeyError, OSError, TypeError, IndexError) as error:
        result["Reason"] = str(error)
    return result, checks, ledger


def export_tables(directory, result):
    directory = Path(directory)
    for key, name in [
        ("part2_pools", "gvalue_part2_within_model_pooled"),
        ("part2_pool_checks", "gvalue_part2_id_checks"),
        ("part2_pool_ledger", "gvalue_part2_animal_ledger"),
    ]:
        records = result.get(key, [])
        if isinstance(records, dict):
            records = list(records.values())
        if records:
            pd.DataFrame(records).to_csv(
                directory / (name + ".csv"), index=False, encoding="utf-8-sig", na_rep="NA"
            )


def method_text(english=False):
    if english:
        return (
            "Part 2: equal-weight pooled G of the selected key markers\n\n"
            "G = (g1 + ... + gK) / K. Each marker has a separate g, direction and analytical interval. "
            "Positive effects favor HTD1801 under the specified marker directions. The panel is fixed by the workbooks in input section 2.\n\n"
            "The exploratory 95% percentile interval uses 20,000 within-arm bootstrap replicates of whole animals, preserving marker association and missing positions. "
            "Each marker retains its available observations. Directions and the K-marker panel stay fixed in every replicate. "
            "A replicate is valid only if all marker effects are computable. Release requires 19,800 valid draws and identified failures. Coverage remains unverified.\n\n"
            "Animal linkage uses the ID workbook in section 4, with endpoint values checked. Additional confirmed links are stored in part2_animal_id_links.json and bound to file hashes. "
            "When linkage cannot be verified, the point estimate is retained and its interval is NA with a reason. "
            "The workbook includes the linkage checks, animal ledger, panel, seed and interval status. "
            "Pooled G summarizes these selected markers within a model; biological interpretation depends on their directions and selection."
        )
    return (
        "Part 2：各模型关键指标的等权pooled G\n\n"
        "G = (g1 + … + gK) / K。各指标分别报告 g、效应方向和近似区间。正值按既定指标方向有利于HTD1801。关键指标由输入目录第2部分的工作簿确定。\n\n"
        "探索性95%百分位区间：组内整只动物有放回抽样20,000次，各指标及缺失位置一起移动，保留指标关联。各指标使用自身有效记录。每次保持固定方向和K项指标；仅全部指标可计算的重复用于区间，同时报告有效次数和总次数。有效次数至少 19,800 且失败原因明确时展示区间。区间的小样本覆盖率尚未验证。\n\n"
        "动物对应关系来自第4部分的带ID总表，逐项核对指标数值；另行确认的对应关系记录在part2_animal_id_links.json，并核验文件指纹。对应关系未通过时保留点估计，区间写NA并列出原因。结果表同时保存核对记录、动物清单、指标面板、随机种子和区间状态。pooled G概括本模型所选指标的平均标准化效应；生物学解释需结合指标选择及方向。"
    )


def save_figure(result, path):
    import matplotlib.pyplot as plt
    from localization import LANGUAGE

    english = LANGUAGE.get() == "en"
    models = list(result.get("part2_within_points", {}))
    if not models:
        return
    count = len(models)
    fig, axes = plt.subplots(1, count, figsize=(6.4 * count, 8.7), squeeze=False)
    fig.subplots_adjust(left=0.08, right=0.98, top=0.78, bottom=0.28, wspace=0.55)
    fig.text(
        0.035,
        0.94,
        "Figure part2 · Key-marker g and within-model pooled G"
        if english
        else "Figure part2 · 关键指标g与模型内pooled G",
        fontsize=22,
        weight="bold",
        color="#243746",
    )
    fig.text(
        0.035,
        0.89,
        "HTD1801 vs PM | Positive values favor HTD1801 under the specified directions"
        if english
        else "HTD1801 vs PM | 正值表示按既定指标方向有利于HTD1801",
        fontsize=12,
        color="#586B7C",
    )
    preferred = {
        "DB": ["HbA1c", "ITT-AUC", "UACR", "KIM-1", "GFR"],
        "KK-ay": ["Body weight", "ITT-AUC", "LDL-c", "OGTT-AUC", "PTT-AUC"],
        "地鼠": ["Body weight", "AST", "LDL-c", "Liver TG"],
    }
    bounds = [0.0]
    for model in models:
        bounds.extend(
            v
            for p in result["part2_within_points"][model]
            for v in [p["lo"], p["hi"]]
            if np.isfinite(v)
        )
        pool = result["part2_pools"][model]
        bounds.extend(
            v for v in [pool["Pooled_G"], pool["CI_low"], pool["CI_high"]] if np.isfinite(v)
        )
    span = max(max(bounds) - min(bounds), 1)
    for ax, model in zip(axes[0], models):
        points = result["part2_within_points"][model]
        order = preferred.get(model, [])
        points = sorted(
            points, key=lambda p: order.index(p["metric"]) if p["metric"] in order else len(order)
        )
        n = len(points)
        ax.axvline(0, ls="--", lw=1, color="#758592")
        labels = []
        for y, p in zip(range(n, 0, -1), points):
            ax.plot([p["lo"], p["hi"]], [y, y], color="#96A7B5", lw=1.6)
            ax.plot(p["g"], y, "o", ms=6, color="#456C8B")
            ax.annotate(
                f"{p['g']:.2f} [{p['lo']:.2f}, {p['hi']:.2f}]",
                (p["g"], y),
                xytext=(0, 11),
                textcoords="offset points",
                ha="center",
                fontsize=9,
            )
            labels.append(f"{p['metric']}\n(n={p['n_htd']}/{p['n_pm']})")
        p = result["part2_pools"][model]
        value, low, high = p["Pooled_G"], p["CI_low"], p["CI_high"]
        if np.isfinite(value):
            ax.plot(value, 0, "D", ms=9, color="#244D6D")
            if np.isfinite(low) and np.isfinite(high):
                ax.plot([low, high], [0, 0], "--", lw=2, color="#244D6D")
                label = f"{value:.2f} [{low:.2f}, {high:.2f}]"
            else:
                label = f"{value:.2f} [CI: NA]"
            ax.annotate(
                label,
                (value, 0),
                xytext=(0, 13),
                textcoords="offset points",
                ha="center",
                fontsize=10,
                weight="bold",
            )
        else:
            ax.text(0.5, 0.08, "Pooled G: NA", transform=ax.transAxes, ha="center")
        labels.append(f"pooled G\n(K={p['K']})")
        ax.set_yticks(list(range(n, 0, -1)) + [0], labels)
        ax.set_ylim(-0.65, n + 0.8)
        ax.set_xlim(min(bounds) - 0.12 * span, max(bounds) + 0.12 * span)
        title = "Hamster" if english and model == "地鼠" else model
        dose = p.get("HTD_arm", "HTD1801")
        ax.set_title(title + " · " + dose, fontsize=16, weight="bold", pad=20)
        ax.set_xlabel("Hedges’ g / pooled G", labelpad=13)
        ax.axhline(0.52, lw=0.7, color="#E2E8ED")
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0, pad=7, labelsize=10)
    notes = (
        [
            "Circles: original endpoint g and approximate 95% intervals. Diamonds: equal-weight mean of fixed marker effects.",
            "Dashed intervals: exploratory 95% whole-animal bootstrap intervals (20,000 replicates; coverage not validated).",
            "n = HTD1801 / PM available observations; animal linkage, missing positions and any NA reasons are recorded in the workbook.",
        ]
        if english
        else [
            "圆点与实线：各指标 g 及近似95%区间。菱形：固定关键指标g的等权平均。",
            "菱形虚线：探索性95%区间（20,000次整只动物重抽样；覆盖率尚未验证）。",
            "n为HTD1801 / PM有效个体数；动物对应、缺失位置及NA原因见结果表。",
        ]
    )
    for y, note in zip([0.19, 0.14, 0.09], notes):
        fig.text(0.035, y, note, fontsize=11, color="#526879")
    counts = "; ".join(
        f"{'Hamster' if english and m == '地鼠' else m}: {result['part2_pools'][m]['Bootstrap_valid']:,}/20,000"
        for m in models
    )
    fig.text(
        0.035,
        0.045,
        ("Valid replicates: " if english else "有效重抽样次数：") + counts,
        fontsize=10,
        color="#526879",
    )
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)
