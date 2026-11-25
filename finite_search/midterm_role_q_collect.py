"""Collection and cold replay for the MIDTERM_ROLE_Q_72_01 role experiment."""

from __future__ import annotations

import hashlib
import itertools
from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from experiment_ops.core import (
    Deadline,
    Refused,
    checked,
    copy_verified,
    encoded,
    io,
    publish,
    read,
    sha,
    within,
)
from f21_lr_retention.storage import commit, verify

from finite_search.public import PublicMemory, SearchContext, world
from finite_search.search import stream
from finite_search.work import TABLES as SEARCH_TABLES
from finite_search.work import context_from
from puerto_rico.bots.base import Policy
from puerto_rico.bots.random_bot import RandomBot
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.catalog import FOUR_PLAYER_ROLES
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.model import GameState
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.expert_v4 import expert_bot_for_label
from puerto_rico.rl.rewards import terminal_rank

PROTOCOL = "MIDTERM_ROLE_Q_72_01"
TABLES = {
    "S": SEARCH_TABLES["S"],
    "E": SEARCH_TABLES["E"],
    "M1": ("Strategic", "Strategic", "Random"),
    "M2": SEARCH_TABLES["M2"],
}
ROUND_TARGETS = {"EARLY": 2, "MID": 5, "LATE": 8}
REPLICATES = 4
ACTION_CAP = 100_000
RoleOverride = Callable[[PuertoRicoEnv, dict[str, Any], list[int]], int]


class _ReplayEnv(PuertoRicoEnv):
    """Skip full-state hashes at intermediate steps; keep explicit boundary hashes."""

    def _metadata(self) -> dict[str, Any]:
        return {}


def _digest(value: Any) -> str:
    return hashlib.sha256(encoded(value)).hexdigest()


def table_order(table_id: str, rotation: int) -> tuple[str, ...]:
    """Clockwise order relative to the focal seat, using historical table mappings."""
    labels = TABLES[table_id]
    if table_id in ("S", "E"):
        return labels
    orders = tuple(dict.fromkeys(itertools.permutations(labels)))
    return orders[rotation % len(orders)]


def _opponents(table_id: str, focus: int, rotation: int, rng_seed: int) -> list[dict[str, Any]]:
    return [
        {
            "seat": (focus + offset) % 4,
            "label": label,
            "rng_seed": stream(rng_seed, "seat", (focus + offset) % 4)
            if label == "Random"
            else None,
        }
        for offset, label in enumerate(table_order(table_id, rotation), 1)
    ]


def make_policies(
    focal: Policy, table_id: str, focus: int, rotation: int, rng_seed: int
) -> dict[int, Policy]:
    """Give each simulation fresh private policy instances and paired per-seat RNGs."""
    policies = {focus: focal}
    for row in _opponents(table_id, focus, rotation, rng_seed):
        label = row["label"]
        bot: Policy
        if label == "Strategic":
            bot = StrategicHeuristicBot()
        elif label == "Random":
            bot = RandomBot(row["rng_seed"])
        else:
            bot = expert_bot_for_label(label)
        policies[row["seat"]] = bot
    return policies


def _source_stream(case: dict[str, Any]) -> int:
    return stream(case.get("protocol", PROTOCOL), "source-policy", case["split"], case["root_id"])


def _batch_stream(case: dict[str, Any], replicate: int, purpose: str) -> int:
    if replicate not in range(case.get("replicates", REPLICATES)):
        raise Refused(f"invalid terminal replicate: {replicate}")
    return stream(
        case.get("protocol", PROTOCOL),
        "terminal-label",
        case["split"],
        case["root_id"],
        replicate,
        purpose,
    )


def root_key(case: dict[str, Any]) -> str:
    namespace = case.get("root_namespace", "roots")
    return f"{namespace}/{case['split']}/{case['root_id']}"


def batch_key(case: dict[str, Any], replicate: int, namespace: str = "label-runs") -> str:
    return f"{namespace}/{case['split']}/{case['root_id']}/{replicate}"


def _from_backup(m: dict[str, Any], key: str, names: tuple[str, ...]) -> dict[str, Path] | None:
    mirror = within(Path(m["backup"]) / "main", key)
    receipts = sorted(io(mirror / "receipts").glob("*.json"))
    if not receipts:
        return None
    if len(receipts) != 1:
        raise Refused(f"ambiguous immutable mirror receipts: {key}")
    path = receipts[0]
    checked(path, path.stem)
    receipt = read(path)
    if receipt["identity"] != {"key": key, "binding": m["binding"]}:
        raise Refused(f"mirror receipt identity differs: {key}")
    if set(receipt["files"]) != set(names):
        raise Refused(f"mirror payload inventory differs: {key}")
    return {name: checked(within(mirror, name), receipt["files"][name]) for name in names}


def _local_files(m: dict[str, Any], key: str, names: tuple[str, ...]) -> dict[str, Path] | None:
    directory = within(Path(m["primary"]) / "main", key)
    if not io(directory / "receipt.json").is_file():
        return None
    receipt = verify(m, directory)
    if receipt["identity"] != {"key": key, "binding": m["binding"]}:
        raise Refused(f"local receipt identity differs: {key}")
    if set(receipt["files"]) != set(names):
        raise Refused(f"local payload inventory differs: {key}")
    return {name: within(directory, name) for name in names}


def _resume(
    m: dict[str, Any], key: str, names: tuple[str, ...], lease: Deadline
) -> dict[str, Path] | None:
    files = _local_files(m, key, names)
    if files is not None:
        return files
    backup = _from_backup(m, key, names)
    if backup is None:
        return None
    directory = within(Path(m["primary"]) / "main", key)
    files = {name: within(directory, name) for name in names}
    for name, path in files.items():
        lease.check()
        copy_verified(backup[name], path)
    commit(m, directory, files, {"key": key}, lease)
    return _local_files(m, key, names)


def _save(m: dict[str, Any], key: str, payloads: dict[str, Any], lease: Deadline) -> None:
    directory = within(Path(m["primary"]) / "main", key)
    files = {name: within(directory, name) for name in payloads}
    for name, path in files.items():
        lease.check()
        publish(path, payloads[name])
    commit(m, directory, files, {"key": key}, lease)


def save_record(m: dict[str, Any], key: str, data: dict[str, Any], lease: Deadline) -> None:
    """Publish an immutable single-payload record, repairing an interrupted commit."""
    files = _resume(m, key, ("data.json",), lease)
    if files is None:
        _save(m, key, {"data.json": data}, lease)
    elif sha(files["data.json"]) != _digest(data):
        raise Refused(f"immutable record differs: {key}")


def load_record(m: dict[str, Any], key: str, *, from_backup: bool = False) -> dict[str, Any] | None:
    """Read a bound receipt from both disks, or recover its payload from F alone."""
    reader = _from_backup if from_backup else _local_files
    files = reader(m, key, ("data.json",))
    return None if files is None else read(files["data.json"])


def load_blind(
    m: dict[str, Any], case: dict[str, Any], *, from_backup: bool = False
) -> dict[str, Any]:
    reader = _from_backup if from_backup else _local_files
    files = reader(m, root_key(case), ("blind.json", "source.json"))
    if files is None:
        raise Refused(f"missing source receipt: {root_key(case)}")
    return read(files["blind.json"])


def load_batch(m: dict[str, Any], case: dict[str, Any], replicate: int) -> dict[str, Any]:
    key = batch_key(case, replicate)
    files = _local_files(m, key, ("data.json",))
    if files is None:
        raise Refused(f"missing terminal receipt: {key}")
    return read(files["data.json"])


def _state(env: PuertoRicoEnv) -> GameState:
    if env.state is None:
        raise Refused("environment has no state")
    return env.state


def _ready(env: PuertoRicoEnv) -> DecisionRequest:
    decision = _state(env).pending_decision
    if decision is None or env.done:
        raise Refused("expected a live decision")
    return decision


def _source_root(env: PuertoRicoEnv, case: dict[str, Any]) -> bool:
    decision = _ready(env)
    focus: int = case["focus"]
    return (
        decision.actor == focus
        and decision.kind.value == "choose_role"
        and decision.round_index == ROUND_TARGETS[case["round_band"]]
    )


def _observe(env: PuertoRicoEnv, focus: int) -> dict[str, Any]:
    return {name: value.tolist() for name, value in env.observe(focus).items()}


def _role_action(env: PuertoRicoEnv, action_id: int) -> ChooseRole:
    action = env.codec.decode(action_id, _state(env))
    if not isinstance(action, ChooseRole):
        raise Refused("role root contained a non-role action")
    return action


def _role_options(env: PuertoRicoEnv, focus: int) -> list[int]:
    legal = [i for i, yes in enumerate(env.action_mask(focus)) if yes]
    if not 4 <= len(legal) <= 7:
        raise Refused("role root candidate count out of bounds")
    for action in legal:
        _role_action(env, action)
    return legal


def _root_payload(env: PuertoRicoEnv, memory: PublicMemory, case: dict[str, Any]) -> dict[str, Any]:
    if not _source_root(env, case):
        raise Refused("replayed decision is outside the configured root")
    focus = case["focus"]
    # Automatic transitions can change round and actor without emitting a public event.
    memory.update(env.observe_structured(0))
    context = SearchContext.capture(memory, env.action_mask(focus), "choose_role")
    return {
        **{
            key: case[key]
            for key in ("root_id", "split", "table_id", "focus", "rotation", "round_band")
        },
        "context": asdict(context),
        "observation": _observe(env, focus),
        "legal_actions": _role_options(env, focus),
    }


def _update_memory(env: PuertoRicoEnv, memory: PublicMemory) -> None:
    if _state(env).event_sequence != memory.sequence:
        memory.update(env.observe_structured(0))


def _advance(env: PuertoRicoEnv, action: int, actions: list[list[int]]) -> None:
    if len(actions) >= ACTION_CAP:
        raise Refused("play exceeded the replay action cap")
    actor = env.agent_selection
    mask = env.action_mask(actor)
    if not 0 <= action < len(mask) or not mask[action]:
        raise Refused(f"policy action {action} is outside the current legal mask")
    actions.append([actor, action])
    env.step(action)


def _act(env: PuertoRicoEnv, policies: dict[int, Policy]) -> int:
    actor = env.agent_selection
    return int(policies[actor].act(env.observe(actor), _ready(env), env.action_mask(actor)))


def collect_root(
    m: dict[str, Any], case: dict[str, Any], focal: Policy, lease: Deadline
) -> dict[str, Any]:
    """Record one preregistered role decision from a new real source trajectory."""
    key = root_key(case)
    files = _resume(m, key, ("blind.json", "source.json"), lease)
    if files is not None:
        return read(files["blind.json"])
    env = _ReplayEnv()
    env.reset(seed=case["source_seed"])
    memory = PublicMemory(env.observe_structured(0))
    focus, table, rotation = case["focus"], case["table_id"], case["rotation"]
    seed = _source_stream(case)
    policies = make_policies(focal, table, focus, rotation, seed)
    actions: list[list[int]] = []
    while not env.done and not _source_root(env, case):
        lease.check()
        if _state(env).round_index > ROUND_TARGETS[case["round_band"]]:
            raise Refused(f"source passed its assigned role decision: {key}")
        _advance(env, _act(env, policies), actions)
        _update_memory(env, memory)
    if env.done:
        raise Refused(f"source ended before its assigned role decision: {key}")
    blind = _root_payload(env, memory, case)
    state = _state(env)
    source = {
        "descriptor": case,
        "actual_role_action": _act(env, policies),
        "prefix_actions": actions,
        "source_state_hash": state_hash(state),
        "source_future_order_hash": _digest([kind.value for kind in state.plantation_deck]),
        "opponents": _opponents(table, focus, rotation, seed),
    }
    _save(m, key, {"blind.json": blind, "source.json": source}, lease)
    return load_blind(m, case)


def _sample(blind: dict[str, Any], seed: int) -> _ReplayEnv:
    sampled = world(context_from(blind["context"]), seed)
    env = _ReplayEnv(sampled.config)
    env.state = sampled.state
    # The public reconstruction uses a set for available roles. Store its normal
    # engine ordering in the root decision so process hash randomization is irrelevant.
    state = _state(env)
    state.pending_decision = replace(
        _ready(env),
        context={
            "available_roles": tuple(r for r in FOUR_PLAYER_ROLES if r in state.available_roles)
        },
    )
    focus = blind["focus"]
    if (
        env.agent_selection != focus
        or _role_options(env, focus) != blind["legal_actions"]
        or _observe(env, focus) != blind["observation"]
    ):
        raise Refused("sampled world differs from the source legal focal observation")
    return env


def _terminal(env: PuertoRicoEnv, focus: int) -> dict[str, Any]:
    if not env.terminated or env.truncated or env.state is None or not env.state.game_over:
        raise Refused("terminal continuation did not finish naturally")
    groups = env.ranking_groups
    group = next(i for i, group in enumerate(groups) if focus in group)
    scores = env.final_scores
    return {
        "state_hash": state_hash(env.state),
        "final_scores": {str(seat): score for seat, score in scores.items()},
        "ranking_groups": groups,
        "round": env.state.round_index,
        "end_conditions": sorted(env.state.triggered_end_conditions),
        "rank": 1 + sum(len(previous) for previous in groups[:group]),
        "rank_reward": terminal_rank(groups, focus),
        "tie_share": 1.0 / len(groups[0]) if group == 0 else 0.0,
        "vp_margin": scores[focus] - max(score for seat, score in scores.items() if seat != focus),
    }


def collect_batch(
    m: dict[str, Any],
    case: dict[str, Any],
    replicate: int,
    focal: Policy,
    lease: Deadline,
    *,
    candidates: list[int] | None = None,
    namespace: str = "label-runs",
) -> dict[str, Any]:
    """Commit one common-world replicate across the registered candidate set."""
    key = batch_key(case, replicate, namespace)
    world_seed = _batch_stream(case, replicate, "world")
    policy_seed = _batch_stream(case, replicate, "opponents")
    blind = load_blind(m, case)
    focus, table, rotation = blind["focus"], blind["table_id"], blind["rotation"]
    options = _paired_options(blind, candidates)
    files = _resume(m, key, ("data.json",), lease)
    if files is not None:
        batch = read(files["data.json"])
        if [row["action_id"] for row in batch["labels"]] != options:
            raise Refused("resumed replicate has a different candidate set")
        return batch
    labels = []
    root_world: str | None = None
    for action in options:
        lease.check()
        env = _sample(blind, world_seed)
        digest = state_hash(_state(env))
        if root_world is None:
            root_world = digest
        if digest != root_world:
            raise Refused("candidates in one replicate received different worlds")
        policies = make_policies(focal, table, focus, rotation, policy_seed)
        semantic = _role_action(env, action)
        actions: list[list[int]] = []
        _advance(env, action, actions)
        while not env.done:
            lease.check()
            _advance(env, _act(env, policies), actions)
        labels.append(
            {
                "root_id": blind["root_id"],
                "replicate": replicate,
                "action_id": action,
                "role": semantic.role.value,
                "actions": actions,
                **_terminal(env, focus),
            }
        )
    result = {
        "root_id": blind["root_id"],
        "replicate": replicate,
        "world_seed": world_seed,
        "world_hash": root_world,
        "opponent_stream": policy_seed,
        "opponents": _opponents(table, focus, rotation, policy_seed),
        "labels": labels,
        "blind_sha256": _digest(blind),
    }
    _save(m, key, {"data.json": result}, lease)
    return result


def _paired_options(blind: dict[str, Any], candidates: list[int] | None) -> list[int]:
    legal: list[int] = blind["legal_actions"]
    if candidates is None:
        return legal
    if not candidates or candidates != [action for action in legal if action in candidates]:
        raise Refused("paired candidates must be unique legal roles in canonical order")
    return candidates


def _replay_actions(
    env: PuertoRicoEnv,
    actions: list[list[int]],
    lease: Deadline,
    memory: PublicMemory | None = None,
) -> None:
    for actor, action in actions:
        lease.check()
        if env.done or env.agent_selection != actor:
            raise Refused("cold replay actor differs")
        env.step(action)
        if memory is not None:
            _update_memory(env, memory)


def verify_cold(
    m: dict[str, Any],
    case: dict[str, Any],
    replicate: int,
    lease: Deadline,
    *,
    candidates: list[int] | None = None,
    namespace: str = "label-runs",
) -> dict[str, Any]:
    """Rebuild the source role root and replay the terminal branches from F alone."""
    files = _from_backup(m, root_key(case), ("blind.json", "source.json"))
    batch = _from_backup(m, batch_key(case, replicate, namespace), ("data.json",))
    if files is None or batch is None:
        raise Refused("cold replay is missing a committed mirror transaction")
    blind, source, data = (
        read(files["blind.json"]),
        read(files["source.json"]),
        read(batch["data.json"]),
    )
    if (
        source["descriptor"] != case
        or data["root_id"] != case["root_id"]
        or data["replicate"] != replicate
    ):
        raise Refused("cold replay case identity differs")
    focus, table, rotation = case["focus"], case["table_id"], case["rotation"]
    if source["opponents"] != _opponents(table, focus, rotation, _source_stream(case)):
        raise Refused("cold replay source opponent configuration differs")
    original = _ReplayEnv()
    original.reset(seed=case["source_seed"])
    memory = PublicMemory(original.observe_structured(0))
    _replay_actions(original, source["prefix_actions"], lease, memory)
    original_state = _state(original)
    if (
        state_hash(original_state) != source["source_state_hash"]
        or _digest([kind.value for kind in original_state.plantation_deck])
        != source["source_future_order_hash"]
        or _digest(_root_payload(original, memory, case)) != sha(files["blind.json"])
        or data["blind_sha256"] != sha(files["blind.json"])
        or source["actual_role_action"] not in blind["legal_actions"]
    ):
        raise Refused("replayed public/source root differs")
    world_seed = _batch_stream(case, replicate, "world")
    policy_seed = _batch_stream(case, replicate, "opponents")
    if (
        data["world_seed"] != world_seed
        or data["opponent_stream"] != policy_seed
        or data["opponents"] != _opponents(table, focus, rotation, policy_seed)
        or [row["action_id"] for row in data["labels"]] != _paired_options(blind, candidates)
    ):
        raise Refused("cold replay candidate/world identity differs")
    for row in data["labels"]:
        lease.check()
        env = _sample(blind, world_seed)
        action, actions = row["action_id"], row["actions"]
        if (
            state_hash(_state(env)) != data["world_hash"]
            or row["root_id"] != case["root_id"]
            or row["replicate"] != replicate
            or not actions
            or actions[0] != [focus, action]
            or _role_action(env, action).role.value != row["role"]
        ):
            raise Refused("cold replay paired candidate root differs")
        _replay_actions(env, actions, lease)
        if any(row[name] != value for name, value in _terminal(env, focus).items()):
            raise Refused("cold replay terminal evidence differs")
    return {
        "root_id": case["root_id"],
        "replicate": replicate,
        "candidates": len(data["labels"]),
        "source_sha256": sha(files["source.json"]),
        "blind_sha256": sha(files["blind.json"]),
        "label_sha256": sha(batch["data.json"]),
        "world_hash": data["world_hash"],
        "source_replay_exact": True,
        "terminal_replay_exact": True,
    }


def play_game(
    case: dict[str, Any], focal: Policy, lease: Deadline, role_override: RoleOverride | None = None
) -> dict[str, Any]:
    """Play an optional out-of-domain fresh full game with the frozen continuation policies."""
    env = _ReplayEnv()
    env.reset(seed=case["source_seed"])
    focus, table, rotation = case["focus"], case["table_id"], case["rotation"]
    seed = _source_stream(case)
    policies = make_policies(focal, table, focus, rotation, seed)
    actions: list[list[int]] = []
    while not env.done:
        lease.check()
        actor = env.agent_selection
        if role_override is not None and actor == focus and _ready(env).kind.value == "choose_role":
            action = role_override(env, env.observe(actor), _role_options(env, actor))
        else:
            action = _act(env, policies)
        _advance(env, action, actions)
    return {
        "descriptor": case,
        "opponents": _opponents(table, focus, rotation, seed),
        "actions": actions,
        **_terminal(env, focus),
    }
