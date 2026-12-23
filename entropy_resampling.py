import numpy as np
from scipy.stats import qmc
from scipy.special import ndtri


def weighted_entropy(x, h, weights, power=11, reps=4, seed=20261030):

    weights = np.asarray(weights, float)
    assert np.allclose(weights.sum(1), 1) and (weights >= 0).all()
    n, p = x.shape
    base = 0.5 * p * np.log(2 * np.pi * np.e * h * h)
    answer = np.full((reps, len(weights)), base)
    for r in range(reps):
        noise = ndtri(
            np.clip(
                qmc.Sobol(p, scramble=True, seed=seed + r).random_base2(power), 1e-15, 1 - 1e-15
            )
        )
        for i in range(n):
            delta = x[i] - x
            logs = -(np.sum(delta * delta, axis=1)[None, :] + 2 * h * (noise @ delta.T)) / (
                2 * h * h
            )
            shift = logs.max(1)
            kernel = np.exp(logs - shift[:, None])
            active = np.flatnonzero(weights[:, i] > 0)
            for start in range(0, len(active), 128):
                ix = active[start : start + 128]
                value = kernel @ weights[ix].T
                if (value <= 0).any():
                    raise FloatingPointError("density underflow")
                avg = (np.log(value) + shift[:, None]).mean(0)
                answer[r, ix] -= weights[ix, i] * avg
    return answer.mean(0), answer.std(0, ddof=1) / np.sqrt(reps)
