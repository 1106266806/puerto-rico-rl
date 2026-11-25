"""Frozen Evolver role advisors, disjoint source schedules, and training-only selection."""

from __future__ import annotations

from pathlib import Path
from statistics import fmean
from typing import Any

from experiment_ops.core import Deadline, Refused, checked, read

from finite_search import midterm_role_q_collect as collect
from finite_search.search import stream
from puerto_rico.core.replay import state_hash
from puerto_rico.core.visibility import serialize_view
from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State

Row = dict[str, Any]
PROTOCOL = "MIDTERM_MULTI_EXPERT_ROLE_VALUE_01"
EXPERTS = ("E6", "E1973", "E1996", "E1910")
REGISTRY = "control/expert_manifest.json"
REGISTRY_SHA = "41503c01ca56759ed3ee8bfb7209bde2afa88cc6e3a2a9b56b09373659d245fd"
ADAPTER_SHA = "17bc34e984d3edb662d9002af0e0c248ef5ebcf9cc158ed9eb3929ea41b831ca"
REPEATS = 8


def collection_case(case: Row) -> Row:
    """Keep the evaluator's descriptor separate from the collection lease parameters."""
    return {**case, "protocol": PROTOCOL, "replicates": REPEATS}


def registry(root: Path) -> Row:
    """Check the registered training pool and its rules/interface identity."""
    manifest = read(checked(root / REGISTRY, REGISTRY_SHA))
    members = [
        row for row in manifest["profiles"] if row["split"] == "train" and row["row"] is not None
    ]
    if (
        tuple(row["policy_id"] for row in members) != EXPERTS
        or len({row["family_id"] for row in members}) != len(EXPERTS)
        or (manifest["ruleset"], manifest["action_schema"], manifest["backend"])
        != ("basic-4p-v2", 3, "cpu-fp32")
    ):
        raise Refused("Evolver registration or observation contract differs")
    return {
        "registry_sha256": REGISTRY_SHA,
        "adapter_sha256": ADAPTER_SHA,
        "members": members,
        "files": manifest["files"],
    }


def source_record(m: Row, case: Row, *, cold: bool = False) -> tuple[Row, Row]:
    key = collect.root_key(case)
    reader = collect._from_backup if cold else collect._local_files
    files = reader(m, key, ("blind.json", "source.json"))
    if files is None:
        raise Refused(f"missing source receipt: {key}")
    blind, source = read(files["blind.json"]), read(files["source.json"])
    if source["descriptor"] != case or blind["root_id"] != case["root_id"]:
        raise Refused("advice source identity changed")
    return blind, source


def recommend(
    root: Path,
    case: Row,
    blind: Row,
    source: Row,
    members: tuple[str, ...],
    lease: Deadline,
    perturb_hidden: bool = False,
) -> Row:
    """Reconstruct public history, then query each advisor once at the live legal role root."""
    if not members or len(set(members)) != len(members) or set(members) - set(EXPERTS):
        raise Refused("role advisors must come from the frozen training registry")
    focus = case["focus"]
    seed = stream(PROTOCOL, "advisor-role-only", case["split"], case["root_id"])
    advisors = {name: FrozenExpert(root, name, seed=seed, seat=focus) for name in members}
    for bot in advisors.values():
        State.compact(bot)
        if bot.implementation_sha256 != ADAPTER_SHA:
            raise Refused("loaded Evolver adapter differs from the registered version")
    env = collect._ReplayEnv()
    env.reset(seed=case["source_seed"])
    state = collect._state(env)
    for actor, action in source["prefix_actions"]:
        lease.check()
        if env.done or env.agent_selection != actor:
            raise Refused("source replay actor differs")
        if collect._ready(env).kind.value == "choose_role":
            for bot in advisors.values():
                bot.notify(state)
        env.step(action)
    if (
        state_hash(state) != source["source_state_hash"]
        or not collect._source_root(env, case)
        or collect._role_options(env, focus) != blind["legal_actions"]
        or collect._observe(env, focus) != blind["observation"]
    ):
        raise Refused("advisor replay did not reach the frozen focal role observation")
    if perturb_hidden:
        view = serialize_view(state, focus)
        state.plantation_deck.reverse()
        for seat, player in enumerate(state.players):
            if seat != focus:
                player.secret_vp += 13 + seat
        if view != serialize_view(state, focus):
            raise Refused("advisor view changed under private-state perturbation")
    before = state_hash(state)
    proposals = {"ppo": source["actual_role_action"]}
    for name, bot in advisors.items():
        lease.check()
        bot.notify(state)
        proposals[name] = bot.act_env(env)
    if before != state_hash(state) or not set(proposals.values()) <= set(blind["legal_actions"]):
        raise Refused("advisor emitted an illegal role or changed the replayed source")
    return {
        "root_id": case["root_id"],
        "source_state_hash": source["source_state_hash"],
        "blind_sha256": collect._digest(blind),
        "seed": seed,
        "legal_actions": blind["legal_actions"],
        "proposals": proposals,
    }


def select_complement(rows: list[Row]) -> Row:
    """Prefer novel supervision on roots with a distinguishable PPO/E6 candidate pair."""
    if len(rows) != 48 or len({row["root_id"] for row in rows}) != 48:
        raise Refused("expert screening requires the complete 48-root v1 training cohort")
    details: dict[str, Row] = {}
    for name in EXPERTS:
        changed = novel = common_novel = 0
        other_actions: list[float] = []
        action_counts = {str(action): 0 for action in range(7)}
        novel_by_table = {table: 0 for table in collect.TABLES}
        for row in rows:
            picks = row["proposals"]
            if set(picks) != {"ppo", *EXPERTS}:
                raise Refused("incomplete registered expert coverage")
            ppo, e6, role = picks["ppo"], picks["E6"], picks[name]
            action_counts[str(role)] += 1
            changed += role != e6
            if role not in {ppo, e6}:
                novel += 1
                common_novel += ppo != e6
                novel_by_table[row["table_id"]] += 1
            if role != e6:
                other_actions.append(
                    row["train_reward_means"][str(role)] - row["train_reward_means"][str(e6)]
                )
        details[name] = {
            "legal_roots": len(rows),
            "action_counts": action_counts,
            "disagreements_with_e6": changed,
            "novel_beyond_ppo_e6": novel,
            "novel_on_common_ppo_e6_disagreement_roots": common_novel,
            "novel_by_table": novel_by_table,
            "train_rank_reward_delta_when_disagreeing": (
                fmean(other_actions) if other_actions else None
            ),
        }
    chosen = min(
        EXPERTS[1:],
        key=lambda name: (
            -details[name]["novel_on_common_ppo_e6_disagreement_roots"],
            -details[name]["novel_beyond_ppo_e6"],
            -details[name]["disagreements_with_e6"],
            int(name[1:]),
        ),
    )
    if not details[chosen]["novel_on_common_ppo_e6_disagreement_roots"]:
        raise Refused("no qualified complement adds coverage on shared training support")
    return {
        "selected": chosen,
        "screen_source": "48 fixed v1 TRAIN roots",
        "reproducible": True,
        "roots": rows,
        "by_expert": details,
        "selection_rule": [
            "max novel beyond PPO and E6 on PPO/E6 disagreement roots",
            "max novelty on all training roots",
            "max disagreements with E6",
            "smallest frozen numeric expert ID",
        ],
    }
