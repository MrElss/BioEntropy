from contextvars import ContextVar
import numpy as np
import pandas as pd
from scipy.stats import t, norm
from comparison_statistics import holm, stars
from pathlib import Path
import json

settings = ContextVar("analysis_options", default={})
MEASURES = ("Blood glucose", "Serum insulin", "Body weight", "TG", "ALT", "CRE", "NMD")


def direction(model, marker):
    opt = settings.get().get("directions", {}).get(model, {})
    if marker in opt:
        return int(opt[marker])
    if marker == "GFR":
        return 1
    if marker in ("Food intake", "Water intake", "Weight change"):
        return 0
    from six_domains import codes

    return -1 if marker in codes or marker in ("NMD", "CRP") else 0


def include(model, marker):
    return direction(model, marker) != 0 and settings.get().get("include", {}).get(model, {}).get(
        marker, True
    )


def options_for(root):
    import gvalue_recompute as e
    from six_domains import confirmed, digest
    import hashlib

    root = Path(e.find_gvalue_dir(str(root)))
    cfg = dict(root=str(root), panels={}, directions={}, include={}, six=False)
    for n in "12":
        folder = e._optional_subdir(str(root), n)
        if not folder:
            continue
        for m, sub in e.model_subdirs(folder).items():
            for file in e._list_xlsx(sub):
                k = e.canonical_endpoint(e._metric_name(file))
                cfg["directions"].setdefault(m, {})[k] = direction(m, k)
    folder = e._optional_subdir(str(root), "3")
    if folder:
        for sub in Path(folder).iterdir():
            if not sub.is_dir():
                continue
            files = e._list_xlsx(str(sub))
            if not files:
                continue
            k, _ = e.detect_indicator(sub.name, files)
            for f in files:
                m = e._model_key(f)
                cfg["include"].setdefault(m, {})[k] = True
                cfg["directions"].setdefault(m, {})[k] = direction(m, k)
    folder = e._optional_subdir(str(root), "4")
    if folder:
        from animal_inputs import candidate_panel

        for file in Path(folder).glob("*.xlsx"):
            if file.name.startswith("~"):
                continue
            m = e._model_key(file.name)
            cfg["panels"][m] = candidate_panel(file)
            cfg["directions"].setdefault(m, {})["NMD"] = -1
            cfg["include"].setdefault(m, {})["NMD"] = True
        cfg["six"] = set(cfg["panels"]) == set(e.PART3_MODEL_ORDER) and bool(
            e._optional_subdir(str(root), "1")
        )
    return cfg


def valid_draws(draws, markers, n1, n2):
    bad = ~np.isfinite(draws)
    short = (n1 < 2) | (n2 < 2)
    valid = int((~bad.any(axis=1)).sum())
    detail = []
    for j, k in enumerate(markers):
        for code, cond in [("n < 2", short), ("variance / numeric", ~short)]:
            n = int((cond[:, j] & bad[:, j]).sum())
            if n:
                detail.append(f"{k} {code} ({n})")
    return dict(
        Valid=valid,
        Attempts=len(draws),
        Failure=" | ".join(detail),
        Ready=bool(valid >= 19800 and not (bad & ~short).any()),
    )


def within_checks(model, panel, points, draws, a, b):
    qc = valid_draws(draws, panel, a, b)
    rows = settings.get().get("drop", [])
    if len(panel) > 1:
        for j, k in enumerate(panel):
            mask = np.arange(len(panel)) != j
            q = valid_draws(draws[:, mask], np.array(panel)[mask], a[:, mask], b[:, mask])
            v = draws[:, mask].mean(1)
            lo, hi = np.nanquantile(v, [0.025, 0.975]) if q["Ready"] else (np.nan, np.nan)
            rows.append(
                dict(
                    Model=model,
                    Omitted=k,
                    Full_G=points.mean(),
                    G=points[mask].mean(),
                    CI_low=lo,
                    CI_high=hi,
                    **q,
                )
            )
    return qc


def test(pool):
    if not pool or pool.k < 2:
        return np.nan
    return float(2 * t.sf(abs(pool.estimate / pool.hk_se), pool.k - 1))


def enrich(result, engine):
    from scipy.stats import false_discovery_control

    p4 = result["part4"]
    series = {}
    rows = []
    deletes = []
    weights = []
    direction_log = []
    for item in result["part3"]:
        pairs = {
            r.model: r.htd_vs_pm
            for r in item.results
            if r.htd_vs_pm
            and r.model in item.main_members
            and r.htd_label == engine._kk_dose_for(r.model)
        }
        if item.name in series:
            raise ValueError("Repeated endpoint " + item.name)
        series[item.name] = (pairs, item.main_pool)
    nmd = {
        mm.model: mm.htd_vs_pm.get(engine._kk_dose_for(mm.model))
        for mm in p4.models
        if include(mm.model, "NMD")
    }
    series["NMD"] = ({k: v for k, v in nmd.items() if v}, p4.primary_pool)
    for model, endpoints in settings.get().get("directions", {}).items():
        for k, v in endpoints.items():
            direction_log.append(
                dict(
                    Model=model,
                    Marker=k,
                    Multiplier=v,
                    Pool=include(model, k) if k in MEASURES else "",
                )
            )
    for k, (pairs, pools) in series.items():
        if not pairs or not pools:
            continue
        pool = pools[1]
        if pool.k != len(pairs):
            raise ValueError("Model membership " + k)

        def meta(p, ms):
            names = ", ".join(ms)
            if p.k < 2:
                return dict(
                    Endpoint=k, Models=names, k=p.k, g=p.estimate, Status="Individual model only"
                )
            return dict(
                Endpoint=k,
                Models=names,
                k=p.k,
                g=p.estimate,
                HK_SE=p.hk_se,
                Low=p.hk_ci_low,
                High=p.hk_ci_high,
                P=test(p),
                Regular_SE=p.se,
                RegularLow=p.ci_low,
                RegularHigh=p.ci_high,
                RegularP=2 * norm.sf(abs(p.estimate / p.se)),
                tau2=p.tau2,
                I2=p.i2,
                Status="Modified HK",
            )

        row = meta(pool, pairs)
        rows.append(row)
        u = sum(1 / (r.se**2 + pool.tau2) for r in pairs.values())
        for key, val in pairs.items():
            weights.append(
                dict(
                    Endpoint=k,
                    Model=key,
                    g=val.g,
                    SE=val.se,
                    Weight=1 / (val.se**2 + pool.tau2) / u,
                )
            )
            rest = {m: r for m, r in pairs.items() if m != key}
            if rest:
                lp = engine.inverse_variance_pool(
                    [r.g for r in rest.values()], [r.se for r in rest.values()]
                )[1]
                deletes.append(dict(Omit=key, **meta(lp, rest)))
    known = {z["Endpoint"]: z for z in rows if z.get("k", 0) > 1}
    missing = [k for k in MEASURES if k not in known]
    if not missing:
        ps = [known[k]["P"] for k in MEASURES]
        for k, q, adj in zip(MEASURES, false_discovery_control(ps), holm(ps)):
            known[k].update(q=float(q), Holm=float(adj), BH=stars(q))
            series[k][1][1].bh = float(q)
    else:
        for row in rows:
            row.update(BH="Incomplete / " + ", ".join(missing))
    checks = []
    for rec in result.get("direction_checks", []):
        dr = direction(rec.model, rec.endpoint)
        checks.append(
            dict(
                Model=rec.model,
                Endpoint=rec.endpoint,
                Analysis=rec.analysis,
                Direction=dr,
                Observed=rec.observed,
                Review=rec.observed != ("up" if dr < 0 else "down") if dr else "raw",
                Included=include(rec.model, rec.endpoint) if rec.endpoint in MEASURES else "",
            )
        )
    for k, ms in series.items():
        for r in weights:
            if r["Endpoint"] != k:
                continue
            m = r["Model"]
            if k == "NMD":
                mm = next(d for d in p4.models if d.model == m)
                a = mm.group_stats.get(engine._kk_dose_for(m))
                b = mm.group_stats.get("PM")
            else:
                it = next(d for d in result["part3"] if d.name == k)
                rec = next(
                    d for d in it.results if d.model == m and d.htd_label == engine._kk_dose_for(m)
                )
                a = rec.stats.get(rec.htd_label)
                b = rec.stats.get("PM")
            r.update(N_HTD=a.n if a else None, N_PM=b.n if b else None)
    store = settings.get().get("extra", {})
    for key, values in [
        ("HK_BH", rows),
        ("Weights", weights),
        ("LOO_models", deletes),
        ("Direction_audit", checks),
        ("Direction_plan", direction_log),
        ("Part2_LOO", settings.get().get("drop", [])),
    ]:
        if values:
            store[key] = pd.DataFrame(values)
    if p4.models_sens:
        store["NMD_median"] = pd.DataFrame(
            [
                dict(
                    Model=m.model,
                    Group=k,
                    Mean=v.mean,
                    N=v.n,
                    g=m.htd_vs_pm[k].g if k in m.htd_vs_pm else None,
                )
                for m in p4.models_sens
                for k, v in m.group_stats.items()
            ]
        )


def save_six(out, english):
    from six_domains import six_results, common
    from six_plot import chart, STYLE
    from joint_reports import workbook
    import matplotlib.pyplot as plt

    data, src = six_results(settings.get()["root"])
    obs = []
    items = []
    audit = []
    sample = []
    boot = []
    note = []
    for z in data:
        m = z["model"]
        names = [r["en"] for r in z["markers"]]
        for i, r in enumerate(z["rows"]):
            obs.append(
                dict(
                    Model=m,
                    Domain=r["domain"],
                    Markers=", ".join(r["var"]),
                    K=r["n"],
                    g=r["g"],
                    CI_low=r["lo"],
                    CI_high=r["hi"],
                    P=r["p"],
                    Holm=r["adj"],
                    Stars=stars(r["adj"]),
                )
            )
            boot.append(
                dict(
                    Model=m,
                    **{k: v for k, v in r.items() if k not in ["cn", "levels", "var"]},
                    Seed=z["seed"],
                )
            )
            audit.append(
                dict(Model=m, Check="BCa", Item=r["domain"], Low=r["bcLo"], High=r["bcHi"])
            )
            audit.append(dict(Model=m, Check="Common 10", Item=r["domain"], G=z["commons"][i]))
            if i < 6:
                audit.append(dict(Model=m, Check="Omit", Item=r["domain"], G=z["loo"][i]))
        for v in z["patterns"]:
            audit.append(
                dict(
                    Model=m,
                    Check="Stratum",
                    Item=", ".join(v["missing"]) or "Complete",
                    HTD=v["HTD"],
                    PM=v["PM"],
                    IDs=", ".join(str(i) for i in v["ids"]),
                    Ways=v["ways"],
                )
            )
        for v in z["markers"]:
            df = v["nh"] + v["np"] - 2
            sd = np.sqrt(((v["nh"] - 1) * v["sdh"] ** 2 + (v["np"] - 1) * v["sdp"] ** 2) / df)
            items.append(
                dict(
                    Model=m,
                    Domain=v["domain"],
                    Marker=v["en"],
                    N_HTD=v["nh"],
                    N_PM=v["np"],
                    Mean_HTD=v["mh"],
                    Mean_PM=v["mp"],
                    SD_HTD=v["sdh"],
                    SD_PM=v["sdp"],
                    DF=df,
                    PooledSD=sd,
                    J=1 - 3 / (4 * df - 1),
                    Direction="Lower" if v["sense"] == 1 else "Higher",
                    g=v["g"],
                    Within=v["within"],
                    Weight=v["wt"],
                    Contribution=v["wt"] * v["g"],
                    IDs_HTD=", ".join(v["ht"]),
                    IDs_PM=", ".join(v["pm"]),
                )
            )
        for v in z["Ht"]:
            sample.append(dict(Model=m, Group=v["arm"], ID=v["id"], **dict(zip(names, v["data"]))))
        note.append(
            dict(
                Model=m,
                Group=z["arm"],
                Seed=z["seed"],
                Common=", ".join(common),
                Markers=", ".join(names),
            )
        )
    for row in src:
        note.append(
            dict(
                Model=row[0],
                Marker=row[1],
                Source=row[2],
                SHA256=row[3],
                Link=row[4] if len(row) > 4 else "ID",
            )
        )
    for text in [
        "J = 1 - 3/(4df - 1). Lower: PM minus HTD1801. Higher: HTD1801 minus PM. Divide by pooled SD and multiply by J.",
        "Equal weights within domain, then 1/6 per domain. KK-Ay uses HTD1801-M. Domain membership is in Results.",
        "20,000 whole-animal draws per model, percentile 95% exploratory intervals. BCa check. Auto-release requires 19,800 valid and no unexplained failure.",
        "Exact two-sided label permutations within missingness strata, original included. Holm across 3 pooled G, separately across 18 domain effects.",
    ]:
        note.append(dict(Method=text))
    titles = (
        ["Domain results", "Markers", "Sensitivity", "Resampling", "Animals", "Methods"]
        if english
        else ["六领域结果", "单项计算", "稳健性核查", "置换与重抽", "动物记录", "计算说明"]
    )
    book = "Six_domains.xlsx" if english else "六领域合并G_绘图数据.xlsx"
    workbook(
        out / book,
        [
            (n, n, pd.DataFrame(rows))
            for n, rows in zip(titles, [obs, items, audit, boot, sample, note])
        ],
        "en" if english else "zh",
    )
    chart(data, out / "图表", "Figure_3e_Six_domains")
    return book
