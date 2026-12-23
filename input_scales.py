import re
import unicodedata


def split_header(header):
    text = unicodedata.normalize("NFKC", str(header)).strip()
    match = re.match(r"^(ln|log10|log2|log)_\s*(.+)$", text, flags=re.IGNORECASE)
    if match:
        scale, marker = match.groups()
        return marker, scale.lower()
    return text, "raw"


def input_note(data):
    scales = data.get("panel_selection", {}).get("input_scales", {})
    if any(value != "raw" for value in scales.values()):
        return "计算输入含对数列：使用文件当前数值及既定计算参数。"
    return ""
