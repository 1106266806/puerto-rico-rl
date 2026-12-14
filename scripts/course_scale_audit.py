"""Audit all three nested levels and reconstruct the seed-level probe independently."""

import gzip
import hashlib
import io
import json
import os
import random
import sys
from pathlib import Path
from typing import Any

import psutil

os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
if os.name == "nt":
    psutil.Process().nice(psutil.IDLE_PRIORITY_CLASS)

# isort: off
import numpy as np  # noqa: E402
import torch  # noqa: E402
from final_noon_inventory import SCALE, ROOT, audit  # noqa: E402
from run_n08y_role_training import ROLE_SLOT  # noqa: E402
# isort: on

OUT = ROOT / "reports/evidence"
BASE = Path(SCALE)


def load(rel: str | Path) -> dict[str, Any]:
    return json.loads(gzip.decompress(audit(BASE / rel)[1]))


def save(key: str, data: dict) -> None:
    (OUT / f"report298_{key}.json").write_text(
        json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )


def check(condition: bool) -> None:
    if not condition:
        raise ValueError("audit failure")


def verify_levels() -> None:
    """Verify nested inputs, paired minibatches and saved training histories."""
    freeze = load("control/freeze.json.gz")
    digest = freeze["dataset"]
    seen = {}
    for split, n in (("train_add", 288), ("probe", 96), ("confirm", 128)):
        seeds = {r["seed"] for r in freeze["specs"][split]}
        check(len(seeds) == n and not seeds.intersection(seen) and max(seeds) < 2**60)
        seen.update(dict.fromkeys(seeds, split))
    results = {}
    short = {}
    for level in (1, 2, 4):
        if level > 1:
            digest, raw = audit(BASE / f"level{level}/nested.json.gz")
            nest = json.loads(gzip.decompress(raw))
            h, raw = audit(BASE / f"level{level}/shared-dataset.json.gz")
            check(nest["appended"] == h and nest["original"] == freeze["dataset"])
            dataset = json.loads(gzip.decompress(raw))
            check(dataset["n"] == 768 * (level - 1))
            for field in ("rows", "legal", "original", "target"):
                check(dataset[field][: len(short.get(field, []))] == short.get(field, []))
                if level == 2:
                    short[field] = dataset[field]
            for case, expected in dataset["cases"].items():
                check(audit(BASE / case)[0] == expected)
            check(len(dataset["cases"]) == dataset["n"])
        ends = load(f"level{level}/trained.json.gz")["ends"]
        check(len(ends) == 6)
        curves = {}
        for arm in "SD":
            curves[arm] = []
            for rep in range(3):
                end = next(e for e in ends if (e["arm"], e["replica"]) == (arm, rep))
                check(end["dataset_sha256"] == digest)
                order = np.random.default_rng(rep).integers(
                    0, 768 * level, size=(2048, 32), dtype=np.int64
                )
                check(hashlib.sha256(order.tobytes()).hexdigest() == end["sampling_sha256"])
                prior = []
                for step in range(128, 2049, 128):
                    h, raw = audit(BASE / f"level{level}/checkpoints/{arm}{rep}/{step:04d}.pt")
                    ck = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)
                    check(ck["step"] == len(ck["losses"]) == step)
                    check(ck["losses"][: len(prior)] == prior)
                    check(all(end[k] == v for k, v in ck["identity"].items()))
                    prior = ck["losses"]
                check(h == end["sha256"] and np.isfinite(prior).all())
                curves[arm].append(np.mean(np.array(prior).reshape(16, 128), axis=1).tolist())
        results[level] = dict(dataset=digest, curves=curves, ends=ends)
    save("levels", results)
    print("levels PASS", flush=True)


def estimate(v: np.ndarray, w: np.ndarray) -> list[float]:
    return [float(v.mean()), *np.quantile(w @ v, [0.00625, 0.99375]).tolist()]


def probe() -> None:
    """Reconstruct role changes and seed-paired contrasts from terminal ranks."""
    reg = load("control/freeze.json.gz")
    reference = load("control/probe.json.gz")
    arrays = {key: np.full((96, 8, 4), np.nan) for key in reference["stats"]}
    forks = opps = 0
    for spec in reg["specs"]["probe"]:
        path = Path("probe", spec["table"], f"{spec['index']:03d}-{spec['seat']}.json.gz")
        row = load(path)
        before = load(Path("control/predictions") / path)
        check(
            before == {k: row[k] for k in before}
            and row["spec"] == spec
            and row["source"]["replay_verified"]
        )
        check(
            row["root"]["original"] == before["original"]
            and row["root"]["legal"] == before["legal"]
        )
        orig = row["original"]
        legal = [a for a, _ in row["legal"]]
        ranks = {a: [] for a in legal}
        check(len(row["worlds"]) == 8 and len({w["world_seed"] for w in row["worlds"]}) == 8)
        for w in row["worlds"]:
            check([f["action"] for f in w["forks"]] == legal)
            for f in w["forks"]:
                place = 1
                for group in f["groups"]:
                    if spec["seat"] in group:
                        break
                    place += len(group)
                check(place == f["rank"] and place <= 4)
                ranks[f["action"]].append(place)
                forks += 1
        opportunity = min(sum(v[:4]) for v in ranks.values()) < sum(ranks[orig][:4])
        opps += opportunity

        def gain(action, ranks=ranks, orig=orig):
            return (sum(ranks[orig][4:]) - sum(ranks[action][4:])) / 4

        predictions = row["predictions"]
        for name, arr in arrays.items():
            p = (
                predictions[name]
                if name in predictions
                else np.mean([predictions[name + "_" + str(i)] for i in range(3)], axis=0)
            )
            best = min((a for a in legal if a != orig), key=lambda a: (-p[ROLE_SLOT[a]], a))
            changed = p[ROLE_SLOT[best]] > 0.10
            arr[spec["index"], 4 * int(spec["table"] == "T_X") + spec["seat"]] = (
                opportunity * gain(best),
                changed * gain(best),
                changed,
                opportunity,
            )
    rng = random.Random(20261211)
    w = (
        np.array(
            [
                np.bincount([rng.randrange(96) for _ in range(96)], minlength=96)
                for _ in range(10000)
            ]
        )
        / 96
    )
    check(opps == reference["opportunities"])
    for key, arr in arrays.items():
        check(np.isfinite(arr).all())
        stats = reference["stats"][key]
        for j, metric in enumerate(("ranking", "actual")):
            v = arr[:, :, j].mean(axis=1)
            np.testing.assert_allclose(
                estimate(v, w), [stats[metric]["mean"], *stats[metric]["ci"]], atol=1e-12
            )
        check(stats["changed"] == arr[:, :, 2].sum())
        check(stats["retained"] == 768 - stats["changed"])
        changes = arr[:, :, 1][arr[:, :, 2] == 1]
        check(stats["outcomes"] == [int((np.sign(changes) == s).sum()) for s in (1, 0, -1)])
        np.testing.assert_allclose(stats["within"], arr[:, :, 0].sum() / opps)
        stats["opportunity_changes"] = int((arr[:, :, 2] * arr[:, :, 3]).sum())
        stats["opportunity_contribution"] = float((arr[:, :, 1] * arr[:, :, 3]).mean())
        stats["other_contribution"] = float((arr[:, :, 1] * (1 - arr[:, :, 3])).mean())
    s1, d1, s4, d4 = (arrays[k + "_2048"][:, :, 0].mean(axis=1) for k in ("S1", "D1", "S4", "D4"))
    g2, g4 = s4 - s1, d4 - d1
    for key, v in dict(G2=g2, G4=g4, extra=g4 - g2, depth4=d4 - s4).items():
        item = reference["contrasts"][key]
        np.testing.assert_allclose(estimate(v, w), [item["mean"], *item["ci"]], atol=1e-12)
    passed = (
        all(
            estimate(v, w)[0] >= m and estimate(v, w)[1] > 0
            for v, m in ((g4, 0.05), (g4 - g2, 0.03), (d4 - s4, 0.05))
        )
        and arrays["D4_2048"][:, :, 1].mean() > 0
    )
    check(passed == reference["passed"])
    reference["forks"] = forks
    save("probe", reference)
    print("probe PASS", forks, opps, passed)


if __name__ == "__main__":
    torch.set_num_threads(1)
    if "--levels" in sys.argv:
        verify_levels()
    else:
        probe()
