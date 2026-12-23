import re
import unicodedata
from pathlib import Path

from clinical_inputs import InputSelectionError
from input_scales import split_header


UNITS = {
    "γ-谷氨酰转肽酶": "U/L",
    "丙氨酸氨基转移酶": "U/L",
    "低密度脂蛋白胆固醇": "mmol/L",
    "天门冬氨酸氨基转移酶": "U/L",
    "总胆固醇": "mmol/L",
    "甘油三酯": "mmol/L",
    "空腹血浆血糖": "mmol/L",
    "糖化血红蛋白": "%",
    "血糖": "mmol/L",
    "超敏C反应蛋白": "mg/L",
    "非高密度脂蛋白胆固醇": "mmol/L",
    "高密度脂蛋白胆固醇": "mmol/L",
}


def normalize(header):
    return unicodedata.normalize("NFKC", str(header)).strip()


def marker_name(header):
    h, _ = split_header(header)
    names = {name: name for name in UNITS}
    names["空腹血糖"] = "空腹血浆血糖"
    for name, canonical in names.items():
        if re.match(re.escape(name) + r"(?:$|\s|\(|-)", h):
            return canonical
    return None


def marker_unit(header):
    h = normalize(header)
    for content in re.findall(r"\(([^()]*)\)", h):
        unit = re.sub(r"\s+", "", content).lower()
        if "/" in unit or unit == "%":
            return unit
    return None


def match_columns(headers, features, path):
    from clinical_patient_ids import marker_columns

    columns = marker_columns(headers, path)
    result = {}
    for feature in features:
        name = marker_name(feature)
        if name not in columns:
            raise InputSelectionError(f"{Path(path).name}：缺少指标：{feature}")
        j = columns[name]
        actual = str(headers[j]).strip()
        expected = UNITS[name]
        legacy_percent = actual == "糖化血红蛋白-105-ADHBA1C"
        if not legacy_percent and marker_unit(actual) != expected.lower():
            raise InputSelectionError(
                f"{Path(path).name}：{actual}的单位需为{expected}，请核对列名及数值单位。"
            )
        result[feature] = j
    return result


def reference_columns(headers, features, path):
    def name(header):
        h, _ = split_header(header)
        if h == "C-反应蛋白":
            return "超敏C反应蛋白"
        return marker_name(h)

    found = {}
    for j, header in enumerate(headers):
        label = name(header)
        if label:
            if label in found:
                raise InputSelectionError(
                    f"{Path(path).name}：{label}存在多个候选列，无法自动选择。"
                )
            found[label] = j
    result = {}
    for feature in features:
        label = name(feature)
        if label not in found:
            raise InputSelectionError(f"{Path(path).name}：参照缺少同名同单位指标：{feature}")
        j = found[label]
        actual = str(headers[j]).strip()
        expected = UNITS[label]
        legacy = actual in ("C-反应蛋白", "糖化血红蛋白（HbA1c）") and actual == feature
        if not legacy and marker_unit(actual) != expected.lower():
            raise InputSelectionError(
                f"{Path(path).name}：{actual}的单位需为{expected}，请核对列名及数值单位。"
            )
        result[feature] = j
    return result
