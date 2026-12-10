"""Recompute role diagnostics from frozen inference and existing replay records."""

from __future__ import annotations

import gzip
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import numpy as np  # noqa: E402
import torch  # noqa: E402

import run_n08y_role_screen as screen  # noqa: E402
import run_n08y_role_training as training  # noqa: E402
from n08y_role_models import ROLE_IDS, centered_scores, select_role  # noqa: E402
from run_n08y_role_confirm import STAGE_TWO_SHA, Driver, divergence  # noqa: E402

ARMS = "BC"
TABLES = screen.MAIN_TABLES


def read_evidence(relative: Path, expected: str | None = None) -> dict[str, Any]:
    paths = [base / screen.RUN / relative for base in (screen.PRIMARY, screen.BACKUP)]
    raw = paths[1].read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if paths[0].read_bytes() != raw or (expected is not None and digest != expected):
        raise ValueError(f"frozen evidence differs: {relative}")
    for path in paths:
        if path.with_suffix(path.suffix + ".sha256").read_text().strip() != digest:
            raise ValueError(f"missing or invalid SHA receipt: {path}")
    return json.loads(gzip.decompress(raw))


@torch.inference_mode()
def compare_root(
    case: dict[str, Any],
    driver: Driver,
    spec: dict[str, Any],
    relative: Path,
) -> dict[str, Any]:
    if case["spec"] != spec:
        raise ValueError(f"misaligned stage-one case: {relative}")
    root = case["root"]
    original = root["original"]
    outcomes = screen.rank_rows(case)
    rollout = screen.pick(outcomes[:4], original)
    held = {action: mean(row[action] for row in outcomes[4:]) for action in outcomes[0]}
    gain = {action: held[original] - value for action, value in held.items()}
    roles = dict(root["legal"])
    source = training.engineering_env(case)
    features, mask, slot = training.tensor_row(root, spec["seat"], driver.base)
    entity = torch.as_tensor(features).unsqueeze(0)
    base = torch.as_tensor([slot])
    guesses = {}
    for arm in ARMS:
        policy = driver.policies[arm]
        scores = np.mean(
            [centered_scores(model, entity, base)[0].numpy() for model in policy.models],
            axis=0,
            dtype=np.float64,
        )
        chosen = ROLE_IDS[select_role(scores, mask, slot)]
        if chosen != policy.choose(source):
            raise ValueError("archived observation did not reproduce deployed inference")
        alternatives = [i for i in np.flatnonzero(mask) if i != slot]
        alt = max(alternatives, key=lambda i: (scores[i], -ROLE_IDS[i]))
        guesses[arm] = dict(
            selected=chosen,
            best_alternate=ROLE_IDS[alt],
            predicted=float(scores[alt]),
            threshold={
                str(cut): ROLE_IDS[alt] if scores[alt] > cut else original
                for cut in (0.0, 0.05, 0.10)
            },
        )
    return dict(
        table=spec["table"],
        index=spec["index"],
        seat=spec["seat"],
        phase=root["phase"],
        round=root["round"],
        order=root["order"] + 1,
        path=relative.as_posix(),
        original=original,
        rollout=rollout,
        means=held,
        gain=gain,
        roles=roles,
        guesses=guesses,
    )


def sign_counts(values: list[float]) -> list[int]:
    return [sum(v > 0 for v in values), sum(v == 0 for v in values), sum(v < 0 for v in values)]


def screen_summary(roots: list[dict[str, Any]]) -> dict[str, Any]:
    count = len(roots)
    if count not in (96, 192):
        raise ValueError("unexpected number of roots")
    rollout_switched = [r for r in roots if r["rollout"] != r["original"]]
    rollout_helped = [r for r in rollout_switched if r["gain"][r["rollout"]] > 0]
    result: dict[str, Any] = {
        "n": count,
        "rollout_switch": len(rollout_switched),
        "rollout_helped": len(rollout_helped),
        "rollout_gain": mean(r["gain"][r["rollout"]] for r in roots),
    }
    for arm in ARMS:

        def picked(row: dict[str, Any], variant: str = arm) -> int:
            return row["guesses"][variant]["selected"]

        changed = [r for r in roots if picked(r) != r["original"]]
        unchanged = [r for r in roots if picked(r) == r["original"]]
        gains = [r["gain"][picked(r)] for r in changed]
        gap_unchanged = sum(r["gain"][r["rollout"]] for r in unchanged) / count
        gap_changed = sum(r["gain"][r["rollout"]] - r["gain"][picked(r)] for r in changed) / count
        achieved = sum(gains) / count
        if abs(gap_unchanged + gap_changed + achieved - result["rollout_gain"]) > 1e-12:
            raise ValueError("missing contribution to the rollout gap")
        threshold = {}
        for cut in ("0.0", "0.05", "0.1"):
            actions = [r["guesses"][arm]["threshold"][cut] for r in roots]
            values = [r["gain"][a] for r, a in zip(roots, actions, strict=True)]
            flags = [a != r["original"] for r, a in zip(roots, actions, strict=True)]
            threshold[cut] = dict(
                chosen=sum(flags),
                gain=mean(values),
                signs=sign_counts([v for v, f in zip(values, flags, strict=True) if f]),
            )
        if threshold["0.1"]["chosen"] != len(changed) or threshold["0.1"]["gain"] != achieved:
            raise ValueError("threshold diagnostic 0.10 does not replay the policy")
        pair_examples = sorted(
            changed, key=lambda r: (r["gain"][picked(r)], -r["gain"][r["rollout"]])
        )
        result[arm] = dict(
            changed=len(changed),
            signs=sign_counts(gains),
            gain=achieved,
            conditional_gain=mean(gains) if gains else None,
            gap_unchanged=gap_unchanged,
            gap_changed=gap_changed,
            rollout_gain_on_changed=mean(r["gain"][r["rollout"]] for r in changed)
            if changed
            else None,
            best_alt_on_rollout_switch=mean(
                r["gain"][r["guesses"][arm]["best_alternate"]] for r in rollout_switched
            ),
            origin_kept_on_helped=sum(picked(r) == r["original"] for r in rollout_helped),
            best_alt_matches_on_helped=sum(
                r["guesses"][arm]["best_alternate"] == r["rollout"] for r in rollout_helped
            ),
            rollout_matches_while_changed=sum(picked(r) == r["rollout"] for r in changed),
            threshold=threshold,
            missed_examples=sorted(unchanged, key=lambda r: (-r["gain"][r["rollout"]], r["round"]))[
                :2
            ],
            changed_examples=pair_examples[:2],
        )
    return result


def bootstrapped(roots: list[dict[str, Any]]) -> dict[str, Any]:
    by_seed = [[] for _ in range(24)]
    for r in roots:
        row = [r["gain"][r["rollout"]]]
        for arm in ARMS:
            selected = r["guesses"][arm]["selected"]
            row.append(r["gain"][selected])
        by_seed[r["index"]].append(row)
    if any(len(rows) != 8 for rows in by_seed):
        raise ValueError("incomplete stage-one seed block")
    means = np.asarray(by_seed, dtype=float).mean(axis=1)
    rng = random.Random(20261210)
    draws = np.asarray([[rng.randrange(24) for _ in range(24)] for _ in range(10_000)])
    ci = np.quantile(means[draws].mean(axis=1), [0.025, 0.975], axis=0).T.tolist()
    return dict(zip(("rollout", "B", "C"), ci, strict=True))


def confirmation(commit: str) -> dict[str, Any]:
    result = {}
    for table in screen.TABLES:
        games = {arm: [] for arm in ARMS}
        shadow = Counter()
        transitions = {arm: Counter() for arm in ARMS}
        for i in range(128):
            for seat in range(4):
                spec = screen.specification("confirm", table, i, seat)
                case = read_evidence(screen.case_path(spec))
                if case["spec"] != spec or case["commit"] != commit:
                    raise ValueError("confirmation scene identity differs")
                source = case["arms"]["A"]
                shadow["n"] += len(source["roles"])
                for arm in ARMS:
                    shadow[arm] += sum(
                        row["predictions"][arm] != row["predictions"]["A"]
                        for row in source["roles"]
                    )
                    target = case["arms"][arm]
                    first = divergence(source, target, arm, "A")
                    if first != case["first"][arm + "A"]:
                        raise ValueError("recorded role divergence differs from replay")
                    gain = source["rank"] - target["rank"]
                    if first:
                        games[arm].append(gain)
                        transitions[arm][f"{first['roles']['A']}->{first['roles'][arm]}"] += 1
                    elif gain:
                        raise ValueError("no divergence but terminal rank changed")
        entries = {}
        for arm in ARMS:
            entries[arm] = dict(
                changes=len(games[arm]),
                gain=sum(games[arm]) / 512,
                conditional_gain=mean(games[arm]),
                signs=sign_counts(games[arm]),
                transitions=transitions[arm],
            )
        result[table] = dict(n=512, shadow=shadow, **entries)
    result["main"] = dict(n=1024, shadow=sum((result[t]["shadow"] for t in TABLES), Counter()))
    for arm in ARMS:
        cells = [result[t][arm] for t in TABLES]
        changed = sum(x["changes"] for x in cells)
        gain = mean(x["gain"] for x in cells)
        result["main"][arm] = dict(
            changes=changed,
            gain=gain,
            conditional_gain=gain * 1024 / changed,
            signs=[sum(v) for v in zip(*(x["signs"] for x in cells), strict=True)],
        )
    return result


def main() -> None:
    manifest = read_evidence(Path("stage3/freeze.json.gz"))
    report = read_evidence(Path("stage3/summary.json.gz"))
    training_freeze = read_evidence(
        Path("stage2/freeze.json.gz"), STAGE_TWO_SHA["stage2/freeze.json.gz"]
    )
    stage_one = read_evidence(
        Path("freeze-r2.json.gz"), training.STAGE_ONE_SHA["freeze-r2.json.gz"]
    )
    confirmed = set(manifest["seeds"])
    screened = set(stage_one["seeds"]["domains"]["screen"])
    if screened & (confirmed | set(training_freeze["seeds"])):
        raise ValueError("screen overlaps the train or confirmation domain")
    if screen.verify_assets() != manifest["assets"]:
        raise ValueError("frozen asset identity differs")
    driver = Driver(manifest, end=0.0)
    roots = []
    for table in TABLES:
        for i in range(24):
            for seat in range(4):
                spec = screen.specification("screen", table, i, seat)
                path = screen.case_path(spec)
                roots.append(compare_root(read_evidence(path), driver, spec, path))
    screen_data = {
        table: screen_summary([r for r in roots if r["table"] == table]) for table in TABLES
    }
    screen_data["main"] = screen_summary(roots)
    old = read_evidence(Path("summary.json.gz"), training.STAGE_ONE_SHA["summary.json.gz"])
    if abs(old["gain"] - screen_data["main"]["rollout_gain"]) > 1e-12:
        raise ValueError("stage-one effect differs from the archived estimate")
    confirmed_data = confirmation(manifest["commit"])
    for arm in ARMS:
        if confirmed_data["main"][arm]["gain"] != report["primary"][arm + "A"]["mean"]:
            raise ValueError("confirmation effect differs from the archived estimate")
    print(
        json.dumps(
            dict(screen=screen_data, screen_intervals=bootstrapped(roots), confirm=confirmed_data),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
