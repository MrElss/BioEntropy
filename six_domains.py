import hashlib
import pandas as pd
from pathlib import Path
from threadpoolctl import threadpool_limits
from g_policy import direction, valid_draws
import math, itertools
import numpy as np
from scipy.stats import norm


def moments(x):
    valid = np.isfinite(x)
    a = (x - np.nanmean(x, axis=0)) / np.nanstd(x, axis=0, ddof=1)
    a = np.where(valid, a, 0.0)
    k = x.shape[1]
    return np.column_stack((valid.astype(float), a, a * a)), k


def estimates(v1, v2, k, direction):
    n1, v_1, w1 = np.split(v1, 3, axis=1)
    n2, v_2, w2 = np.split(v2, 3, axis=1)
    df = n1 + n2 - 2
    with np.errstate(divide="ignore", invalid="ignore"):
        pooled = (w1 - v_1 * v_1 / n1 + w2 - v_2 * v_2 / n2) / df
        ok = (n1 >= 2) & (n2 >= 2) & (pooled > 1.0e-14)
        v = (1 - 3 / (4 * df - 1)) * (v_2 / n2 - v_1 / n1) * direction / np.sqrt(pooled)
    return np.where(ok, v, np.nan)


def scalar_statistic(x, flag, direction):
    out = []
    for col, dr in zip(x.T, direction):
        one = col[flag & np.isfinite(col)]
        two = col[~flag & np.isfinite(col)]
        n1, n2 = len(one), len(two)
        df = n1 + n2 - 2
        ss = (np.sum((one - np.mean(one)) ** 2) + np.sum((two - np.mean(two)) ** 2)) / df
        out.append(float(dr * (np.mean(two) - np.mean(one)) * (1 - 3 / (4 * df - 1)) / np.sqrt(ss)))
    return np.array(out)


def combinations_within(blocks, flag):
    totals = 1
    assignments = []
    size = len(flag)
    for rows in blocks:
        k = int(flag[rows].sum())
        choices = np.array(list(itertools.combinations(rows, k)), dtype=int)
        a = np.zeros((len(choices), size), dtype=np.bool_)
        a[np.arange(a.shape[0])[:, None], choices] = True
        assignments.append(a)
        totals *= len(a)
    assert len(set(np.concatenate(blocks))) == size and sum(map(len, blocks)) == size
    blocksize = 12000
    for start in range(0, totals, blocksize):
        ii = np.arange(start, min(start + blocksize, totals))
        labels = np.zeros((len(ii), size), dtype=bool)
        for a in assignments:
            labels |= a[ii % len(a)]
            ii = ii // len(a)
        yield labels


def holm(ps):
    order = np.argsort(ps)
    scores = np.zeros(len(ps))
    scores[order] = np.minimum(
        np.maximum.accumulate(np.asarray(ps)[order] * np.arange(len(ps), 0, -1)), 1
    )
    return scores


sub = {"Hamster": "地鼠", "KK-Ay": "KK-Ay鼠", "db/db": "DB鼠"}
titles = {"Hamster": "地鼠", "KK-Ay": "KK-Ay", "db/db": "db/db"}


def digest(fp):
    return hashlib.sha256(fp.read_bytes()).hexdigest()


cn = {
    "HBA1c": "HbA1c",
    "HbA1c": "HbA1c",
    "尿糖": "Urine glucose",
    "Urine Glucos": "Urine glucose",
    "GLU": "Blood glucose",
    "CHO": "TC",
    "LDL": "LDL-c",
    "Liver TG": "Liver TG",
    "liver TG": "Liver TG",
    "Insulin": "Serum insulin",
    "insulin": "Serum insulin",
    "体重": "Body weight",
    "体重变化率(%）": "Weight change",
    "糖化血红蛋白": "HbA1c",
    "血糖": "Blood glucose",
    "血清胰岛素": "Serum insulin",
    "摄食量": "Food intake",
    "摄食": "Food intake",
    "饮水": "Water intake",
    "饮水量": "Water intake",
}


def canonical(nm):
    return cn.get(nm.strip(), nm.strip())


def summary(x, y, rev=False):
    x = np.array(x, dtype=float)
    x = x[np.isfinite(x)]
    y = np.array(y, dtype=float)
    y = y[np.isfinite(y)]
    n, m = len(x), len(y)
    df = n + m - 2
    pool = np.sqrt(((n - 1) * x.var(ddof=1) + (m - 1) * y.var(ddof=1)) / df)
    est = (1 - 3 / (4 * df - 1)) * (x.mean() - y.mean()) / pool * (1 if rev else -1)
    return float(est)


scope = [
    ("Weight", "体重", ["Body weight"]),
    ("Glucose", "糖代谢", ["Blood glucose", "HbA1c", "OGTT-AUC", "PTT-AUC", "Urine glucose"]),
    ("Lipid", "血脂", ["TC", "LDL-c", "TG"]),
    ("Insulin", "胰岛素", ["Serum insulin", "ITT-AUC"]),
    ("Liver", "肝脏", ["ALT", "AST", "Liver TG", "ALP"]),
    ("Kidney", "肾脏", ["CRE", "BUN", "UACR", "KIM-1", "GFR"]),
]
codes = {
    "Body weight": "体重",
    "Blood glucose": "血糖",
    "HbA1c": "HbA1c",
    "OGTT-AUC": "OGTT-AUC",
    "PTT-AUC": "PTT-AUC",
    "Urine glucose": "尿糖",
    "TC": "总胆固醇",
    "LDL-c": "LDL-C",
    "TG": "TG",
    "Serum insulin": "血清胰岛素",
    "ITT-AUC": "ITT-AUC",
    "ALT": "ALT",
    "AST": "AST",
    "Liver TG": "肝TG",
    "ALP": "ALP",
    "CRE": "肌酐",
    "BUN": "BUN",
    "UACR": "UACR",
    "KIM-1": "KIM-1",
    "GFR": "GFR",
}
mapnames = {k: v for k, v, _ in scope}
mapnames["Pooled G"] = "六领域合并"
common = [
    "Body weight",
    "Blood glucose",
    "TC",
    "LDL-c",
    "TG",
    "Serum insulin",
    "ALT",
    "AST",
    "Liver TG",
    "CRE",
]

confirmed = {
    ("KK-Ay", "总表"): "5017749b6dd183afd32909d3008d0844af2519a0f1ad4a1a359b97b9a881dc27",
    ("KK-Ay", "Body weight"): "7a8b81b9916e8eee0569fdae6d0361e9d71e0dc65bce003c53e20139eb3f7735",
    ("KK-Ay", "Blood glucose"): "81d86ac8ef60364bb5c6186ef5158b4cc472bddcf2d0f7a505ecebde40a8a0be",
    ("db/db", "总表"): "93aae67032657a618703f290b7cfd6c687203357bb3b8f486ca2b632aa35faa5",
    ("db/db", "Body weight"): "7114f3b85f4822d8de58c123ca68bb1e2fbe6cdfad79f8c51f0ec1b9c72a3c60",
    ("db/db", "Blood glucose"): "dad75c288f78657a0157e8a93597d79c4333c8d37f36b38cc523894e336e0b62",
}
models = list(sub)
B = 20000
groups = {m: ("HTD1801-M" if m == "KK-Ay" else "HTD1801", "PM") for m in models}
aliases = {"Hamster": "地鼠", "KK-Ay": "KK-ay", "db/db": "DB"}


def audit(root):
    root = Path(root)
    out = {}
    hist = {}
    origin = []
    from gvalue_recompute import _optional_subdir

    a = _optional_subdir(str(root), "1")
    d = _optional_subdir(str(root), "4")
    if not a or not d:
        raise ValueError("Sections 1 and 4 required")
    for m, token in zip(models, ["地鼠", "KK", "DB"]):
        (wb,) = [
            p
            for p in Path(d).glob("*.xlsx")
            if token.lower() in p.stem.lower() and not p.name.startswith("~")
        ]
        h, p = groups[m]
        source = pd.read_excel(wb).dropna(how="all")
        if str(source.columns[1]).strip().casefold().replace("_", " ") != "sample id":
            raise ValueError(f"{m} Sample ID")
        source.columns = ["group", "ID"] + [canonical(c) for c in source.columns[2:]]
        source.group = source.group.str.strip()
        if (
            not source.columns.is_unique
            or source.ID.isna().any()
            or source.duplicated(["group", "ID"]).any()
        ):
            raise ValueError(f"{m} ID / marker")
        pair = pd.concat([source[source.group == arm] for arm in (h, p)]).copy()
        if min((pair.group == arm).sum() for arm in (h, p)) < 2:
            raise ValueError(f"{m} HTD1801 / PM")
        tmp = {}
        sig = digest(wb)
        origin.append([m, "Sample ID", str(wb.relative_to(root)), sig])
        for fp in sorted((Path(a) / sub[m]).glob("*.xlsx")):
            if fp.name.startswith("~"):
                continue
            name = canonical(fp.stem)
            if name not in codes:
                continue
            if name in tmp:
                raise ValueError(f"{m} duplicate {name}")
            one = pd.read_excel(fp)
            sig2 = digest(fp)
            tmp[name] = {group: one[group].dropna().to_numpy(dtype=float) for group in [h, p]}
            how = "ID"
            if name not in pair and (m, name) in confirmed:
                if sig != confirmed[m, "总表"] or sig2 != confirmed[m, name]:
                    raise ValueError(
                        f"{m} {name} 编号对应需重新核实，请在总表中加入带编号的该项 / Add this marker to the ID workbook"
                    )
                how = "Confirmed row order, matching SHA256"
                pair[name] = np.nan
                for gr in [h, p]:
                    tgt = pair.group == gr
                    if int(tgt.sum()) != len(tmp[name][gr]):
                        raise ValueError(f"{m} {name}: row order")
                    pair.loc[tgt, name] = tmp[name][gr]
            if name in pair:
                for gr in [h, p]:
                    aa = pair.loc[pair.group == gr, name].dropna().to_numpy(float)
                    vv = tmp[name][gr]
                    if aa.shape != vv.shape or not np.allclose(
                        np.sort(aa), np.sort(vv), rtol=1e-10, atol=1e-9
                    ):
                        raise ValueError(f"{m} {gr} {name} ID mismatch")
            origin.append(
                [
                    m,
                    name,
                    str(fp.relative_to(root)),
                    sig2,
                    how if name in pair else "Excluded: no ID",
                ]
            )
        out[m] = pair
        hist[m] = tmp
    return out, hist, origin


def layout(m, pair, hist):
    domains = {
        en: [
            z
            for z in allvars
            if z in pair and (z != "ALP" or m == "KK-Ay") and not (z == "BUN" and m == "Hamster")
        ]
        for en, cn, allvars in scope
    }
    keys = sum(domains.values(), [])
    if (
        not all(domains.values())
        or not set(common) <= set(keys)
        or any(k not in hist[m] for k in keys)
        or len(keys) != {"Hamster": 10, "db/db": 18, "KK-Ay": 17}[m]
    ):
        raise ValueError(f"{m} 请核对六领域清单和编号 / Review the six-domain panel: {keys}")
    return domains, keys, pair[keys].to_numpy(float), (pair.group == groups[m][0]).to_numpy()


def domain_matrix(domains, vars):
    wm = np.array([[float(z in arr) / len(arr) for arr in domains.values()] for z in vars])
    wm = np.column_stack((wm, wm.mean(1)))
    np.testing.assert_allclose(wm.sum(0), 1.0)
    return wm


def bca_intervals(bootstrap, true, jackparts):
    z = norm.ppf(
        ((bootstrap < true - 1.0e-12).sum() + 0.5 * (abs(bootstrap - true) <= 1.0e-12).sum())
        / len(bootstrap)
    )
    diffs = np.concatenate([(np.mean(v) - v) * (len(v) - 1) / len(v) for v in jackparts])
    accel = np.sum(diffs**3) / (6 * np.sum(diffs**2) ** 1.5)
    zz = norm.ppf([0.025, 0.975])
    cuts = norm.cdf(z + (z + zz) / (1 - accel * (z + zz)))
    if not np.all(np.isfinite(cuts)):
        return np.full(2, np.nan), cuts
    return np.quantile(bootstrap, cuts), cuts


def aggregate(vals, w):
    tx = np.nan_to_num(vals, nan=0.0) @ w
    if np.isnan(vals).any():
        tx[(np.isnan(vals).astype(float) @ (w != 0).astype(float)) > 0.0] = np.nan
    return tx


def analyse(m, pair, hist, seed):
    domains, keys, x, flag = layout(m, pair, hist)
    direct = np.array([-direction(aliases[m], k) for k in keys])
    if (direct == 0).any():
        raise ValueError(
            m
            + " 六领域请先确认改善方向 / Confirm direction for "
            + ", ".join(k for k, a in zip(keys, direct) if not a)
        )
    names = list(domains) + ["Pooled G"]
    w = domain_matrix(domains, keys)
    raw = scalar_statistic(x, flag, direct)
    y = raw @ w
    if not np.isfinite(y).all():
        raise ValueError(f"{m} 无法估计全部领域 / Check sample sizes and variation")
    assert abs(y[-1] - np.mean(y[:6])) < 1e-13
    mults, k = moments(x)
    m1, m2 = mults[flag], mults[~flag]
    y0 = estimates(m1.sum(0, keepdims=True), m2.sum(0, keepdims=True), k, direct)[0]
    np.testing.assert_allclose(raw, y0, atol=1e-12)
    rowlist = []
    for i, z in enumerate(keys):
        j = np.nonzero(w[i, :6])[0].item()
        a1 = x[flag, i]
        a2 = x[~flag, i]
        ht, pm = groups[m]
        exp = summary(hist[m][z][ht], hist[m][z][pm], direct[i] < 0)
        assert abs(raw[i] - exp) < 1.0e-9
        ids1 = pair.loc[flag & np.isfinite(x[:, i]), "ID"].astype(str).tolist()
        ids2 = pair.loc[(~flag) & np.isfinite(x[:, i]), "ID"].astype(str).tolist()
        rowlist.append(
            dict(
                en=z,
                cn=codes[z],
                domain=names[j],
                sense=int(direct[i]),
                nh=int(len(ids1)),
                np=int(len(ids2)),
                mh=float(np.nanmean(a1)),
                mp=float(np.nanmean(a2)),
                sdh=float(np.nanstd(a1, ddof=1)),
                sdp=float(np.nanstd(a2, ddof=1)),
                g=float(raw[i]),
                wt=float(w[i, -1]),
                within=float(w[i, j]),
                ht=ids1,
                pm=ids2,
            )
        )

    sig = np.isfinite(x)
    patterns, idx = np.unique(sig, axis=0, return_inverse=True)
    idx = idx.reshape(-1)
    blocks = [np.flatnonzero(idx == i) for i in range(len(patterns))]
    parts = []
    total = 1
    for b in blocks:
        nt = int(flag[b].sum())
        ways = math.comb(len(b), nt)
        total *= ways
        miss = [codes[zz] for zz in np.array(keys)[~sig[b[0]]]]
        parts.append(
            dict(
                HTD=nt,
                PM=len(b) - nt,
                ways=ways,
                missing=miss,
                ids=pair.iloc[b].ID.astype(str).tolist(),
            )
        )
    if total > 10000000:
        raise ValueError(
            f"{m} {total:,} allocations. Please review the study design before exhaustive enumeration."
        )
    extreme = np.zeros(7, dtype=int)
    tot = 0
    inc = 0
    for labels in combinations_within(blocks, flag):
        inc += int((labels == flag).all(axis=1).sum())
        v1 = labels @ mults
        v2 = (~labels) @ mults
        assert (v1[:, :k] == m1[:, :k].sum(0)).all() and (v2[:, :k] == m2[:, :k].sum(0)).all()
        em = estimates(v1, v2, k, direct)
        ys = em @ w
        if not np.all(np.isfinite(ys)):
            raise ValueError(f"{m} undefined g in permutation")
        for ix in [0, len(labels) // 2, len(labels) - 1]:
            ind = scalar_statistic(x, labels[ix], direct)
            np.testing.assert_allclose(em[ix], ind, atol=1.0e-10)
        extreme += np.sum(np.abs(ys) >= np.abs(y[None, :]) - 1.0e-11, axis=0)
        tot += len(ys)
    assert total == tot and inc == 1
    assert np.all(extreme > 0)

    rng = np.random.default_rng(seed)
    n1 = len(m1)
    n2 = len(m2)
    h1 = rng.integers(0, n1, size=(B, n1))
    h2 = rng.integers(0, n2, size=(B, n2))
    b1 = np.array([(h1 == i).sum(1) for i in range(n1)]).T
    b2 = np.array([(h2 == i).sum(1) for i in range(n2)]).T
    ge = estimates(b1 @ m1, b2 @ m2, k, direct)
    dr = aggregate(ge, w)
    for ix in [0, 131, 720, 19999]:
        take = np.vstack([x[flag][h1[ix]], x[~flag][h2[ix]]])
        if not np.all(np.isfinite(dr[ix])):
            continue
        out = scalar_statistic(take, flag, direct)
        np.testing.assert_allclose(out, ge[ix], atol=1.0e-10)
    jack1 = estimates(m1.sum(0) - m1, m2.sum(0)[None, :], k, direct) @ w
    jack2 = estimates(m1.sum(0)[None, :], m2.sum(0) - m2, k, direct) @ w

    comp = {}
    for j, title in enumerate(names):
        ok = dr[np.isfinite(dr[:, j]), j]

        use = w[:, j] != 0
        qc = valid_draws(
            ge[:, use], np.array(keys)[use], (b1 @ m1)[:, :k][:, use], (b2 @ m2)[:, :k][:, use]
        )
        perc = bias = levels = np.array([np.nan, np.nan])
        if qc["Ready"]:
            perc = np.quantile(ok, [0.025, 0.975])
            if np.isfinite(jack1[:, j]).all() and np.isfinite(jack2[:, j]).all():
                bias, levels = bca_intervals(ok, y[j], [jack1[:, j], jack2[:, j]])
        comp[title] = dict(
            **qc,
            domain=title,
            cn=mapnames[title],
            g=float(y[j]),
            lo=float(perc[0]),
            hi=float(perc[1]),
            p=float(extreme[j] / total),
            extreme=int(extreme[j]),
            den=total,
            valid=len(ok),
            n=len(keys) if j == 6 else len(domains[title]),
            bcLo=float(bias[0]),
            bcHi=float(bias[1]),
            levels=levels.tolist(),
            var=(keys if j == 6 else domains[title]),
        )
    common_domains = {k1: [i for i in arr if i in common] for k1, arr in domains.items()}
    assert set(sum(common_domains.values(), [])) == set(common)
    commonG = raw @ domain_matrix(common_domains, keys)
    loo = (y[-1] * 6 - y[:-1]) / 5
    records = [
        dict(id=str(ani), arm=str(grp), data=[None if np.isnan(z) else float(z) for z in each])
        for ani, grp, each in zip(pair.ID, pair.group, x)
    ]
    return dict(
        model=m,
        cn=titles[m],
        arm=groups[m][0],
        nt=n1,
        np=n2,
        seed=seed,
        rows=list(comp.values()),
        markers=rowlist,
        patterns=parts,
        loo=loo.tolist(),
        commons=commonG.tolist(),
        Ht=records,
    )


def six_results(root):
    pp, hh, origin = audit(root)
    with threadpool_limits(1):
        out = [analyse(m, pp[m], hh, 20261220 + i) for i, m in enumerate(models)]
    for family in [[r["rows"][6] for r in out], [rr for r in out for rr in r["rows"][:6]]]:
        p = holm([item["p"] for item in family])
        for i, item in enumerate(family):
            item["adj"] = float(p[i])
            item["tests"] = len(p)
            item["rank"] = 1 + sum(z["p"] < item["p"] for z in family)
    return out, origin
