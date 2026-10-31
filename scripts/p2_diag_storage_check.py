# ruff: noqa: E402 -- explicit repository and versioned factory imports.
"""Isolated old/new path proofs and finite-domain oracle (never production games)."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import encoded, sha

from puerto_rico.bots.expert_pool.policies import FrozenExpert as LegacyExpert
from puerto_rico.core.enums import Good
from puerto_rico.rl import expert_pool_p2_state as typed
from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, integer_plan
from scripts import p2_diag as old
from scripts.p2_diag_storage_eval import manifest


def oracle():
    # Independent specification: enumerate bulk choices, prefer the ordered
    # lexicographic list of quantity/ID pairs, then the largest leftover ID.
    total = 0
    for q in itertools.product(range(11), range(12), range(12), range(10), range(10)):
        for spaces in range(4):
            order = sorted((i for i, n in enumerate(q) if n), key=lambda i: (-q[i], -i))
            bulk = order[:spaces]
            result = [q[i] if i in bulk else 0 for i in range(5)]
            rest = [i for i in range(5) if q[i] and i not in bulk]
            if rest:
                result[max(rest)] = 1
            actual = integer_plan(list(q), spaces)
            assert actual == result, (q, spaces, result, actual)
            assert sum(actual[i] for i in rest) <= 1
            assert all(0 <= n <= q[i] for i, n in enumerate(actual))
            total += 1
    assert total == 633600
    return dict(status="PASS", combinations=total)


def scan(revised):
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.replay import action_from_dict, state_hash
    from puerto_rico.core.visibility import serialize_view
    from puerto_rico.rl.action_codec import ActionCodec

    m = manifest()
    source = old.manifest()
    cls = FrozenExpert if revised else LegacyExpert
    cache = {}
    units = []
    games = storage = multidigit = 0
    digest = hashlib.sha256()
    for path in sorted((Path(source["primary"]) / "eval").rglob("*.receipt.json")):
        unit = (
            path.relative_to(Path(source["primary"]) / "eval")
            .as_posix()
            .replace(".receipt.json", "")
        )
        condition, table, index = unit.split("/")
        row, receipt = old.read_block(source, condition, table, int(index))
        for game in row["games"]:
            spec = game["spec"]
            state = new_game(seed=spec["seed"])
            seats = {(spec["seat"] + k) % 4: p for k, p in enumerate(spec["opponents"], 1)}
            for item in game["actions"]:
                actor = state.pending_decision.actor
                profile = seats.get(actor, "focal")
                action = action_from_dict(item)
                if item["action_type"] == "submit_storage_plan" and profile.startswith("E"):
                    key = (profile, actor)
                    if key not in cache:
                        cache[key] = cls(Path(m["experts"]), profile, seat=actor, seed=9300000)
                        typed.compact(cache[key])
                    bot = cache[key]
                    player = serialize_view(state, actor)["players"][actor]
                    q = [player["goods"][g] for g in Good]
                    multidigit += max(q) >= 10
                    plan = bot.policy.storage(player)
                    got = [
                        (a - ActionCodec.storage_set_base) % ActionCodec.storage_value_range
                        for a in plan[:-1]
                    ]
                    want = [dict(action.goods_by_type).get(g, 0) for g in Good]
                    assert got == want, (profile, q, got, want)
                    digest.update(
                        encoded(
                            [
                                profile,
                                actor,
                                q,
                                plan,
                                bot.policy.engine.rng.state,
                                bot.policy.engine.iterations,
                                dict(bot.policy.calls),
                            ]
                        )
                    )
                    storage += 1
                apply_action(state, action)
            assert state_hash(state) == game["state_hash"]
            games += 1
        units.append(dict(unit=unit, payload_sha256=receipt["sha256"], receipt_sha256=sha(path)))
    return dict(
        games=games,
        storage_decisions=storage,
        multidigit=multidigit,
        decision_digest=digest.hexdigest(),
        units=units,
    )


def deep(revised):
    m = manifest()
    cls = FrozenExpert if revised else LegacyExpert
    profiles = ["E6", "E1973", "E1996", "E1910", "E59", "E469"]
    out = []
    for profile in profiles:
        for seat in range(4):
            bot = cls(Path(m["experts"]), profile, seat=seat, seed=9300000)
            typed.compact(bot)
            player = dict(
                seat=seat,
                goods=dict(zip(Good, [9, 3, 7, 2, 1], strict=True)),
                buildings=[dict(kind="small_warehouse", colonists=1)],
            )
            bot.policy.queue = bot.policy.storage(player)
            bot.queue_decision = (1, seat, "storage_plan", 0)
            state = typed.capture(bot)
            out.append(
                dict(profile=profile, seat=seat, sha256=hashlib.sha256(encoded(state)).hexdigest())
            )
            # Raw state restore must preserve types/control, not only next action.
            another = cls(Path(m["experts"]), profile, seat=seat)
            typed.compact(another)
            typed.restore(another, state)
            assert state == typed.capture(another)
    return dict(status="PASS", instances=out)


def shipping(revised):
    from puerto_rico.core.decisions import DecisionRequest
    from puerto_rico.core.engine import legal_actions, new_game
    from puerto_rico.core.enums import BuildingKind, DecisionKind, Phase, Role
    from puerto_rico.core.model import BuildingInstance
    from puerto_rico.core.replay import action_to_dict
    from puerto_rico.core.visibility import serialize_view

    m = manifest()
    cls = FrozenExpert if revised else LegacyExpert
    cases = []
    for seat in range(4):
        for sugar in (9, 10, 11):
            state = new_game(seed=9300000)
            state.current_role = Role.CAPTAIN
            state.phase = Phase.CAPTAIN
            state.current_actor = seat
            state.phase_context = dict(
                chooser=seat, order=list(range(4)), cursor=0, captain_privilege_used=False
            )
            state.pending_decision = DecisionRequest(
                actor=seat, kind=DecisionKind.CHOOSE_SHIPMENT, round_index=1, role=Role.CAPTAIN
            )
            player = state.players[seat]
            player.goods = {g: n for g, n in zip(Good, [0, 3, sugar, 0, 0], strict=True)}
            player.buildings = [BuildingInstance(BuildingKind.WHARF, 1)]
            for ship, g in zip(
                state.cargo_ships, (Good.CORN, Good.TOBACCO, Good.COFFEE), strict=True
            ):
                ship.good = g
                ship.load = ship.capacity
            legal = list(legal_actions(state, seat))
            view = serialize_view(state, seat)
            bot = cls(Path(m["experts"]), "E1973", seat=seat, seed=9300000)
            selected = bot.policy.shipping(view, view["players"][seat], legal)
            assert selected in legal
            cases.append(dict(seat=seat, sugar=sugar, action=action_to_dict(selected)))
    return dict(status="PASS", retained_legacy_quirk=True, cases=cases)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "mode",
        choices=[
            "oracle",
            "legacy_scan",
            "revised_scan",
            "deep_legacy",
            "deep_revised",
            "shipping_legacy",
            "shipping_revised",
        ],
    )
    a = p.parse_args()
    m = manifest()
    r = (
        shipping(a.mode == "shipping_revised")
        if a.mode.startswith("shipping_")
        else (
            oracle()
            if a.mode == "oracle"
            else (
                scan(a.mode == "revised_scan")
                if a.mode.endswith("scan")
                else deep(a.mode == "deep_revised")
            )
        )
    )
    old.put(m, "qualification/" + a.mode + ".json", r)
    print(a.mode + " PASS", flush=True)
