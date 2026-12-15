"""Exploratory transfer after seeing the main results. No training or selection.

The four-Evolver forecasters stay frozen. Only the tested seat's visible board
immediately before CHOOSE_ROLE enters the prediction, on the same blind games.
"""

from __future__ import annotations

import hashlib
from typing import Any

import numpy as np

import sprint_calibrate as calibration
import sprint_core as core
import sprint_eval as evaluation
from n09_random_evolver import require
from sprint_core import store

FILES = list(
    dict.fromkeys(
        calibration.FILES
        + evaluation.FILES
        + [
            "scripts/sprint_audit.py",
            "scripts/sprint_forecast_transfer.py",
        ]
    )
)
N = 256
EXAMPLES = (0, 1)
BASES = ("constant", "logistic")
PROTOCOL = dict(
    status="Exploratory transfer diagnostic specified after observing main performance.",
    population="Focal policy S or B against three random Evolvers. Reuses the blind tables.",
    input="Visible pre-role board, frozen Public backbone and original standardized heads.",
    target="Final first-place share. Each focal decision has equal weight.",
    contrasts=["constant Brier minus MLP Brier", "logistic Brier minus MLP Brier"],
    sampling="Matched whole tables, same multiplicities per contrast. Linear percentiles.",
    interval=0.975,
    seed=calibration.SEED,
    draws=calibration.DRAWS,
    tables=N,
    examples=list(EXAMPLES),
    training=False,
    model_selection=False,
)


def compare(tables: np.ndarray, y: np.ndarray, preds: dict) -> dict:
    """Replicate the original table bootstrap at the larger blind sample size."""
    counts = np.bincount(tables, minlength=N)
    require(len(counts) == N and (counts > 0).all(), "missing table in bootstrap")
    totals = np.stack(
        [
            np.bincount(tables, weights=(preds[k] - y) ** 2 - (preds["mlp"] - y) ** 2, minlength=N)
            for k in BASES
        ],
        axis=1,
    )
    rng = np.random.default_rng(calibration.SEED)
    draws = rng.multinomial(N, [1 / N] * N, size=calibration.DRAWS)
    # einsum without an optimized BLAS path keeps this part single-threaded.
    samples = np.einsum("ij,jk->ik", draws, totals) / np.einsum("ij,j->i", draws, counts)[:, None]
    limits = np.quantile(samples, [0.0125, 0.9875], axis=0, method="linear")
    return {
        "mlp_vs_" + k: dict(
            gain=float(totals[:, j].sum() / len(y)),
            ci=limits[:, j].tolist(),
            supported=bool(limits[0, j] > 0),
        )
        for j, k in enumerate(BASES)
    }


def summarize(metadata: np.ndarray, y: np.ndarray, preds: dict) -> dict:
    """Brier, log loss, ten-bin calibration and two predeclared example traces."""
    require(
        metadata.shape == (len(y), 4) and set(preds) == set(calibration.ARMS), "forecast columns"
    )
    tables, rounds, seats, _ = metadata.T
    require(np.all(rounds > 0) and np.all(preds["constant"] == 0.25), "round/reference")
    bands = {
        "1-4": rounds <= 4,
        "5-8": (rounds >= 5) & (rounds <= 8),
        "9-12": (rounds >= 9) & (rounds <= 12),
        "13+": rounds >= 13,
    }

    def grade(mask: np.ndarray) -> dict:
        return {k: calibration.metrics(y[mask], preds[k][mask]) for k in calibration.ARMS}

    overall = grade(rounds > 0)
    comparisons = compare(tables, y, preds)
    for k in BASES:
        delta = overall[k]["brier"] - overall["mlp"]["brier"]
        require(abs(comparisons["mlp_vs_" + k]["gain"] - delta) < 1e-12, "paired identity")
    examples = []
    for i in EXAMPLES:
        indices = np.flatnonzero(tables == i)
        require(len(indices) > 0 and len(set(y[indices])) == 1, "example label")
        examples.append(
            dict(
                index=i,
                seat=int(seats[indices[0]]),
                first_share=float(y[indices[0]]),
                rounds=[
                    dict(round=int(rounds[j]), **{k: float(preds[k][j]) for k in calibration.ARMS})
                    for j in indices
                ],
            )
        )
    return dict(
        metrics=dict(
            overall=overall, round_band={name: grade(mask) for name, mask in bands.items()}
        ),
        comparisons=comparisons,
        examples=examples,
    )


def _arm(name: str, schedule: list[dict], scorer: Any) -> dict:
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.core.replay import action_from_dict, state_hash

    root = "blind/" + name
    done = store.record(root + "/done")
    audit = store.record("audit/" + root)
    require(done and audit and audit["n"] == N and len(audit["games"]) == N, "blind arm incomplete")
    policy = done["policy"]
    require(
        done == dict(policy=audit["policy"], hashes=audit["hashes"])
        and len(done["hashes"]) == N
        and policy["arm"] == name
        and (policy["sha"] == core.B_SHA if name == "B" else policy["run"] == core.RUN),
        "blind policy identity",
    )
    rows = []
    labels = []
    shares = []
    pending = []
    first_checks = []
    blocks = {k: [] for k in calibration.ARMS}
    inputs = hashlib.sha256()
    terminals = hashlib.sha256()

    def flush() -> None:
        if not pending:
            return
        core.guard()
        x = calibration._features(scorer.backbone, pending)
        inputs.update(x.numpy().tobytes())
        output = scorer.outputs(x)
        for k in calibration.ARMS:
            blocks[k].append(output[k])
        pending.clear()

    for i, plan in enumerate(schedule):
        if i % 8 == 0:
            core.guard()
        game = store.record(f"{root}/{i:04d}")
        original = audit["games"][i]
        evaluation.check(game, plan, policy)
        require(
            game["state_hash"] == done["hashes"][i]
            and all(
                game[k] == original[k]
                for k in (
                    "spec",
                    "state_hash",
                    "weights",
                    "rows",
                    "win",
                    "scores",
                    "ranking_groups",
                )
            ),
            "audit mismatch",
        )
        seat = plan["seat"]
        state = new_game(seed=plan["seed"])
        seen = set()
        rounds = []
        for item in game["actions"]:
            d = state.pending_decision
            require(d is not None, "receipt after terminal")
            if d.kind == DecisionKind.CHOOSE_ROLE:
                cursor = (state.round_index, d.actor)
                require(cursor not in seen, "duplicate role choice")
                seen.add(cursor)
                if d.actor == seat:
                    if not rounds:
                        first_checks.append((len(rows), scorer(state)))
                    tokens, mask = calibration._tokens(state)
                    pending.append(tokens)
                    rows.append((i, state.round_index, seat, mask))
                    rounds.append(state.round_index)
                    if len(pending) == calibration.BATCH:
                        flush()
            apply_action(state, action_from_dict(item))
        require(
            rounds
            and rounds == list(range(1, len(rounds) + 1))
            and seen == {(r, s) for r in rounds for s in range(4)},
            "incomplete focal rounds",
        )
        require(
            state.game_over
            and state_hash(state) == game["state_hash"]
            and state.ranking_groups == game["ranking_groups"]
            and {str(k): v for k, v in state.final_scores.items()} == game["scores"],
            "terminal replay",
        )
        # No final outcome or opponent score is supplied to an encoder or head.
        winners = state.ranking_groups[0]
        target = int(seat in winners) / len(winners)
        require(target == game["win"], "first-place share")
        labels.extend([target] * len(rounds))
        shares.append(target)
        terminals.update(bytes.fromhex(game["state_hash"]))
    flush()
    metadata = np.asarray(rows, dtype=np.int64)
    y = np.asarray(labels, dtype=np.float64)
    preds = {k: np.concatenate(blocks[k]) for k in calibration.ARMS}
    require(len(first_checks) == len(shares) == N, "online head checks")
    idx, online = zip(*first_checks, strict=True)
    np.testing.assert_allclose(preds["mlp"][list(idx)], online, rtol=0, atol=5e-5)
    core.guard()
    result = summarize(metadata, y, preds)
    return dict(
        policy=policy,
        summary=dict(
            tables=N,
            decisions=len(y),
            online_checks=len(first_checks),
            table_first_share=float(np.mean(shares)),
            terminal_sha=terminals.hexdigest(),
            inputs_sha=inputs.hexdigest(),
            labels_sha=store.sha(y.tobytes()),
            metadata_sha=store.sha(metadata.tobytes()),
            forecasts_sha={k: store.sha(v.tobytes()) for k, v in preds.items()},
        ),
        **result,
    )


def evaluate() -> dict:
    """Read verified local artifacts and return a report without writing or fitting."""
    core.setup(False)
    core.guard(seconds=45)
    import torch

    torch.set_num_threads(1)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    source = store.record("calibration/result")
    locked = store.record("calibration/locked")
    require(
        locked
        and source
        and source["protocol"] == calibration.PROTOCOL
        and all(source[k] == v for k, v in locked.items())
        and calibration.SEED == 20261218
        and calibration.DRAWS == 10000,
        "calibration identity",
    )
    scorer = calibration.load_predictor()
    schedule = core.schedule()["blind"]
    require([p["index"] for p in schedule] == list(range(N)), "blind schedule")
    arms = {}
    for name in ("S", "B"):
        core.guard(seconds=30)
        arms[name] = _arm(name, schedule, scorer)
    require(store.record("calibration/locked") == locked, "frozen heads changed")
    return dict(
        protocol=PROTOCOL,
        source=dict(
            code=source["code"],
            schema=source["schema"],
            public=source["public"]["sha"],
            models={k: source["models"][k]["sha"] for k in calibration.RATES},
        ),
        arms=arms,
    )
