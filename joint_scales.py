import json
from hashlib import sha256
from pathlib import Path

import numpy as np

from entropy_methods import fixed_bandwidth
from joint_visits import InvalidPair


def estimate(x):
    n = int(np.isfinite(x).all(1).sum())
    if n < 2:
        raise InvalidPair("完整校准记录不足 / Need at least two complete calibration records")
    x = x[np.isfinite(x).all(1)]
    sd = np.std(x, axis=0, ddof=1)
    return dict(
        center=np.nanmean(x, axis=0),
        sd=sd,
        valid=np.isfinite(x).sum(0),
        complete=n,
        h=fixed_bandwidth(n, x.shape[1]),
    )


def check(scale, features):
    d = len(features)
    for k in ["center", "sd", "valid"]:
        arr = np.asarray(scale[k])
        if arr.shape != (d,) or not np.isfinite(arr).all():
            raise InvalidPair("校准参数缺失或无效 / Invalid scale")
    bad = np.asarray(features)[np.asarray(scale["sd"]) <= 0]
    if len(bad):
        raise InvalidPair("校准标准差为零 / Constant calibration marker: " + ", ".join(bad))
    if (
        scale["complete"] < 2
        or not np.isfinite(scale["h"])
        or scale["h"] != fixed_bandwidth(scale["complete"], d)
    ):
        raise InvalidPair("带宽与校准信息不符 / Invalid bandwidth")


def fingerprint(obj):
    return sha256(
        json.dumps(
            obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def normal_signature(c):
    idx = sorted(range(len(c.normal_keys)), key=c.normal_keys.__getitem__)
    seq = [c.features.index(f) for f in sorted(c.features)]
    return fingerprint(
        [[c.normal_keys[i], c.rx[i, seq].tolist(), c.ry[i, seq].tolist()] for i in idx]
    )


def align(c, features):
    order = [c.features.index(f) for f in features]
    rows = sorted(range(len(c.normal_keys)), key=c.normal_keys.__getitem__)
    for a in ("x", "y", "rx", "ry"):
        v = getattr(c, a)
        if a.startswith("r"):
            v = v[rows]
        setattr(c, a, np.ascontiguousarray(v[..., order]))
    c.normal_keys = [c.normal_keys[i] for i in rows]
    c.features = list(features)


def make_scales(cases, opts):
    mode = opts.get("scale_mode", "A")
    if mode == "A":
        scales = {}
        for name, c in cases.items():
            sc = estimate(c.x[c.keep[:, 0], 0])
            check(sc, c.features)
            scales[name] = dict(**sc, mode="A", source=name, origin="baseline", signature="")
        return scales, None
    if mode != "B":
        raise InvalidPair("请选择 A 或 B / Choose A or B")
    source = opts.get("calibration", "normal")
    if source == "file":
        path = Path(opts.get("calibration_file", ""))
        if not path.is_file():
            raise InvalidPair("请选择 B 模式参数文件 / Select a B profile")
        try:
            payload = json.loads(path.read_text("utf-8-sig"))
            profile = payload["profile"]
            if payload["sha256"] != fingerprint(profile) or profile["format"] != "BioEntropy-B-1":
                raise ValueError
            features = profile["features"]
            if not features or len(set(features)) != len(features):
                raise ValueError
            check(profile["scale"], features)
            if not np.all(np.asarray(profile["scale"]["valid"]) == profile["scale"]["complete"]):
                raise InvalidPair(
                    "请按完整基线重新校准 / Rebuild the profile using complete records"
                )
            meta = [profile["units"], profile["scales"], profile["normal"]]
            if profile["origin"] not in ("normal", "baseline") or not profile["source"]:
                raise ValueError
        except (TypeError, ValueError, KeyError, IndexError, OverflowError) as exc:
            raise InvalidPair("校准文件格式或校验码无效 / Invalid calibration file") from exc
    else:
        if source not in ("normal", "baseline"):
            raise InvalidPair("未知校准来源 / Unknown calibration source")
        if source == "baseline":
            name = opts.get("calibration_study")
            if name not in cases:
                raise InvalidPair("首次建立参数请勾选校准库 / Include the calibration study")
            ref = cases[name]
            features = list(ref.features)
        else:
            name = "Normal"
            ref = next(iter(cases.values()))
            features = sorted(ref.features)
        sig = normal_signature(ref)
        align(ref, features)
        sc = estimate(ref.rx if source == "normal" else ref.x[ref.keep[:, 0], 0])
        check(sc, features)
        profile = dict(
            format="BioEntropy-B-1",
            origin=source,
            source=name,
            features=features,
            units=ref.units,
            scales=ref.scales,
            normal=sig,
            scale={k: v.tolist() if isinstance(v, np.ndarray) else v for k, v in sc.items()},
        )
        payload = dict(profile=profile, sha256=fingerprint(profile))
        meta = [ref.units, ref.scales, sig]
    scales = {}
    for t, c in cases.items():
        if set(c.features) != set(features) or [c.units, c.scales] != meta[:2]:
            raise InvalidPair(
                f"{t} B 模式指标、单位或转换方式与校准不符 / Incompatible markers, units or scales"
            )
        if normal_signature(c) != meta[2]:
            raise InvalidPair(
                f"{t} B 模式完整 Normal 编号或数据与校准不符 / Different Normal records"
            )
        align(c, features)
        sc = {k: np.asarray(v) if isinstance(v, list) else v for k, v in profile["scale"].items()}
        scales[t] = dict(
            **sc,
            mode="B",
            source=profile["source"],
            origin=profile["origin"],
            signature=payload["sha256"],
        )
    return scales, payload
