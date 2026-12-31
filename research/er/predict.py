"""Fixed four-fold count tables. Each observation carries separate keys and label."""

from collections import Counter, defaultdict

import numpy as np
from base import ck

binary = {"mayor", "occupied", "paid_last", "paid_end", "paid_next"}


def table(rows, hold):
    stats = [defaultdict(lambda: [0, 0.0]) for _ in range(4)]
    for _ix, f, _j, _a, _t, _rd, x, y in rows:
        if f == hold:
            continue
        for level, k in enumerate([(), x[:1], x[:3], x]):
            z = stats[level][tuple(k)]
            z[0] += 1
            z[1] += y
    for r in rows:
        if r[1] != hold:
            continue
        x = r[-2]
        n, s = stats[0][()]
        if not n:
            yield r, None, None
            continue
        p = s / n
        pred = []
        fall = []
        for pos, k in enumerate([x[:1], x[:3], x], 1):
            n, s = stats[pos][tuple(k)]
            p = (s + 20 * p) / (20 + n)
            pred.append(p)
            fall.append(int(not n))
        yield r, pred, fall


def other(rows, hold):
    # independently construct leave-one-fold-out totals by subtraction
    counts = Counter()
    sums = Counter()
    for _ix, f, _j, _a, _t, _rd, x, y in rows:
        for size in (0, 1, 3, 5):
            key = tuple(x[:size])
            for h in (-1, f):
                counts[h, key] += 1
                sums[h, key] += y
    for r in rows:
        if r[1] != hold:
            continue
        p = 0
        result = []
        for size in (0, 1, 3, 5):
            k = tuple(r[-2][:size])
            n = counts[-1, k] - counts[hold, k]
            s = sums[-1, k] - sums[hold, k]
            if not size and not n:
                break
            p = s / n if not size else (s + 20 * p) / (n + 20)
            if size:
                result.append(p)
        yield result


def bootstrap(z, seed, reps=10000):
    rng = np.random.default_rng(seed)
    ordered = [np.asarray(z[k], dtype=float) for k in sorted(z) if z[k]]
    n = sum(len(x) for x in ordered)
    samples = []
    for values in ordered:
        ix = rng.integers(0, len(values), (reps, len(values)))
        sums = np.empty((reps, values.shape[1]))
        for first in range(0, reps, 200):
            sums[first : first + 200] = values[ix[first : first + 200]].sum(1)
        samples.append(sums)
    result = sum(samples) / n
    q = np.quantile(result, [0.025, 0.975], axis=0)
    # Another reconstruction uses opening multiplicities and sorted linear endpoints.
    gen = np.random.Generator(np.random.PCG64(seed))
    other_sum = np.zeros_like(result)
    for values in ordered:
        for trial in range(reps):
            draw = gen.integers(len(values), size=len(values))
            other_sum[trial] += np.bincount(draw, minlength=len(values)) @ values
    sorted_values = np.sort(other_sum / n, axis=0)
    for j, p in enumerate((0.025, 0.975)):
        r = (reps - 1) * p
        i = int(r)
        w = r - i
        np.testing.assert_allclose(
            q[j], (1 - w) * sorted_values[i] + w * sorted_values[i + 1], atol=1e-10, rtol=0
        )
    return q.T.tolist()


def evaluate(bank, emit):
    summary = {}
    cal = defaultdict(lambda: [0, 0.0, 0.0])
    coverage = Counter()
    for (asset, label), rows in sorted(bank.items()):
        binary_task = label in binary
        obs = defaultdict(list)
        for h in range(4):
            for (r, p, fall), alt in zip(table(rows, h), other(rows, h), strict=True):
                i, f, j, a, t, rd, x, y = r
                if not p:
                    ck(not alt, "unknown")
                    continue
                ck(max(abs(u - v) for u, v in zip(p, alt, strict=True)) <= 1e-10, "prediction")
                loss = [(q - y) ** 2 if binary_task else abs(q - y) for q in p]
                mechanical = x[2] == 1 and not x[3]
                emit("oof", [i, a, j, t, asset, label, f, rd, y, *p, *loss, *fall])
                coverage[a, asset, label, f, j, min(3, (rd - 1) // 4)] += 1
                item = (i, f, j, y, loss, fall)
                obs[a].append(item)
                if asset == "first_big" and a == "Q" and not mechanical:
                    obs["Q_nonmechanical"].append(item)
                if binary_task:
                    for pos, q in enumerate(p):
                        z = cal[a, asset, label, pos, min(9, int(q * 10))]
                        z[0] += 1
                        z[1] += q
                        z[2] += y
        for arm, z in obs.items():
            n = len(z)
            positive = sum(x[3] for x in z)
            unique = len({x[0] for x in z})
            score = np.mean([x[4] for x in z], axis=0)
            back = np.mean([x[5] for x in z], axis=0)
            enough = unique >= 100 and (not binary_task or min(positive, n - positive) >= 20)
            emit(
                "errors",
                [
                    asset,
                    label,
                    arm,
                    n,
                    unique,
                    positive,
                    *score,
                    *back,
                    score[1] - score[2],
                    score[0] - score[2],
                    score[0] - score[1],
                    int(enough),
                ],
            )
            if asset == "first_big" and label == "mayor" and arm.startswith("Q"):
                groups = defaultdict(list)
                folds = []
                for k in range(4):
                    v = [q for q in z if q[1] == k]
                    wins = sum(q[3] for q in v)
                    folds.append(
                        [len(v), wins, float(np.mean([q[4][1] - q[4][2] for q in v])) if v else 0]
                    )
                for _i, f, j, _y, pos, _ in sorted(z):
                    groups[f, j].append([pos[1] - pos[2]])
                ci = bootstrap(groups, 27301)[0]
                delta = float(score[1] - score[2])
                coverage_ok = (
                    n >= 300
                    and min(positive, n - positive) >= 40
                    and all(0 < y < k for k, y, _ in folds)
                )
                summary[arm] = dict(
                    n=n,
                    yes=positive,
                    score=score.tolist(),
                    fallback=back.tolist(),
                    ci=ci,
                    folds=folds,
                    delta=delta,
                    rel=delta / float(score[1]) if score[1] else None,
                    coverage=coverage_ok,
                    subgroup=enough,
                )
    for a, k, pos, m in sorted({k[:4] for k in cal}):
        for h in range(10):
            n, p, y = cal[a, k, pos, m, h]
            emit(
                "calibration",
                [a, k, pos, "ABC"[m], h, n, p / n if n else None, y / n if n else None],
            )
    for k, n in sorted(coverage.items()):
        emit("coverage", [*k, n])
    return summary
