"""Forecast shared first place at role selection, independently of action selection.

This instrument estimates the current seat's eventual first-place share under
four randomly drawn Evolver policies. It does not modify or select a game policy.
Only the 192 evaluation tables are new to both the Public backbone and the heads.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from typing import Any

import numpy as np

import sprint_arena as arena
import sprint_core as core
import sprint_experts as experts
import sprint_play as play
import sprint_preference as preference
from n09_random_evolver import ROOT, require
from n09_random_evolver_audit import strategy
from sprint_core import prev, store

FILES = list(
    dict.fromkeys(
        preference.FILES
        + [
            "scripts/sprint_calibrate.py",
            "scripts/sprint_followup.py",
            "prompts/prompt237_WIN_PROBABILITY.md",
        ]
    )
)
PREFIX = "calibration"
TRAIN, VALID, TEST = 640, 128, 192
SEED, BATCH, EPOCHS, DRAWS = 20261218, 512, 24, 10_000
RATES = {"logistic": 0.005, "mlp": 0.001}
ARMS = ("constant", "logistic", "mlp")
WIDTH = {"logistic": 62, "mlp": 126}
SCHEMA = "pre_role_public_context_1"
PROTOCOL = {
    "schema": SCHEMA,
    "seed": SEED,
    "epochs": EPOCHS,
    "batch": BATCH,
    "lr": RATES,
    "optimizer": "CPU FP32 AdamW, weight decay 0.01",
    "objective": "per-decision BCE on first-place shares; lowest validation BCE",
    "splits": {
        "train": [0, 639],
        "validation": [640, 767],
        "test_domain": "calibration",
        "test": [0, 191],
    },
    "scope": "Four random Evolvers. Public saw all 768 original tables, including head validation.",
    "statistics": "Four clockwise seat summaries, public pools, actor VP, legal roles and bonuses",
    "context": "64 frozen Public context features before candidate scoring",
    "interval": "Paired game bootstrap, 10000 draws, 97.5% linear percentile",
}


def plans() -> list[dict]:
    """Check identities using schedules only. No selection or test outcomes are read."""
    cases = [prev.spec(core.RUN, PREFIX, i) for i in range(TEST)]
    old = prev.Expanded()
    others = [p for _, _, p in old.sources] + sum(old.plans().values(), [])
    others.extend(sum(core.schedule().values(), []))
    others.extend(sum(arena.extra.plans().values(), []))
    others.extend(arena.plans())
    others.extend(preference.plans())
    for field in ("seed", "namespace"):
        ids = {p[field] for p in cases}
        require(
            len(ids) == TEST and ids.isdisjoint(p[field] for p in others),
            "calibration overlap " + field,
        )
    return cases


def _worker(plan: dict) -> dict:
    core.guard(seconds=60)
    return experts.play(plan)


def _check(game: dict, plan: dict) -> None:
    expected = {str(j): strategy(plan["namespace"], j) for j in range(4)}
    require(
        game is not None
        and game["spec"] == plan
        and game["rows"] == expected
        and game["replay_verified"],
        "teacher identity",
    )


def _source(cases: list[dict]) -> str:
    return core.freeze(
        "calibration_data",
        FILES,
        dict(schedule=cases, ui=core.pilot.UX_COMMIT, assets=experts.init(), protocol=PROTOCOL),
    )


def collect(cases: list[dict], workers: int) -> None:
    """One writer, immutable dual receipts, resumable at completed games."""
    code = _source(cases)
    hashes = []
    with ProcessPoolExecutor(max_workers=workers, initializer=experts.init) as pool:
        for start in range(0, TEST, 2 * workers):
            core.guard(seconds=60)
            tasks = []
            for plan in cases[start : start + 2 * workers]:
                path = f"{PREFIX}/games/{plan['index']:03d}"
                game = store.record(path)
                tasks.append((plan, path, game, None if game else pool.submit(_worker, plan)))
            for plan, path, game, future in tasks:
                if game is None:
                    game = future.result(timeout=270)
                    _check(game, plan)
                    game = store.record(path, game)
                _check(game, plan)
                hashes.append(game["state_hash"])
            print("calibration tables", len(hashes), flush=True)
    require(len(hashes) == len(set(hashes)) == TEST, "distinct calibration tables")
    store.record(PREFIX + "/done", dict(code=code, states=hashes))


def _tokens(state: Any) -> tuple[np.ndarray, int]:
    """Use the actor's rules-visible inputs *before* the pending choice."""
    import full_evolver_policy as f
    from puerto_rico.core.actions import ChooseRole
    from puerto_rico.core.enums import DecisionKind
    from sprint_features import augment

    d = state.pending_decision
    require(
        d is not None
        and d.kind == DecisionKind.CHOOSE_ROLE
        and not state.game_over
        and d.actor == state.current_actor,
        "need a live role choice",
    )
    mask = f.Codec.legal_action_mask(state)
    ids = f.legal_ids(mask)
    require(
        set(ids) == {f.Codec.encode(ChooseRole(r)) for r in state.available_roles},
        "role mask mismatch",
    )
    x, _, _ = augment(state, None, mask, ids, f.encode(state, None, mask, ids))
    require(set(np.flatnonzero(x[0, 28:42:2])) == set(ids), "visible role mismatch")
    return x, sum(1 << i for i in ids)


def _features(backbone: Any, states: list[np.ndarray]) -> Any:
    """62 public board summaries plus the fixed policy's 64-dimensional context."""
    import torch

    with torch.no_grad():
        x = torch.from_numpy(np.stack(states))
        # Actor first, then clockwise. The last seven columns in each block
        # encode vacant city spaces, building VP, staffed quarries, production,
        # possible production, physical shipment and best sale respectively.
        players = x[:, 1:5, [1, 5, 11, 98, 99, 100, 102, 103, 104, 105]].flatten(1)
        global_view = x[:, 0, [16, 19, 21, 22, 23, 24, 26]]
        own_vp = x[:, 1, 2:3]
        roles = x[:, 0, 28:42]
        public = torch.cat([players, global_view, own_vp, roles], dim=1)
        hidden = backbone.layers(backbone.project(x) + backbone.types)
        context = backbone.context(torch.cat([hidden[:, 0], hidden[:, 1], hidden[:, -1]], dim=1))
        features = torch.cat([public, context], dim=1)
    require(
        public.shape[1] == 62
        and features.shape == (len(states), 126)
        and torch.isfinite(features).all().item(),
        "invalid inputs",
    )
    return features


@dataclass
class Dataset:
    """Outcome and table IDs stay separate from the feature matrix."""

    x: Any
    y: np.ndarray
    metadata: np.ndarray
    summary: dict


def extract(
    backbone: Any, cases: list[dict], hashes: list[str], scorer: Predictor | None = None
) -> Dataset:
    """Replay the teacher's actions. Emit one observation per seat and full round."""
    import torch

    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.core.replay import action_from_dict, state_hash

    pending = []
    blocks = []
    labels = []
    metadata = []
    checks = []
    digest = hashlib.sha256()
    ties = 0
    for count, plan in enumerate(cases):
        if count % 16 == 0:
            core.guard()
        i = plan["index"]
        game = store.record(f"{PREFIX}/games/{i:03d}" if scorer else f"experts/{i:04d}")
        _check(game, plan)
        require(hashes[i] == game["state_hash"], "table changed")
        digest.update(bytes.fromhex(hashes[i]))
        winners = game["ranking_groups"][0]
        ties += int(len(winners) > 1)
        state = new_game(seed=plan["seed"])
        seen = set()
        for item in game["actions"]:
            d = state.pending_decision
            require(d is not None, "early termination")
            if d.kind == DecisionKind.CHOOSE_ROLE:
                cursor = (state.round_index, d.actor)
                require(cursor not in seen, "duplicate role opportunity")
                # Select one pre-action cursor in each test game independently of outcome.
                if scorer and len(seen) == i % 16:
                    checks.append((len(labels), scorer(state)))
                seen.add(cursor)
                tokens, legal = _tokens(state)
                pending.append(tokens)
                metadata.append((i, *cursor, legal))
                labels.append(int(d.actor in winners) / len(winners))
                if len(pending) == BATCH:
                    blocks.append(_features(backbone, pending))
                    pending.clear()
            apply_action(state, action_from_dict(item))
        require(state.game_over and state_hash(state) == hashes[i], "replay mismatch")
        require(
            [list(g) for g in state.ranking_groups] == game["ranking_groups"]
            and {str(k): v for k, v in state.final_scores.items()} == game["scores"],
            "terminal labels",
        )
        require(
            seen == {(r, s) for r in range(1, len(seen) // 4 + 1) for s in range(4)} and seen,
            "incomplete round",
        )
        if count % 128 == 127:
            print("verified tables", count + 1, "of", len(cases), flush=True)
    if pending:
        blocks.append(_features(backbone, pending))
    x = torch.cat(blocks, dim=0)
    y = np.asarray(labels, dtype=np.float64)
    meta = np.asarray(metadata, dtype=np.int64)
    require(
        len(x) == len(y) == len(meta) and abs(y.mean() - 0.25) < 1e-12, "first-share accounting"
    )
    if scorer:
        require(len(checks) == len(cases), "missing online check")
        indices, values = zip(*checks, strict=True)
        batch = scorer.outputs(x[list(indices)])["mlp"]
        np.testing.assert_allclose(batch, values, rtol=0, atol=5e-5)
    summary = dict(
        tables=len(cases),
        decisions=len(y),
        shared_first_tables=ties,
        terminal_sha=digest.hexdigest(),
        inputs_sha=store.sha(x.numpy().tobytes()),
        labels_sha=store.sha(y.tobytes()),
        metadata_sha=store.sha(meta.tobytes()),
        online_checks=len(checks),
    )
    return Dataset(x, y, meta, summary)


def _network(arm: str) -> Any:
    from torch import nn

    if arm == "logistic":
        return nn.Linear(62, 1)
    require(arm == "mlp", "unknown head")
    return nn.Sequential(nn.Linear(126, 32), nn.GELU(), nn.Linear(32, 1))


def _restore(arm: str, info: dict, public_sha: str) -> tuple:
    import torch

    obj = prev.train.restore(info["path"], info["sha"])
    require(
        (obj["arm"], obj["schema"], obj["public_sha"]) == (arm, SCHEMA, public_sha), "head identity"
    )
    head = _network(arm)
    head.load_state_dict(obj["model"])
    mean, scale = obj["mean"], obj["scale"]
    require(
        mean.shape == scale.shape == (WIDTH[arm],)
        and (scale > 0).all().item()
        and all(torch.isfinite(t).all().item() for t in [mean, scale, *head.parameters()]),
        "invalid head",
    )
    return head.eval().requires_grad_(False), mean, scale


def _logits(model: tuple, x: Any) -> Any:
    head, mean, scale = model
    return head((x[:, : len(mean)] - mean) / scale).flatten()


def fit_head(arm: str, train: Dataset, valid: Dataset, public_sha: str) -> dict:
    """Select by head validation BCE. The test dataset is absent from this API."""
    import torch
    from torch.nn.functional import binary_cross_entropy_with_logits as bce

    torch.manual_seed(SEED)
    rng = torch.Generator().manual_seed(SEED)
    head = _network(arm)
    x = train.x[:, : WIDTH[arm]]
    mean = x.mean(0)
    sd = x.std(0, unbiased=False)
    scale = torch.where(sd > 1e-6, sd, torch.ones_like(sd))
    normalized = (x - mean) / scale
    y = torch.from_numpy(train.y).float()
    vy = torch.from_numpy(valid.y).float()
    optimizer = torch.optim.AdamW(head.parameters(), lr=RATES[arm], weight_decay=0.01)
    history = []
    best = float("inf")
    model = (head, mean, scale)
    for _ in range(EPOCHS):
        core.guard()
        head.train()
        for idx in torch.randperm(len(x), generator=rng).split(BATCH):
            loss = bce(head(normalized[idx]).flatten(), y[idx])
            require(torch.isfinite(loss).item(), "head training loss")
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
        head.eval()
        with torch.no_grad():
            score = bce(_logits(model, valid.x), vy).item()
        require(np.isfinite(score), "validation score")
        history.append(score)
        if score < best:
            best = score
            weights = prev.train.weights(head)
    blob = prev.train.pack(
        dict(model=weights, arm=arm, mean=mean, scale=scale, schema=SCHEMA, public_sha=public_sha)
    )
    path = f"{PREFIX}/{arm}.pt"
    store.pair(path, blob)
    info = dict(
        path=path,
        sha=store.sha(blob),
        validation_bce=history,
        best_epoch=history.index(best) + 1,
        best_bce=best,
        parameters=sum(p.numel() for p in head.parameters()),
    )
    restored = _restore(arm, info, public_sha)
    with torch.no_grad():
        require(bce(_logits(restored, valid.x), vy).item() == best, "head reload validation")
    print(arm, "epoch", info["best_epoch"], "validation BCE", round(best, 6), flush=True)
    return info


class Predictor:
    """A CPU-only forecasting tool. Reuse this object for consecutive role choices."""

    def __init__(self, backbone: Any, heads: dict):
        self.backbone = backbone
        self.heads = heads

    def outputs(self, x: Any) -> dict[str, np.ndarray]:
        import torch

        preds = {"constant": np.full(len(x), 0.25)}
        with torch.no_grad():
            for arm, model in self.heads.items():
                preds[arm] = torch.sigmoid(_logits(model, x)).double().numpy()
        require(
            set(preds) == set(ARMS)
            and all(
                np.isfinite(v).all() and (v >= 0).all() and (v <= 1).all() for v in preds.values()
            ),
            "invalid forecast",
        )
        return preds

    def __call__(self, state: Any, arm: str = "mlp") -> float:
        """Return the current actor's expected share of first place before choosing a role."""
        require(arm in ARMS, "unknown calibration arm")
        tokens, _ = _tokens(state)
        return float(self.outputs(_features(self.backbone, [tokens]))[arm][0])


def _load(info: dict) -> Predictor:
    import torch

    public = info["public"]
    require(
        info["schema"] == SCHEMA
        and public["arm"] == "Public"
        and public["features"]
        and public["run"] == core.RUN,
        "expected the registered frozen Public network",
    )
    with torch.random.fork_rng(devices=[]):
        backbone = play.model_for(public).eval().requires_grad_(False)
        heads = {arm: _restore(arm, info["models"][arm], public["sha"]) for arm in RATES}
    return Predictor(backbone, heads)


def load_predictor() -> Predictor:
    """Load and verify local frozen weights without starting training or simulation."""
    if str(ROOT / "src") not in sys.path:
        sys.path.insert(0, str(ROOT / "src"))
    require(store.RUN == core.RUN, "wrong artifact namespace")
    info = store.record(PREFIX + "/result")
    require(
        info is not None and info["public"] == store.record("candidates/Public"),
        "missing calibration result or changed backbone identity",
    )
    return _load(info)


def predict(state: Any, arm: str = "mlp") -> float:
    """One-shot role forecast. For repeated calls use scorer = load_predictor()."""
    return load_predictor()(state, arm)


def metrics(y: np.ndarray, p: np.ndarray) -> dict:
    """Per-decision accuracy and equal-width calibration bins, including empty bins."""
    require(y.shape == p.shape and y.ndim == 1, "prediction shape")
    require(
        np.isfinite(y).all()
        and np.isfinite(p).all()
        and np.all((y >= 0) & (y <= 1) & (p >= 0) & (p <= 1)),
        "invalid probabilities",
    )
    if not len(y):
        return dict(n=0, brier=None, logloss=None, ece=None, bins=[])
    membership = np.minimum((p * 10).astype(np.int64), 9)
    bins = []
    ece = 0.0
    for b in range(10):
        selected = membership == b
        n = int(selected.sum())
        predicted = observed = None
        if n:
            predicted = float(p[selected].mean())
            observed = float(y[selected].mean())
            ece += n * abs(predicted - observed) / len(y)
        bins.append(dict(lo=b / 10, hi=(b + 1) / 10, n=n, predicted=predicted, observed=observed))
    safe = p.clip(1e-7, 1 - 1e-7)
    loss = -np.mean(y * np.log(safe) + (1 - y) * np.log1p(-safe))
    return dict(
        n=len(y),
        brier=float(np.mean((p - y) ** 2)),
        logloss=float(loss),
        ece=ece,
        observed=float(y.mean()),
        predicted=float(p.mean()),
        bins=bins,
    )


def compare(tables: np.ndarray, y: np.ndarray, preds: dict) -> dict:
    """Use one vector of game multiplicities per draw for both paired contrasts."""
    counts = np.bincount(tables, minlength=TEST)
    require(len(counts) == TEST and np.all(counts > 0), "complete held-out tables")
    bases = ("constant", "logistic")
    totals = np.stack(
        [
            np.bincount(
                tables, weights=(preds[arm] - y) ** 2 - (preds["mlp"] - y) ** 2, minlength=TEST
            )
            for arm in bases
        ],
        axis=1,
    )
    rng = np.random.default_rng(SEED)
    draws = rng.multinomial(TEST, [1 / TEST] * TEST, size=DRAWS)
    # Longer games contribute more decisions, both here and in the point estimate.
    samples = (draws @ totals) / (draws @ counts)[:, None]
    limits = np.quantile(samples, [0.0125, 0.9875], axis=0, method="linear")
    return {
        "mlp_vs_" + arm: dict(
            gain=float(totals[:, j].sum() / len(y)),
            ci=limits[:, j].tolist(),
            supported=bool(limits[0, j] > 0),
        )
        for j, arm in enumerate(bases)
    }


def evaluate(test: Dataset, preds: dict) -> tuple[dict, dict]:
    rounds = test.metadata[:, 1]

    def grade(mask: np.ndarray) -> dict:
        return {arm: metrics(test.y[mask], preds[arm][mask]) for arm in ARMS}

    bands = {
        "1-4": rounds <= 4,
        "5-8": (rounds >= 5) & (rounds <= 8),
        "9-12": (rounds >= 9) & (rounds <= 12),
        "13+": rounds >= 13,
    }
    require(
        np.all(rounds > 0) and np.all(np.stack(list(bands.values())).sum(0) == 1), "band coverage"
    )
    result = dict(overall=grade(rounds > 0), round_band={k: grade(m) for k, m in bands.items()})
    effects = compare(test.metadata[:, 0], test.y, preds)
    for arm in ("constant", "logistic"):
        delta = result["overall"][arm]["brier"] - result["overall"]["mlp"]["brier"]
        require(abs(delta - effects["mlp_vs_" + arm]["gain"]) < 1e-12, "paired identity")
    return result, effects


def save_predictions(test: Dataset, preds: dict, code: str) -> dict:
    """Read both copies back and recompute numerical equality with the frozen heads."""
    name = PREFIX + "/predictions"
    data = dict(
        code=code,
        columns=["table", "round", "actor", "role_mask", "target", *ARMS],
        rows=[
            [*meta, float(test.y[i]), *[float(preds[a][i]) for a in ARMS]]
            for i, meta in enumerate(test.metadata.tolist())
        ],
    )
    store.record(name, data)
    restored = store.record(name)
    require(restored == data, "prediction receipt")
    values = np.asarray(restored["rows"], dtype=np.float64)
    require(
        np.array_equal(values[:, :4], test.metadata) and np.array_equal(values[:, 4], test.y),
        "prediction metadata",
    )
    for j, arm in enumerate(ARMS):
        require(np.array_equal(values[:, 5 + j], preds[arm]), "prediction identity " + arm)
    path = name + ".json.gz"
    return dict(path=path, sha=store.sha(store.pair(path)), decisions=len(values))


def fit(cases: list[dict]) -> None:
    """Fit and lock both heads before extracting any test-game decisions."""
    done = store.record(PREFIX + "/done")
    require(
        done is not None and len(set(done["states"])) == TEST and done["code"] == _source(cases),
        "independent data incomplete",
    )
    public = store.record("candidates/Public")
    require(
        public is not None
        and public["arm"] == "Public"
        and public["run"] == core.RUN
        and public["features"],
        "missing Public candidate",
    )
    old = store.record("experts/done")["states"]
    require(
        len(old) == len(set(old)) == TRAIN + VALID and set(old).isdisjoint(done["states"]),
        "original data integrity",
    )
    code = core.freeze(
        "calibration_fit",
        FILES,
        dict(public=public, data_code=done["code"], states=old + done["states"], protocol=PROTOCOL),
    )
    previous = store.record(PREFIX + "/result")
    if previous:
        require(previous["code"] == code and previous["public"] == public, "sealed run changed")
        load_predictor()
        require(
            store.sha(store.pair(previous["predictions"]["path"]))
            == previous["predictions"]["sha"],
            "sealed predictions changed",
        )
        print("verified existing calibration", flush=True)
        return
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(SEED)
    backbone = play.model_for(public).eval().requires_grad_(False)
    prior = [prev.spec(core.RUN, "experts", i) for i in range(TRAIN + VALID)]
    train = extract(backbone, prior[:TRAIN], old)
    valid = extract(backbone, prior[TRAIN:], old)
    models = {arm: fit_head(arm, train, valid, public["sha"]) for arm in RATES}
    info = dict(
        schema=SCHEMA,
        code=code,
        data_code=done["code"],
        public=public,
        models=models,
        train=train.summary,
        validation=valid.summary,
        protocol=PROTOCOL,
        torch=str(torch.__version__),
        numpy=str(np.__version__),
    )
    seal = store.record(PREFIX + "/locked", info)
    require(seal == info, "head seal")
    scorer = _load(seal)
    require(
        all(
            torch.equal(a, b)
            for a, b in zip(backbone.parameters(), scorer.backbone.parameters(), strict=True)
        ),
        "backbone changed",
    )
    del train, valid, backbone
    core.guard()
    test = extract(scorer.backbone, cases, done["states"], scorer)
    preds = scorer.outputs(test.x)
    reload_preds = _load(seal).outputs(test.x)
    require(all(np.array_equal(preds[k], reload_preds[k]) for k in ARMS), "prediction reload")
    receipt = save_predictions(test, preds, code)
    summary, effects = evaluate(test, preds)
    core.guard()
    result = dict(
        **info, test=test.summary, predictions=receipt, metrics=summary, comparisons=effects
    )
    require(store.record(PREFIX + "/result", result) == result, "calibration seal")
    print("Brier", {a: round(summary["overall"][a]["brier"], 6) for a in ARMS}, effects, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("data", "fit"), required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    require(1 <= args.workers <= 12, "workers")
    core.setup()
    core.guard(seconds=60)
    cases = plans()
    if args.stage == "data":
        collect(cases, args.workers)
    else:
        fit(cases)


if __name__ == "__main__":
    main()
