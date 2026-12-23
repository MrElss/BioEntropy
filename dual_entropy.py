from functools import lru_cache
import os
import numpy as np
from scipy.special import ndtri
from scipy.stats import qmc
from scipy.spatial.distance import cdist


@lru_cache(maxsize=24)
def nodes(dim, power):
    return ndtri(
        np.clip(qmc.Sobol(dim, scramble=True, seed=20261101).random_base2(power), 1e-15, 1 - 1e-15)
    )


def kernel_base(d, h):
    return 0.5 * d * np.log(2 * np.pi * np.e * h * h)


def scores(x, h, power):
    x = np.asarray(x, float)
    n, d = x.shape
    u = nodes(d, power)
    q = len(u)
    if n > 25 and not os.getenv("BIOENTROPY_CPU"):
        from cuda_mix import accelerated

        avg = accelerated(x, h, u, None, None, False)
        if avg is not None:
            return kernel_base(d, h) + np.log(n) - avg
    vals = np.empty((n, 2))
    step = max(1, min(40, 3000000 // (n * q)))
    for i in range(0, n, step):
        z = x[i : i + step]
        v = cdist((z[:, None, :] + u * h).reshape(-1, d), x, "sqeuclidean")
        v *= -0.5 / h**2
        np.exp(v, out=v)
        lp = np.log(v.sum(1)).reshape(len(z), q) + (u * u).sum(1) * 0.5
        vals[i : i + len(z)] = (
            kernel_base(d, h)
            + np.log(n)
            - np.column_stack([lp[:, : (q // 4 if q == 65536 else q // 2)].mean(1), lp.mean(1)])
        )
    return vals


def cpu(x, h, u, a, b, uniform):
    n, d = x.shape
    r = a.shape[1]
    q = len(u)
    off = (u * u).sum(1) * 0.5
    out = np.zeros((2, r))
    step = max(1, min(8, 2500000 // (q * n)))
    for i in range(0, n, step):
        z = x[i : i + step]
        K = cdist((z[:, None, :] + h * u).reshape(-1, d), x, "sqeuclidean")
        K *= -0.5 / h**2
        np.exp(K, out=K)
        for j in range(0, r, 128):
            t = slice(j, j + 128)
            A, B = a[:, t], b[:, t]
            sign = B[i : i + len(z)] - A[i : i + len(z)]
            if uniform:
                mix = K @ (A > 0).astype(float)
                rem = K.sum(1, keepdims=True) - mix
                if (rem < 1e-8 * mix).any():
                    rem = K @ (B > 0).astype(float)
                mix *= A.max(0)
                rem *= B.max(0)
            else:
                mix = K @ A
                rem = K @ B
            val = np.where(
                sign[:, None, :] < 0, mix.reshape(len(z), q, -1), rem.reshape(len(z), q, -1)
            )
            np.log(val, out=val)
            val += off[None, :, None]
            out[0, t] += (val[:, : (q // 4 if q == 65536 else q // 2)].mean(1) * sign).sum(0)
            out[1, t] += (val.mean(1) * sign).sum(0)
    return out


def evaluate(x, h, lab, power, weights=None):
    x = np.ascontiguousarray(x, dtype=float)
    u = nodes(x.shape[1], power)
    if weights is not None:
        a, b = weights
    else:
        a = lab / lab.sum(0)
        b = (1 - lab) / (len(lab) - lab.sum(0))
    if (np.minimum(a.sum(0), b.sum(0)) < 0.99999999).any():
        raise ValueError("无有效置换分组 / Empty group")
    if weights is None and len(x) < 62 and lab.shape[1] > 128:
        flip = lab[0] == 0
        code = (1 << np.arange(len(x))) @ (lab.astype(bool) ^ flip)
        bits, inv = np.unique(code, return_inverse=True)
        if len(bits) < len(code) * 0.95:
            sub = ((bits[None, :] >> np.arange(len(x))[:, None]) & 1).astype(float)
            return evaluate(x, h, sub, power)[:, inv.reshape(-1)] * np.where(flip, -1, 1)
    value = None
    if a.shape[1] >= 50 and not os.getenv("BIOENTROPY_CPU"):
        from cuda_mix import accelerated

        value = accelerated(x, h, u, a, b, weights is None)
    if value is None:
        value = cpu(x, h, u, a, b, weights is None)
    if not np.isfinite(value).all():
        raise ArithmeticError("积分失败 / Invalid entropy integral")
    return value
