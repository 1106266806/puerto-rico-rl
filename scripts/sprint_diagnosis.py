"""Read-only evidence for the registered one-decision pairs and opening probes.

Only replay the already-recorded common prefix. No policy inference, generation of
a new suffix, training, or evaluation records are needed. The original paired
collector audited both complete suffixes against the frozen parent. Here we
independently verify the first divergence and its input, then use the registered
terminal outcomes. sprint_intervene.py is the separate distillation experiment.
"""

from __future__ import annotations

import hashlib
import io
import math
import sys
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

import numpy as np

import sprint_core as core
import sprint_preference as pref
import sprint_probe as probe
import sprint_stats as stats
from n09_random_evolver import ROOT, require
from sprint_core import store

FILES = list(dict.fromkeys(pref.FILES + probe.FILES + ["scripts/sprint_diagnosis.py"]))
METRICS = ("rank", "first", "vp", "margin")
DRAWS = 10_000
SEED = 20261226
ROLE, BUILD, LAND, SHIP = pref.KINDS
PREFERRED = ((ROLE,), (ROLE,), (BUILD,), (LAND, SHIP))


@dataclass(frozen=True, slots=True)
class Trial:
    """A single matched scenario, with one outcome per trajectory."""

    index: int
    seat: int
    bucket: int
    kind: str
    gap: float
    round_index: int
    semantic_index: int
    focal_index: int
    choice_index: int
    original: str
    replacement: str
    base: tuple
    alternate: tuple
    suffix_changed: bool


def _outcome(game: dict, seat: int) -> tuple:
    vp = game["scores"][str(seat)]
    return game["rank"], game["win"], vp, (4 * vp - sum(game["scores"].values())) / 3


def _first(left: list, right: list) -> int:
    """Reject identical trajectories and mere truncations."""
    for pos, (a, b) in enumerate(zip(left, right, strict=False)):
        if a != b:
            return pos
    raise ValueError("expected a different action in the shared range")


def _prefix(plan: dict, actions: list, trace: list) -> tuple[Any, int]:
    """Verify a recorded common prefix, including forced steps of composite actions."""
    from puerto_rico.core.engine import apply_action, legal_actions, new_game
    from puerto_rico.core.enums import DecisionKind as D
    from puerto_rico.core.replay import action_from_dict
    from puerto_rico.rl.action_codec import ActionCodec as Codec

    state = new_game(seed=plan["seed"])
    pos = choices = 0
    for raw in actions:
        d = state.pending_decision
        require(d is not None, "terminal before intervention")
        action = action_from_dict(raw)
        if d.actor == plan["seat"]:
            if d.kind in (D.COLONIST_ALLOCATION, D.STORAGE_PLAN):
                micro = Codec.begin_micro(state, d)
                decoded = None
                for _ in range(micro.max_steps):
                    choices += int(Codec.micro_action_mask(micro).count(True) > 1)
                    decoded = Codec.apply_micro_action(micro, trace[pos])
                    pos += 1
                require(decoded == action, "composite prefix")
            else:
                require(Codec.encode(action) == trace[pos], "focal prefix")
                choices += int(len({Codec.encode(a) for a in legal_actions(state, d.actor)}) > 1)
                pos += 1
        apply_action(state, action)
    require(pos == len(trace), "first focal difference not at semantic divergence")
    return state, choices


def _label(state: Any, action: Any) -> tuple[int, str]:
    """Recover the policy key and a readable choice, resolving repeated face-up tiles."""
    from puerto_rico.core.actions import (
        BuildBuilding,
        ChoosePlantation,
        ChooseRole,
        PassOptionalAction,
        ShipGoods,
        UseWharf,
    )
    from puerto_rico.core.enums import PlantationType
    from puerto_rico.rl.action_codec import ActionCodec as Codec

    key = Codec.encode(action)
    if isinstance(action, ChoosePlantation):
        if action.take_quarry:
            return key, "quarry"
        tile = state.face_up_plantations[action.market_index]
        # full_evolver_policy.encode uses the crop type instead of the market slot.
        first_slot = Codec.encode(ChoosePlantation(market_index=0))
        return first_slot + list(PlantationType).index(tile), tile.value
    if isinstance(action, PassOptionalAction):
        return key, "pass"
    if isinstance(action, ChooseRole):
        return key, action.role.value
    if isinstance(action, BuildBuilding):
        return key, action.building.value
    if isinstance(action, ShipGoods):
        return key, f"{action.good.value}@ship{action.ship_id}"
    if isinstance(action, UseWharf):
        return key, f"{action.good.value}@wharf"
    raise ValueError("unsupported intervention kind")


def _input(raw: bytes, state: Any, keys: list[int]) -> None:
    """Read the fixed three cloned tensor storages without pickle or a Torch process."""
    from puerto_rico.core.enums import DecisionKind

    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.read("archive/byteorder") == b"little", "tensor byte order")
        x = np.frombuffer(z.read("archive/data/0"), "<f4").reshape(14, 128)
        k = np.frombuffer(z.read("archive/data/1"), "<i8").reshape(24)
        extra = np.frombuffer(z.read("archive/data/2"), "<f4").reshape(24, 32)
    d = state.pending_decision
    require(
        np.isfinite(x).all()
        and np.isfinite(extra).all()
        and np.all(x[2:5, 2] == np.float32(-1 / 40))
        and np.flatnonzero(x[0, : len(DecisionKind)]).tolist() == [list(DecisionKind).index(d.kind)]
        and round(float(x[0, 16]) * 20) == state.round_index
        and round(float(x[0, 51]) * 10) == len(keys)
        and k.tolist() == keys + [256] * (24 - len(keys)),
        "stored actor input or candidate set",
    )


def _trial(plan: dict, parent: dict, item: dict, raw: bytes) -> Trial:
    """Bind semantic, per-seat action and non-forced decision indices independently."""
    from puerto_rico.core.engine import legal_actions
    from puerto_rico.core.replay import action_from_dict
    from puerto_rico.rl.action_codec import ActionCodec as Codec

    a, b, event = item["base"], item["alternate"], item["event"]
    for game, arm in ((a, "Base"), (b, "Alternate")):
        pref.ev.check(game, plan, dict(parent, arm=arm))
        stats._check_game(game, arm, plan, a["rows"])
        require(
            game["micro_actions"] == game["expert_actions"] + len(game["focal_ids"]),
            "incomplete focal trace",
        )
    t = _first(a["actions"], b["actions"])
    i = _first(a["focal_ids"], b["focal_ids"])
    require(item["semantic_index"] == t, "first semantic difference")
    state, j = _prefix(plan, a["actions"][:t], a["focal_ids"][:i])
    d = state.pending_decision
    seat = plan["seat"]
    require(
        d is not None
        and d.actor == state.current_actor == seat
        and d.kind.value == event["kind"]
        and event["kind"] in pref.KINDS
        and j == event["j"]
        and event["bucket"] == (plan["index"] // 4) % 4
        and math.isfinite(event["gap"])
        and event["gap"] >= 0
        and event["pool_size"] >= 1,
        "wrong intervention cursor",
    )
    ids = sorted({Codec.encode(opt) for opt in legal_actions(state, seat)})
    labels = [_label(state, Codec.decode(k, state)) for k in ids]
    keys = [key for key, _ in labels]
    require(2 <= len(ids) <= 24 and event["base_key"] != event["alternate_key"], "distinct keys")
    _input(raw, state, keys)
    for game, column, key in ((a, "a", "base_key"), (b, "b", "alternate_key")):
        idx = event[column]
        require(0 <= idx < len(ids), "candidate position")
        require(
            keys[idx] == event[key]
            and game["focal_ids"][i] == ids[idx]
            and action_from_dict(game["actions"][t]) == Codec.decode(ids[idx], state),
            "semantic action does not match the forced choice",
        )
    return Trial(
        plan["index"],
        seat,
        event["bucket"],
        event["kind"],
        event["gap"],
        state.round_index,
        t,
        i,
        j,
        labels[event["a"]][1],
        labels[event["b"]][1],
        _outcome(a, seat),
        _outcome(b, seat),
        a["actions"][t + 1 :] != b["actions"][t + 1 :],
    )


def _interval(rows: list[Trial]) -> list[float]:
    """Exploratory paired rank interval with original seat and bucket counts fixed."""
    groups: dict[tuple[int, int], list[int]] = defaultdict(list)
    for row in rows:
        groups[row.seat, row.bucket].append(row.base[0] - row.alternate[0])
    rng = np.random.default_rng(SEED)
    draws = np.zeros(DRAWS)
    for key in sorted(groups):
        gains = np.array(groups[key])
        n = len(gains)
        for lo in range(0, DRAWS, 250):
            idx = rng.integers(n, size=(250, n))
            draws[lo : lo + 250] += gains[idx].sum(axis=1)
    return np.quantile(draws / len(rows), [0.025, 0.975], method="linear").tolist()


def _summarize(rows: list[Trial], interval: bool = True) -> dict:
    """Positive gain always favors forcing the alternative for this one decision."""
    if not rows:
        return dict(n=0)
    a = np.array([r.base for r in rows], dtype=float)
    b = np.array([r.alternate for r in rows], dtype=float)
    gain = (b - a) * np.array([-1, 1, 1, 1])
    ranks = gain[:, 0]
    better = int((ranks > 0).sum())
    worse = int((ranks < 0).sum())
    same = len(rows) - better - worse

    def means(data: np.ndarray) -> dict:
        return dict(zip(METRICS, data.mean(0).tolist(), strict=True))

    summary = dict(
        n=len(rows),
        improved=better,
        same=same,
        worse=worse,
        non_ties=better + worse,
        mean_target=(better + same / 2) / len(rows),
        base=means(a),
        alternate=means(b),
        gain=means(gain),
        mean_gap=sum(r.gap for r in rows) / len(rows),
        narrow=sum(r.gap <= 1.5 for r in rows),
        type_fallback=sum(r.kind not in PREFERRED[r.bucket] for r in rows),
        base_pass=sum(r.original == "pass" for r in rows),
        alternate_pass=sum(r.replacement == "pass" for r in rows),
        suffix_changed=sum(r.suffix_changed for r in rows),
        rank_histogram=[int((ranks == g).sum()) for g in range(-3, 4)],
        round_mean=sum(r.round_index for r in rows) / len(rows),
    )
    if interval:
        summary["rank_ci"] = _interval(rows)
    return summary


def _groups(rows: list[Trial]) -> dict:
    by_kind = {kind: _summarize([r for r in rows if r.kind == kind]) for kind in pref.KINDS}
    require(sum(s["n"] for s in by_kind.values()) == len(rows), "missing intervention kind")
    return dict(overall=_summarize(rows), by_kind=by_kind)


def _example(r: Trial) -> dict:
    return dict(
        index=r.index,
        seat=r.seat,
        round=r.round_index,
        semantic_index=r.semantic_index,
        focal_index=r.focal_index,
        choice_index=r.choice_index,
        base=r.original,
        alternate=r.replacement,
        gap=r.gap,
        rank=[r.base[0], r.alternate[0]],
        first=[r.base[1], r.alternate[1]],
    )


def _fit(parent: dict, valid: dict) -> dict:
    """The preference model's validation labels only measure agreement on selected pairs."""
    result = store.record("pref/done")
    if result is None:
        return dict(complete=False)
    history = result["history"]
    best = min(history, key=lambda r: r["dev_bce"])
    require(
        result["parent"] == parent
        and best == result["best"]
        and result["policy"] == dict(parent, arm="Pair", path=best["path"], sha=best["sha"])
        and [r["epoch"] for r in history] == list(range(1, 17)),
        "preference fitting identity",
    )
    for row in history:
        require(
            row["non_ties"] == valid["non_ties"]
            and 0 <= row["correct"] <= row["non_ties"]
            and all(math.isfinite(row[k]) for k in ("train_bce", "dev_bce", "kl"))
            and row["path"] == f"pref/epoch{row['epoch']:02d}.pt"
            and store.record(row["path"][:-3]) == row,
            "preference checkpoint history",
        )
    require(store.sha(store.pair(best["path"])) == best["sha"], "selected head digest")
    n = best["non_ties"]
    return dict(
        complete=True,
        epochs=len(history),
        epoch=best["epoch"],
        sha=best["sha"],
        train_bce=best["train_bce"],
        valid_bce=best["dev_bce"],
        neutral_bce=math.log(2),
        kl=best["kl"],
        valid_non_ties=n,
        correct=best["correct"],
        accuracy=best["correct"] / n if n else None,
        always_base_accuracy=valid["worse"] / n if n else None,
        selection="Lowest validation BCE across 16 epochs. This validation set selected the head.",
    )


def teacher() -> dict:
    """Summarize the three existing observational probes, including null sensitivities."""
    info = store.record("identity/probe")
    data = store.record("probe/results")
    require(
        data is not None
        and info is not None
        and info["code"] == data["code"]
        and info["run"] == core.RUN
        and info["info"] == data["protocol"] == probe.PROTOCOL,
        "teacher probe protocol",
    )
    halves = {}
    for split, bounds in probe.PROTOCOL["splits"].items():
        source = data["splits"][split]
        require(source["tables"] == bounds[1] - bounds[0] + 1 == probe.HALF, "probe size")
        result = dict(tables=source["tables"], terminal_sha=source["terminal_hashes_sha256"])
        for kind in probe.PROBES:
            cell = source[kind]
            x = cell["primary"]
            require(
                x["bootstrap_valid"] == probe.DRAWS
                and sum(cell["choices"].values()) == x["eligible"]
                and x["n_action"] <= x["eligible_action"]
                and x["n_other"] <= x["eligible"] - x["eligible_action"],
                "probe support",
            )
            result[kind] = dict(
                eligible=x["eligible"],
                eligible_action=x["eligible_action"],
                passes=cell["choices"].get("pass", 0),
                n_action=x["n_action"],
                n_other=x["n_other"],
                tables=x["tables"],
                strata=x["strata"],
                rank=x["rank"],
                first=x["first"],
                vp=x["vp"],
                sensitivity={
                    label: dict(
                        n=z["n_action"] + z["n_other"],
                        tables=z["tables"],
                        rank_gain=z["rank"]["gain"] if z["strata"] else None,
                        ci=z["rank"]["ci"] if z["strata"] else None,
                    )
                    for label, z in cell["sensitivity"].items()
                },
            )
        halves[split] = result
    return dict(
        code=data["code"],
        source=probe.PROTOCOL["source"],
        splits=halves,
        eligible=probe.PROTOCOL["eligible"],
        strata=probe.PROTOCOL["strata"],
        gain=probe.PROTOCOL["gain"],
        weight=probe.PROTOCOL["weight"],
        interval="98 1/3% descriptive table bootstrap with re-estimated overlap.",
        interpretation=probe.PROTOCOL["interpretation"],
    )


def intervention() -> dict:
    """Verify the registered paired interventions, then return compact descriptive evidence."""
    if str(ROOT / "src") not in sys.path:
        sys.path.insert(0, str(ROOT / "src"))
    freeze = store.record("identity/pairs")
    done = store.record("pairs/done")
    require(
        freeze is not None and done is not None and freeze["run"] == store.RUN == core.RUN,
        "unregistered pairs",
    )
    parent = done["parent"]
    plans = [core.prev.spec(core.RUN, "preference", i) for i in range(pref.COUNT)]
    require(
        pref.COUNT == len(done["hashes"]) == 768
        and pref.SPLIT == 640
        and freeze["info"] == dict(parent=parent, schedule=plans, split=pref.SPLIT)
        and parent["run"] == core.RUN
        and all(len({p[k] for p in plans}) == pref.COUNT for k in ("seed", "namespace")),
        "pair schedule, split or reference identity",
    )
    rows = []
    digest = hashlib.sha256()
    for i, plan in enumerate(plans):
        if i % 32 == 0:
            core.guard()
        path = pref.path(i)
        item = store.record(path)
        raw = store.pair(path + ".pt")
        require(
            item is not None
            and raw is not None
            and item["sha"] == done["hashes"][i] == store.sha(raw),
            f"input checksum {i}",
        )
        try:
            rows.append(_trial(plan, parent, item, raw))
        except (ValueError, KeyError, IndexError) as exc:
            raise ValueError(f"invalid matched intervention {i}: {exc}") from exc
        for signature in (item["sha"], item["base"]["state_hash"], item["alternate"]["state_hash"]):
            digest.update(bytes.fromhex(signature))
    parts = dict(train=rows[: pref.SPLIT], valid=rows[pref.SPLIT :])
    splits = {}
    for label, subset in parts.items():
        counts = Counter((r.seat, r.bucket) for r in subset)
        require(
            len(counts) == 16 and set(counts.values()) == {len(subset) // 16},
            "seat and requested action balance",
        )
        splits[label] = dict(bounds=[subset[0].index, subset[-1].index], **_groups(subset))
    examples = {}
    for row in rows:
        examples.setdefault(row.kind, _example(row))
    passes = {}
    for kind in (BUILD, LAND):
        subset = [r for r in rows if r.kind == kind]
        passes[kind] = dict(
            pass_to_action=_summarize([r for r in subset if r.original == "pass"], False),
            action_to_pass=_summarize([r for r in subset if r.replacement == "pass"], False),
            action_to_action=_summarize(
                [r for r in subset if "pass" not in (r.original, r.replacement)], False
            ),
        )
        require(sum(s["n"] for s in passes[kind].values()) == len(subset), "pass coverage")
    return dict(
        **_groups(rows),
        splits=splits,
        passes=passes,
        examples=examples,
        gap_groups={
            "at_most_1.5": _summarize([r for r in rows if r.gap <= 1.5], False),
            "above_1.5": _summarize([r for r in rows if r.gap > 1.5], False),
        },
        audit=dict(
            source="sprint_preference.py",
            code=freeze["code"],
            parent=parent,
            paired=len(rows),
            games=2 * len(rows),
            verified_prefixes=len(rows),
            inputs_and_endpoints_sha256=digest.hexdigest(),
            examples="Lowest table index per realized kind. All action cursors are zero-based.",
            verification=(
                "Replayed common prefixes. Checked the first semantic and focal differences, "
                "non-forced decision index, actor, legal options, serialized keys and terminal "
                "rank accounting. Full greedy suffix and logits checks are from collection."
            ),
            scope=(
                "Force only the second distinct policy key at one choice, then resume the same "
                "greedy parent. Opponents respond to each new state. The paired difference "
                "includes all downstream effects for this seed, lineup and continuation."
            ),
            selection=(
                "One choice per baseline trajectory. Role, build and land or shipment have "
                "assigned quotas, with fallback when absent. Prefer gaps at most 1.5. "
                "This sample cannot identify the average effect over all moves, other policies "
                "or a policy that switches repeatedly."
            ),
            gain="Positive favors the alternative. Base minus alternate rank, reverse otherwise.",
            margin="Focal VP minus mean opponent VP. First place splits 1/k among tied leaders.",
            target="Improved rank is 1, unchanged rank is 0.5, worse rank is 0.",
            rank_histogram="Rank gains ordered from -3 to +3.",
            interval=(
                "Exploratory 95% rank intervals, no multiplicity adjustment. Resample pairs "
                "within seat and assigned bucket, 10000 draws per displayed interval, "
                "numpy.default_rng(20261226), linear percentiles."
            ),
        ),
        fit=_fit(parent, splits["valid"]["overall"]),
        probe=teacher(),
    )
