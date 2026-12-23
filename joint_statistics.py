import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist
from scipy.special import ndtri
from scipy.stats import qmc
from threadpoolctl import threadpool_limits

from comparison_statistics import assignments, holm, permutation_p, stars
from energy_distance import energy_u, labelings, prepare_reference
from entropy_methods import renyi2, shannon_clinical
from joint_scales import check, estimate
from reference_data import clinical_nmd
from sample_information import component_scores

PRIMARY = ("NMD", "Energy", "Shannon")
EXTRA = ("Renyi2", "Gaussian")
from dual_entropy import scores as dual_scores


def entropy_reference(x, h):
    sh, high = dual_scores(x, h, 11).mean(0)
    se = np.nan
    re, frac = renyi2(x, h)
    p = x.shape[1]
    gh = np.nan
    if len(x) > p:
        cov = np.atleast_2d(np.cov(x.T))
        if np.linalg.matrix_rank(cov) == p and np.linalg.slogdet(cov)[0] > 0:
            gh = 0.5 * (p * np.log(2 * np.pi * np.e) + np.linalg.slogdet(cov)[1])
    return dict(
        Shannon=sh, ShannonCheck=high, NumericSE=se, Renyi2=re, SelfFraction=frac, Gaussian=gh
    )


def baseline(cases):
    if len(cases) != 1:
        raise ValueError("Use make_scales for multiple studies")
    c = next(iter(cases.values()))
    sc = estimate(c.x[c.keep[:, 0], 0])
    check(sc, c.features)
    return sc


def prepare(c, scale):
    d = len(c.features)
    c.nmd, meta = clinical_nmd(
        c.y,
        range(d),
        c.ry,
        "Normal",
        log_columns=tuple(
            j for j, f in enumerate(c.features) if c.scales[1][f] != "raw" or (c.ry[:, j] < 0).any()
        ),
    )
    c.ref, c.mu, c.sd, status = prepare_reference(c.ry)
    if c.ref is None or meta["n"] != len(c.ry) or not np.isfinite(c.nmd[c.keep]).all():
        raise ValueError(f"{c.name} Normal: {status} / {meta['status']}")
    c.shrink = meta["shrinkage"]
    c.dist = (c.y - c.mu) / c.sd
    c.z = (c.x - scale["center"]) / scale["sd"]
    c.zref = (c.rx - scale["center"]) / scale["sd"]
    c.h = scale["h"]
    c.power = dict.fromkeys(c.weeks, 10)


@lru_cache(maxsize=12)
def nodes(dim, power):
    u = qmc.Sobol(dim, scramble=True, seed=20261101).random_base2(power)
    return ndtri(np.clip(u, 1.0e-15, 1.0 - 1.0e-15))


def perm_entropy(x, h, a, power):
    n, p = x.shape
    noise = nodes(p, power)
    q = len(noise)
    offset = (noise**2).sum(1) / 2
    totals = np.zeros((a.shape[1], 2))
    chunk = max(1, min(24, 12000000 // (n * q)))
    for start in range(0, n, chunk):
        labels = a[start : start + chunk]
        u = (x[start : start + chunk, None] + h * noise).reshape(-1, p)
        kernel = cdist(u, x, "sqeuclidean")
        kernel *= -0.5 / h**2
        np.exp(kernel, out=kernel)
        sums = kernel.sum(1, keepdims=True)
        for col in range(0, a.shape[1], 256):
            end = col + 256
            weights = a[:, col:end]
            mix = kernel @ weights
            mask = labels[:, col:end]
            size = (len(labels), q, weights.shape[1])
            own = np.where(mask[:, None, :] > 0, mix.reshape(size), (sums - mix).reshape(size))
            if own.min() <= 0:
                other = kernel @ (1 - weights)
                own = np.where(mask[:, None, :] > 0, mix.reshape(size), other.reshape(size))
            np.log(own, out=own)
            scores = own.mean(1) + offset.mean()
            totals[col:end, 0] += (scores * mask).sum(0)
            totals[col:end, 1] += (scores * (1 - mask)).sum(0)
    counts = np.stack([a.sum(0), n - a.sum(0)], axis=1)
    est = 0.5 * p * np.log(2 * np.pi * np.e * h * h) + np.log(counts) - totals / counts
    return est[:, 0] - est[:, 1]


def visit(c, k, a):
    sel = c.keep[:, k]
    x = c.z[sel, k]
    y = c.dist[sel, k]
    v = c.nmd[sel, k]
    week = c.weeks[k]
    observed = []
    scores = []
    for i, arm in enumerate(c.arms):
        group = c.group[sel] == i
        entropy = entropy_reference(x[group], c.h)
        info = dual_scores(x[group], c.h, 11)[:, 0]
        energy, cont = energy_u(y[group], c.ref, True)
        observed.append(
            dict(
                Study=c.name,
                Week=week,
                Group=arm,
                N=int(group.sum()),
                NMD=v[group].mean(),
                Energy=energy,
                **entropy,
            )
        )
        for idx, nd, sh, en in zip(np.flatnonzero(sel)[group], v[group], info, cont, strict=True):
            scores.append(
                dict(
                    Study=c.name,
                    Week=week,
                    Group=arm,
                    Trial=c.study[idx],
                    USUBJID=c.ids[idx],
                    NMD=nd,
                    Shannon=sh,
                    Energy=en,
                )
            )
    perm = {}
    if a:
        for j, (sub, labels) in a.items():
            mask = (c.group[sel] == j) | (c.group[sel] == len(c.arms) - 1)
            ids = labels[sel[sub]]
            counts = ids.sum(axis=0)
            if min(counts.min(), len(ids) - counts.max()) < 2:
                raise ValueError(
                    f"{c.name} {week} 置换后有组不足两人，可选仅计算数值 / Too few after permutation, use estimates only"
                )
            values = v[mask]
            nmd = (values @ ids) / counts - (values @ (1 - ids)) / (len(values) - counts)
            e = labelings(y[mask], c.ref, ids)
            perm[j] = np.array(
                [nmd, e[:, 0] - e[:, 1], perm_entropy(x[mask], c.h, ids, c.power[week])]
            )
    return observed, scores, perm


def comparisons(c, g, values):
    rows = []
    ref = c.arms[-1]
    tab = g.set_index(["Week", "Group"])
    for mode in ("change", "raw"):
        batch = []
        for idx, arm in enumerate(c.arms[:-1]):
            for k, w in enumerate(c.weeks):
                if mode == "change" and not k:
                    continue
                for j, name in enumerate(PRIMARY):

                    def delta(wk):
                        return tab.at[(wk, arm), name] - tab.at[(wk, ref), name]

                    row = dict(
                        Study=c.name,
                        Week=w,
                        Group=arm,
                        Control=ref,
                        Metric=name,
                        Contrast=mode,
                        Difference=delta(w) - (delta(c.weeks[0]) if mode == "change" else 0),
                        Observed=np.nan,
                        P=np.nan,
                        Permutations=0,
                        Nodes=0,
                    )
                    if idx in values[k]:
                        series = values[k][idx][j]
                        if mode == "change":
                            series = series - values[0][idx][j]
                        pv, lo, hi, extreme = permutation_p(series)
                        row.update(
                            Observed=series[0],
                            P=pv,
                            Permutations=len(series) - 1,
                            Nodes=2 ** c.power[w] if j == 2 else 0,
                            Extreme=extreme,
                            MC_Low=lo,
                            MC_High=hi,
                        )
                    batch.append(row)
        for r, pv in zip(batch, holm([v["P"] for v in batch]), strict=True):
            r.update(Holm=pv, Tests=len(batch), Significance=stars(pv) if np.isfinite(pv) else "—")
        rows.extend(batch)
    return rows


def calculate(cases, scale, permutations, progress=print, lang="zh"):
    if permutations not in (9999, 999, 0):
        raise ValueError("Permutations: 9999, 999 or 0")
    groups, scores, tests, references = [], [], [], []
    total = sum(len(c.weeks) for c in cases.values())
    count = 0
    workers = max(1, min(5, (os.cpu_count() or 2) // 2))
    nodes(1, 1)
    with threadpool_limits(limits=1), ThreadPoolExecutor(max_workers=workers) as pool:
        cache = {}
        for name, c in cases.items():
            prepare(c, scale[name] if isinstance(scale.get(name), dict) else scale)
            a = {}
            if permutations:
                for j in range(len(c.arms) - 1):
                    sub = c.keep.any(1) & ((c.group == j) | (c.group == len(c.arms) - 1))
                    if not any(
                        len(set(c.group[sub & (c.study == trial)])) > 1
                        for trial in np.unique(c.study[sub])
                    ):
                        raise ValueError(
                            f"{name} {c.arms[j]} 分层内无可交换的两组 / No stratum permits a comparison"
                        )
                    a[j] = sub, assignments(c.group[sub] == j, c.study[sub], permutations)
                for power in set(c.power.values()):
                    nodes(c.z.shape[-1], power)
            jobs = {pool.submit(visit, c, k, a): k for k in range(len(c.weeks))}
            key = (c.zref.shape, c.zref.tobytes(), c.h)
            if key not in cache:
                cache[key] = entropy_reference(c.zref, c.h)
            references.append(dict(Study=name, N=len(c.rx), **cache[key]))
            done = {}
            for job in as_completed(jobs):
                k = jobs[job]
                done[k] = job.result()
                count += 1
                progress(f"{name}  {c.weeks[k]}    ·    {count} / {total}")
            obs, vals = [], []
            for k in range(len(c.weeks)):
                gr, pts, pv = done[k]
                obs.extend(gr)
                scores.extend(pts)
                vals.append(pv)
            groups.extend(obs)
            tests.extend(comparisons(c, pd.DataFrame(obs), vals))
    stats = (
        pd.DataFrame(tests)
        if tests
        else pd.DataFrame(
            columns=[
                "Study",
                "Week",
                "Group",
                "Control",
                "Metric",
                "Contrast",
                "Difference",
                "Observed",
                "P",
                "Permutations",
                "Nodes",
                "Holm",
                "Tests",
                "Significance",
            ]
        )
    )
    return pd.DataFrame(groups), pd.DataFrame(scores), stats, pd.DataFrame(references)
