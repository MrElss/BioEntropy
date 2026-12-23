from hashlib import sha256
from zlib import crc32
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist
from threadpoolctl import threadpool_limits
from comparison_statistics import SEED, assignments, holm, permutation_p, stars
from dual_entropy import evaluate, kernel_base, scores
from energy_distance import energy_u, labelings
from joint_statistics import prepare, visit, entropy_reference, PRIMARY


def identity(c, mask):
    return [(str(i), str(j)) for i, j in zip(c.study[mask], c.ids[mask])]


def paired(c, mask, w, n):
    keys = identity(c, mask)
    seed = (
        [SEED, 24, int(w)]
        if str(w).isdigit() and c.phase == 24
        else [SEED, crc32(str(c.phase).encode()), crc32(str(w).encode())]
    )
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    vec = dict(zip(sorted(keys), rng.integers(0, 2, size=(n, len(keys)), dtype=np.int8).T))
    a = np.ones((len(keys), n + 1))
    a[:, 1:] = np.stack([vec[k] for k in keys])
    return np.vstack([a, 1 - a])


def target_weights(labels, trial, shares):
    out = np.zeros_like(labels, dtype=float)
    for key, weight in shares.items():
        mask = trial == key
        count = labels[mask].sum(0)
        if count.min() < 1:
            raise ValueError(f"{key} 有组缺少试验来源 / Missing stratum")
        out[mask] = labels[mask] * (weight / count)
    return out


def weighted_ed(y, ref, wt):
    mat = cdist(y, y)
    base = 2 * cdist(y, ref).mean(1)
    r = len(ref)
    q = cdist(ref, ref).sum() / (r * (r - 1))
    return base @ wt - (wt * (mat @ wt)).sum(0) / (1 - (wt * wt).sum(0)) - q


def contrast(c, k, sel, lab, paired_at=None, shares=None):
    x = c.z[sel, k]
    v = c.nmd[sel, k]
    y = c.dist[sel, k]
    if paired_at is not None:
        x = np.vstack((x, c.z[sel, paired_at]))
        v = np.r_[v, c.nmd[sel, paired_at]]
        y = np.vstack((y, c.dist[sel, paired_at]))
    count = lab.sum(0)
    if min(count.min(), len(lab) - count.max()) < 2:
        raise ValueError(
            f"{c.name} {c.weeks[k]} 置换后各组需至少 2 人 / At least two per group required"
        )
    if shares is None:
        A, B = lab / count, (1 - lab) / (len(lab) - count)
        e = labelings(y, c.ref, lab)
        weights = None
    else:
        weights = A, B = tuple(
            target_weights(side, c.study[sel], shares) for side in (lab, 1 - lab)
        )
        e = np.column_stack([weighted_ed(y, c.ref, z) for z in weights])
    md = v @ (A - B)
    hs = evaluate(x, c.h, lab, 11, weights) if lab.shape[1] > 1 else None
    obs = []
    for t, wt in enumerate((A, B)):
        g = wt[:, 0] > 0
        if shares is None:
            h = scores(x[g], c.h, 11).mean(0)
        else:
            from dual_entropy import nodes

            u = nodes(x.shape[1], 11)
            h = np.zeros(2)
            for i in np.flatnonzero(g):
                dx = (x[i] - x[g]) / c.h
                lp = np.log(np.exp(-0.5 * (dx * dx).sum(1) - u @ dx.T) @ wt[g, 0])
                h += wt[i, 0] * (
                    kernel_base(x.shape[1], c.h) - np.array([lp[:1024].mean(), lp.mean()])
                )
        obs.append(np.array([v @ wt[:, 0], e[0, t], *h]))
    if hs is None:
        hs = (obs[0] - obs[1])[2:, None]
    result = np.vstack([md, e[:, 0] - e[:, 1], hs])
    if not np.allclose(result[:, 0], obs[0] - obs[1], atol=2e-9, rtol=1e-10):
        raise ArithmeticError("Observed contrast inconsistent")
    return result, np.array(obs), int(count[0]), int(len(x) - count[0])


def risks(vec):
    p, lo, hi, num = permutation_p(vec)
    return p, lo, hi, num


def flag(a, b):
    if not np.isfinite(a + b):
        return ""
    return ", ".join(str(v) for v in [0.05, 0.01, 0.001] if (a < v) != (b < v))


def compare(c, n, progress):
    rows = []
    plan = []
    people = []
    weights = []
    cut = c.weeks.index(c.phase) if c.phase is not None else len(c.weeks) - 1
    if cut == 0:
        raise ValueError("转药周须晚于基线 / Check transition visit")
    src, num = np.unique(c.study[c.keep[:, 0]], return_counts=True)
    shares = dict(zip(src, num / num.sum()))
    for k, w in enumerate(c.weeks):
        for j, arm in enumerate(c.arms):
            sel = c.keep[:, k] & (c.group == j)
            for key, share in shares.items():
                count = int((sel & (c.study == key)).sum())
                weights.append(
                    dict(
                        Study=c.name,
                        Week=w,
                        Group=arm,
                        Trial=key,
                        N=count,
                        Actual=count / sel.sum(),
                        BaselineShare=share,
                    )
                )

    def record(fam, j, k, res, ref=None, mask=None, tag="change", permset=None):
        data, obs, n1, n2 = res
        if ref is not None:
            data = data - ref[0]
        for i, m in enumerate(PRIMARY):
            r = 3 if i == 2 else i
            p, lo, hi, ext = risks(data[i])
            rows.append(
                dict(
                    Study=c.name,
                    Group=c.arms[j],
                    Control=c.arms[-1] if tag != "within" else c.arms[j],
                    Week=c.weeks[k],
                    Metric=m,
                    Analysis=fam,
                    Contrast=tag,
                    ReferenceVisit=(
                        c.phase if tag == "within" else c.weeks[0] if ref is not None else ""
                    ),
                    ArmN=n1,
                    ControlN=n2,
                    ArmValue=obs[0, i],
                    ControlValue=obs[1, i],
                    ArmBase=ref[1][0, i] if ref is not None else np.nan,
                    ControlBase=ref[1][1, i] if ref is not None else np.nan,
                    BaseN1=ref[2] if ref is not None else np.nan,
                    BaseN2=ref[3] if ref is not None else np.nan,
                    Difference=data[i, 0],
                    Observed=data[i, 0],
                    CheckDifference=data[r, 0],
                    P=p,
                    CheckP=risks(data[r])[0],
                    MC_Low=lo,
                    MC_High=hi,
                    Extreme=ext,
                    Permutations=n,
                    Nodes=1024 if i == 2 else 0,
                    ReviewNodes=2048 if i == 2 else 0,
                    Plan=permset,
                )
            )

    def note(fam, j, mask, lab, w):
        z = sha256(lab.astype(np.uint8).tobytes()).hexdigest()
        title = f"{fam} | {c.arms[j]} | {w}"
        for ix in np.flatnonzero(mask):
            people.append((title, c.study[ix], c.ids[ix], c.arms[c.group[ix]]))
        plan.append(
            dict(
                Plan=title,
                Study=c.name,
                Group=c.arms[j],
                N=int(mask.sum()),
                Week=w,
                Seed=SEED,
                LabelHash=z,
            )
        )
        return title

    def labels(sel, j):
        if n and not any(
            len(set(c.group[sel & (c.study == t)])) > 1 for t in np.unique(c.study[sel])
        ):
            raise ValueError(f"{c.name} {c.arms[j]} 分层内无可交换的两组 / No exchangeable stratum")
        return assignments(c.group[sel] == j, c.study[sel], n)

    for j, arm in enumerate(c.arms[:-1]):
        two = (c.group == j) | (c.group == len(c.arms) - 1)
        saved = {}
        for fam, stop in [("Full", len(c.weeks) - 1), ("Primary", cut)]:
            sub = two & c.keep[:, : stop + 1].any(1)
            lab = labels(sub, j)
            planid = note(fam, j, sub, lab, c.weeks[stop])
            for k in range(stop + 1):
                sel = sub & c.keep[:, k]
                a = lab[sel[sub]]
                key = (k, sha256(a.tobytes()).hexdigest())
                if key not in saved:
                    progress(f"{c.name}   {arm}   {fam}   {c.weeks[k]}")
                    saved[key] = contrast(c, k, sel, a)
                val = saved[key]
                if not k:
                    base = val
                if fam == "Full":
                    record("Visit", j, k, val, tag="raw", permset=planid)
                if k:
                    record(fam, j, k, val, base, permset=planid)
        for fam in ["Paired", "Fixed", "Weighted"]:
            if fam == "Weighted" and len(src) < 2:
                continue
            fixed = two & c.keep.all(1)
            once = None
            for k in range(1, len(c.weeks)):
                progress(f"{c.name}   {arm}   {fam}   {c.weeks[k]}")
                if fam == "Paired":
                    sub = two & c.keep[:, 0] & c.keep[:, k]
                elif fam == "Fixed":
                    sub = fixed
                else:
                    sub = two & c.keep.any(1)
                if min((sub & (c.group == t)).sum() for t in (j, len(c.arms) - 1)) < 2:
                    plan.append(
                        dict(Plan=fam, Study=c.name, Group=arm, Week=c.weeks[k], Status="N < 2")
                    )
                    continue
                wt = shares if fam == "Weighted" else None
                if not once or fam == "Paired":
                    lab = labels(sub, j)
                    p = note(fam, j, sub, lab, c.weeks[k] if fam == "Paired" else "All")
                    base = contrast(c, 0, sub & c.keep[:, 0], lab[c.keep[sub, 0]], shares=wt)
                    once = True
                val = contrast(c, k, sub & c.keep[:, k], lab[c.keep[sub, k]], shares=wt)
                record(fam, j, k, val, base, permset=p)
    if cut < len(c.weeks) - 1:
        for j, arm in enumerate(c.arms):
            for k in range(cut + 1, len(c.weeks)):
                sel = (c.group == j) & c.keep[:, cut] & c.keep[:, k]
                if sel.sum() < 2:
                    plan.append(
                        dict(
                            Plan="Extension",
                            Study=c.name,
                            Group=arm,
                            Week=c.weeks[k],
                            Status="N < 2",
                        )
                    )
                    continue
                progress(f"{c.name}   {arm}   {c.phase} → {c.weeks[k]}")
                lab = paired(c, sel, c.weeks[k], n)
                p = note("Extension", j, sel, lab, c.weeks[k])
                record("Extension", j, k, contrast(c, k, sel, lab, cut), tag="within", permset=p)
    L = len(c.weeks)
    for name in ["Primary", "Full", "Paired", "Fixed", "Weighted", "Extension", "Visit"]:
        for early in (
            [False, True] if name in ("Paired", "Fixed", "Weighted") and cut < L - 1 else [False]
        ):
            group = [
                z
                for z in rows
                if z["Analysis"] == name and (not early or c.weeks.index(z["Week"]) <= cut)
            ]
            if not group:
                continue
            num = 3 * (
                (L - 1 - cut) * len(c.arms)
                if name == "Extension"
                else (len(c.arms) - 1)
                * (cut if name == "Primary" or early else L if name == "Visit" else L - 1)
            )

            def adjust(key):
                return holm([z[key] for z in group] + [np.nan] * (num - len(group)))

            for z, p, q in zip(group, adjust("P"), adjust("CheckP")):
                if early:
                    z.update(EarlyHolm=p, EarlyReviewHolm=q, EarlyTests=num, EarlyFlag=flag(p, q))
                else:
                    z.update(
                        Holm=p,
                        CheckHolm=q,
                        Tests=num,
                        Significance=stars(p) if np.isfinite(p) else "—",
                        Threshold=flag(p, q),
                        RawFlag=flag(z["P"], z["CheckP"]),
                    )
    c.tables = [
        pd.DataFrame(rows),
        pd.DataFrame(plan),
        pd.DataFrame(people, columns=["Plan", "Trial", "ID", "Group"]),
        pd.DataFrame(weights),
    ]
    use = [
        z
        for z in rows
        if z["Analysis"] in ("Primary", "Visit")
        or (z["Analysis"] == "Full" and c.weeks.index(z["Week"]) > cut)
    ]
    return use


def calculate(cases, scale, permutations, progress=print, lang="zh"):
    if permutations not in (9999, 999, 0):
        raise ValueError("0/999/9999")
    obs = []
    pts = []
    tests = []
    refs = []
    with threadpool_limits(limits=1):
        for name, c in cases.items():
            prepare(c, scale[name])
            refs.append(dict(Study=name, N=len(c.rx), **entropy_reference(c.zref, c.h)))
            for k in range(len(c.weeks)):
                g, p, _ = visit(c, k, {})
                obs.extend(g)
                pts.extend(p)
            tests.extend(compare(c, permutations, progress))
    frame = (
        pd.DataFrame(tests)
        if tests
        else pd.DataFrame(
            columns=[
                "Study",
                "Week",
                "Metric",
                "Group",
                "Control",
                "Contrast",
                "Difference",
                "Observed",
                "P",
                "Holm",
                "Permutations",
                "Nodes",
                "Tests",
                "Significance",
            ]
        )
    )
    return pd.DataFrame(obs), pd.DataFrame(pts), frame, pd.DataFrame(refs)
