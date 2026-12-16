"""R40 pre-specified decisions. Ties measured in twelfths."""

from statistics import mean

from r40_plan import require


def units(g: dict) -> int:
    group = g["ranking_groups"][0]
    return 12 // len(group) if g["spec"]["seat"] in group else 0


def metrics(games: list) -> dict:
    scores = []
    for g in games:
        s = {int(k): v for k, v in g["scores"].items()}
        scores.append((4 * s[g["spec"]["seat"]] - sum(s.values())) / 3)
    return dict(
        n=len(games),
        units=sum(map(units, games)),
        share=mean(map(units, games)) / 12,
        solo=mean(units(g) == 12 for g in games),
        rank=mean(g["rank"] for g in games),
        last=mean(g["last"] for g in games),
        margin=mean(scores),
    )


def summary(games: list) -> dict:
    return dict(
        **metrics(games),
        seats=[metrics([g for g in games if g["spec"]["seat"] == s]) for s in range(4)],
    )


def hardest(games: list, width: int, n: int) -> list:
    require(len(games) == width * n, "incomplete screen")

    def key(i: int) -> tuple:
        group = games[i * width : i * width + width]
        require([g["spec"]["seat"] for g in group] == list(range(4)) * (width // 4), "seat")
        return sum(map(units, group)), -sum(g["rank"] for g in group), i

    return sorted(range(n), key=key)


def retain(h: list, u: list) -> bool:
    require(len(h) == len(u) == 1024, "incomplete retest")
    return (
        20 * (sum(map(units, u)) - sum(map(units, h))) >= 12 * 1024
        and 10 * (sum(g["rank"] for g in h) - sum(g["rank"] for g in u)) >= 1024
    )


def select(dev: dict, arms: str) -> dict:
    base = dev["Elite"]["units"]
    scores = {}
    for arm in arms:
        rows = [dev[arm + str(i)] for i in (1, 2, 3)]
        require(all(r["n"] == 512 for r in rows) and dev["Elite"]["n"] == 512, "partial dev")
        total = sum(r["units"] for r in rows)
        if (total - 3 * base) * 100 >= 3 * 512 * 12 * 3 and sum(
            r["units"] > base for r in rows
        ) >= 2:
            scores[arm] = (-total, sum(r["rank"] for r in rows), sum(r["last"] for r in rows), arm)
    if not scores:
        return dict(winner=None)
    arm = min(scores, key=scores.__getitem__)
    middle = sorted(range(1, 4), key=lambda i: dev[arm + str(i)]["units"])[1]
    return dict(winner=arm + str(middle))


def confirm(pairs: list) -> dict:
    import numpy as np

    rng = np.random.default_rng(2026121701)
    require(len(pairs) == 4, "batches")
    batches: list[dict] = []
    boot = np.zeros(20000)
    absolute = np.zeros(20000)
    for candidate, elite in pairs:
        require(len(candidate) == len(elite) == 512, "pairs")
        delta = []
        for i, (a, b) in enumerate(zip(candidate, elite, strict=True)):
            require(
                a["spec"] == b["spec"]
                and a["rows"] == b["rows"]
                and a["streams"] == b["streams"]
                and a["spec"]["seat"] == i % 4,
                "pair",
            )
            delta.append((units(a) - units(b)) / 12)
        for s in range(4):
            d = np.array(delta[s::4])
            indices = rng.integers(0, 128, (20000, 128))
            boot += d[indices].mean(axis=1) / 16
            shares = np.array([units(g) / 12 for g in candidate[s::4]])
            absolute += shares[indices].mean(axis=1) / 16
        batches.append(
            dict(
                challenger=summary(candidate),
                elite=summary(elite),
                delta=mean(delta),
                passed=sum(map(units, candidate)) * 5 >= 2 * 512 * 12,
            )
        )
    return dict(
        batches=batches,
        passed=sum(b["passed"] for b in batches),
        gain=mean(b["delta"] for b in batches),
        share_ci=np.percentile(absolute, [2.5, 97.5]).tolist(),
        ci=np.percentile(boot, [2.5, 97.5]).tolist(),
    )
