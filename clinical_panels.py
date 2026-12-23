import copy
import json
from pathlib import Path

from clinical_inputs import InputSelectionError


def select_panel(profile, files, tables):
    from clinical_patient_ids import LAB_NAMES, family, marker_columns
    from input_scales import split_header

    markers = [marker_columns(table[0], file) for file, table in zip(files, tables, strict=True)]
    baseline = set(markers[0])
    scales = [
        {name: split_header(table[0][j])[1] for name, j in columns.items()}
        for table, columns in zip(tables, markers, strict=True)
    ]
    differences = []
    for file, columns in zip(files[1:], markers[1:], strict=True):
        missing = [name for name in LAB_NAMES if name in baseline and name not in columns]
        extra = [name for name in LAB_NAMES if name not in baseline and name in columns]
        if missing or extra:
            differences.append(
                f"{Path(file).name}：缺少：{'、'.join(missing) or '无'}；"
                f"多出：{'、'.join(extra) or '无'}"
            )
    if differences:
        raise InputSelectionError(
            f"各访视指标列不一致（以{Path(files[0]).name}为准）。"
            "请统一保留的指标列后计算：\n" + "\n".join(differences)
        )
    for file, scale in zip(files[1:], scales[1:], strict=True):
        changes = [
            f"{name}（0W: {scales[0][name]}；本文件: {scale[name]}）"
            for name in LAB_NAMES
            if name in baseline and scales[0][name] != scale[name]
        ]
        if changes:
            raise InputSelectionError(
                f"{Path(file).name}：各访视输入尺度不一致，请统一对应指标：" + "、".join(changes)
            )
    selected = copy.deepcopy(profile)
    for key in ("features", "entropy_features"):
        selected[key] = [feature for feature in profile[key] if family(feature) in baseline]
    pairs = [
        (feature, reference)
        for feature, reference in zip(
            profile["nmd_features"], profile["normal_features"], strict=True
        )
        if family(feature) in baseline
    ]
    selected["nmd_features"] = [feature for feature, _ in pairs]
    selected["normal_features"] = [reference for _, reference in pairs]
    features = selected["features"].copy()
    headers = tables[0][0]
    for name in LAB_NAMES:
        if name in baseline and not any(family(feature) == name for feature in features):
            features.append(str(headers[markers[0][name]]).strip())
    config = json.loads(Path(__file__).with_name("clinical_entropy_scale.json").read_text("utf-8"))
    indices = [i for i, name in enumerate(config["features"]) if name in baseline]
    if not indices:
        raise InputSelectionError("保留的列中没有可用熵指标，请至少保留一项既定熵面板指标。")
    if len(indices) < len(config["features"]):
        config["excluded_features"] = [name for name in config["features"] if name not in baseline]
        for key in ("features", "center", "scale", "units"):
            config[key] = [config[key][i] for i in indices]
    selection = {
        "available_markers": [name for name in LAB_NAMES if name in baseline],
        "omitted_markers": [name for name in LAB_NAMES if name not in baseline],
        "visit_columns": "same recognized markers in every visit",
        "entropy_features": config["features"],
        "nmd_features": selected["nmd_features"],
        "entropy_scale": "retained fixed centers, standard deviations and bandwidth",
        "input_scales": scales[0],
        "input_values": "as supplied",
    }
    return selected, features, config, selection


def panel_rows(data, profile, method):
    from clinical_patient_ids import family

    available = set(data["panel_selection"]["available_markers"])
    config = json.loads(Path(__file__).with_name("clinical_entropy_scale.json").read_text("utf-8"))
    panels = [("NMD", [family(feature) for feature in profile["nmd_features"]])]
    if method == "Energy":
        panels.append(("Energy", panels[0][1]))
        panels.append(("Common-sample eligibility", config["features"]))
    elif method != "none":
        panels.append((method, config["features"]))
    return [
        {
            "Experiment": data["exp"],
            "Metric": metric,
            "Feature": feature,
            "Included": feature in available,
            "Reason": "Present in all visit files"
            if feature in available
            else "Column omitted from all visit files",
        }
        for metric, features in panels
        for feature in features
    ]
