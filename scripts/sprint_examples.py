"""Recover the complete candidate distributions in the two fixed replay examples."""

from __future__ import annotations

import sys
from typing import Any

import sprint_core as core
import sprint_play as play
import sprint_tables as tables
from n09_random_evolver import require
from sprint_core import store


def examples(predictions: dict) -> dict:
    """Only the current actor's legal candidates are evaluated before applying each move."""
    core.guard(seconds=40)
    sys.path.insert(0, str(core.ROOT / "src"))
    import torch

    from puerto_rico.core.engine import apply_action, legal_actions, new_game
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.core.replay import action_from_dict, action_to_dict, state_hash
    from sprint_inference import SprintPolicy, features

    torch.set_num_threads(1)
    record = tables.required("candidate/verified")
    selected = SprintPolicy(store.ROOTS[1] / core.RUN / record["path"], record["sha"])
    ref = play.reference("B")
    baseline = play.model_for(ref).eval()
    require(ref["features"] is False, "unexpected previous encoder")
    codec = features.Codec
    kinds = {DecisionKind.CHOOSE_ROLE, DecisionKind.CHOOSE_BUILDING_OR_PASS}

    def score(arm: str, state: Any, mask: tuple) -> dict[int, float]:
        if arm == "S":
            return selected.probabilities(state, None, mask)
        ids = features.legal_ids(mask)
        if len(ids) == 1:
            return {ids[0]: 1.0}
        x = features.encode(state, None, mask, ids)
        with torch.inference_mode():
            logits, _ = baseline(*[torch.from_numpy(a[None]) for a in x])
            weights = logits[0, : len(ids)].double().softmax(0)
        return dict(zip(ids, weights.tolist(), strict=True))

    out = {}
    for arm in ("B", "S"):
        rows = []
        audit = tables.required("audit/blind/" + arm)
        for i in (0, 1):
            game = tables.required(f"blind/{arm}/{i:04d}")
            plan = game["spec"]
            forecast = predictions["arms"][arm]["examples"][i]
            require(
                forecast["index"] == i and forecast["seat"] == plan["seat"], "unaligned example"
            )
            require(
                game["weights"] == (ref["sha"] if arm == "B" else selected.source["sha"]),
                "identity",
            )
            state = new_game(seed=plan["seed"])
            orders = []
            for j, item in enumerate(game["actions"]):
                action = action_from_dict(item)
                d = state.pending_decision
                if d.actor == plan["seat"] and d.kind in kinds:
                    mask = codec.legal_action_mask(state)
                    choices = score(arm, state, mask)
                    expected = {codec.encode(a) for a in legal_actions(state, d.actor)}
                    best = max(choices, key=choices.__getitem__)
                    require(
                        set(choices) == expected
                        and abs(sum(choices.values()) - 1) < 1e-9
                        and best == codec.encode(action),
                        "legal argmax",
                    )
                    moves = []
                    for code, prob in sorted(choices.items(), key=lambda x: (-x[1], x[0])):
                        desc = action_to_dict(codec.decode(code, state))
                        moves.append(
                            dict(
                                id=code,
                                label=tables.label(state, desc),
                                probability=prob,
                                selected=code == best,
                                action_type=desc["action_type"],
                            )
                        )
                    orders.append(
                        dict(round=state.round_index, step=j + 1, kind=d.kind.value, moves=moves)
                    )
                apply_action(state, action)
            require(
                state.game_over and state_hash(state) == game["state_hash"] == audit["hashes"][i],
                "terminal state",
            )
            require(
                [e["round"] for e in orders if e["kind"] == "choose_role"]
                == [f["round"] for f in forecast["rounds"]],
                "missing role choices",
            )
            rows.append(dict(index=i, decisions=orders))
        out[arm] = rows
    return out
