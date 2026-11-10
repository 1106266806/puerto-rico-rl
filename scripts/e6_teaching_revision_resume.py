"""Resume E6 DEV with the missing registered parent-opponent loader."""

from __future__ import annotations

import sys
import time
from collections import Counter
from functools import cache
from pathlib import Path

from experiment_ops.core import checked, read, sha
from experiment_ops.native import controller_lock, verify_exit

from scripts import e6_teaching_control as baseline
from scripts import e6_teaching_revision as rev
from scripts.critic_binding import adapted

ops, control = rev.ops, rev.control
MODULE = "scripts.e6_teaching_revision_resume"
SOURCE = "scripts/e6_teaching_revision_resume.py"
REPAIR = "control/repairs/parent_opponents.json"
RETRY = "control/repairs/parent_opponents_adapter_retry01.json"
QUAL = "qualification/parent_opponents.json"
PARENTS = ("P0", "P1", "P2")
FAILED_UNIT = "176b4be1548b4d2a93a711bc60f22f08"
FAILED_INDEX = 108
QUAL_BUILD_FAILURE = "df543e0a74db4e679724ee146c0eddfa"
_original_admit = ops.admit


def signed_repair():
    row = ops.get(REPAIR)
    if row["manifest"] != ops.authority_sha("manifest") or row["failed_unit"] != FAILED_UNIT:
        raise ValueError("DEV repair is registered against a different manifest")
    if ops.exists(RETRY):
        retry = ops.get(RETRY)
        if retry["parent"] != sha(ops.BACKUP / REPAIR):
            raise ValueError("DEV qualification retry lost its repair ancestry")
        row["source_sha"] = retry["source_sha"]
    checked(ops.ROOT / SOURCE, row["source_sha"])
    return row


def independent_exit():
    scopes = (ops.CONTROL, ops.OWNER)
    locks = [
        dict(path=str(p), sha256=sha(p)) for root in scopes for p in root.rglob("controller.lock")
    ]
    proof = verify_exit(list(scopes), locks)
    if proof["status"] != "PASS":
        raise ValueError("Previous DEV owner still has registered processes")
    return proof


def parent_references():
    from puerto_rico.rl.expert_pool_p2_observation import CONTRACT
    from scripts import e6_student_rev02_ops as asset

    refs = {}
    proven = rev.read_evidence()["inherited_inputs"]["input_inventory"]["parents"]
    for row in proven:
        name = row["name"]
        relative = f"inputs/{name}.pkl.gz"
        for root in (asset.PRIMARY, asset.BACKUP):
            checked(root / relative, row["sha256"])
        refs[name] = dict(
            path=str(asset.BACKUP / relative),
            sha256=row["sha256"],
            input_contract=CONTRACT,
            kind="A",
        )
    if set(refs) != set(PARENTS):
        raise ValueError("Parent opponent inventory is incomplete")
    return refs


def prefix():
    """Verify all committed DEV seats can be inherited without opponent changes."""
    schedule = ops.schedule()["dev"]
    if schedule[FAILED_INDEX] != ["H_role", "D7", 0, 0, 0]:
        raise ValueError("Unexpected failed scenario")
    refs = parent_references()
    endpoints = [ops.get(ops.train_path(p, 500)) for p in range(3)]
    for row in endpoints:
        for root in (ops.PRIMARY, ops.BACKUP):
            checked(root / row["payload"], row["sha256"])
        if row["update"] != 500 or row["identity"][-1] != ops.authority_sha("manifest"):
            raise ValueError("The 500-step endpoints are not from the frozen experiment")
    paths = {}
    draws: Counter[tuple[str, str, int, int, int, int]] = Counter()
    for index, (mode, table, start, parent, taught) in enumerate(schedule):
        for i in range(start, start + ops.EVAL_BLOCK):
            name = ops.dev_path(mode, table, i, parent, taught)
            if index >= FAILED_INDEX:
                if ops.exists(name):
                    raise ValueError("The failed or a subsequent unit has committed results")
                continue
            row = ops.get(name)
            expected_model = endpoints[parent]["sha256"] if taught else refs[f"P{parent}"]["sha256"]
            if (
                row["games"] != 4
                or row["status"] != "PASS"
                or row["model_sha"] != expected_model
                or (row["mode"], row["table"], row["start"], row["parent"], row["taught"])
                != (mode, table, i, parent, taught)
            ):
                raise ValueError("DEV prefix receipt identity mismatch")
            games = ops.load(row["payload"], row["sha256"])
            if len(games) != 4:
                raise ValueError("DEV prefix has a truncated scene")
            for seat, game in enumerate(games):
                scene = ops.dev_scene(mode, table, i, seat)
                if (
                    game["spec"] != scene
                    or not game["replay_verified"]
                    or any(x in PARENTS for x in scene["opponents"])
                ):
                    raise ValueError("A committed scene is incomplete or affected by the repair")
                draws[mode, table, i, parent, taught, seat] += 1
            paths[name] = sha(ops.BACKUP / name)
    actual = Counter(tuple(read(p)["logical"]) for p in (ops.BACKUP / "budget/dev").glob("*.json"))
    failed = ("H_role", "D7", 0, 0, 0, 0)
    if sum(draws.values()) != 1728 or actual != draws + Counter([failed]):
        raise ValueError(
            "Physical attempt ledger differs from the committed prefix and one failure"
        )
    expected_files = {
        p.relative_to(ops.BACKUP).as_posix() for p in (ops.BACKUP / "dev").glob("*/*/P*/*.json")
    }
    if expected_files != set(paths):
        raise ValueError("Unexpected DEV receipt outside the validated prefix")
    return paths, refs


def register_repair():
    if time.time() >= ops.CUTS["07:00"]:
        raise TimeoutError("Engineering revision cutoff")
    from scripts.role_window_control import actual_context

    context = actual_context()
    proof = independent_exit()
    with (
        controller_lock(ops.OWNER),
        controller_lock(ops.CONTROL),
        controller_lock(control.WORKER_LOCK),
    ):
        ops.check_sources()
        state = ops.get("control/status.json")
        fault = ops.get(f"control/faults/{FAILED_UNIT}.json")
        if (
            state["stage"] != "DEPENDENCY_STOP"
            or ops.exists(REPAIR)
            or ops.exists("control/seal.json")
            or fault["phase"] != "dev"
            or fault["indices"] != [FAILED_INDEX]
            or fault["type"] != "StopIteration"
        ):
            raise ValueError("No matching closed DEV failure")
        root = ops.CONTROL / "units" / FAILED_UNIT
        result = read(root / "monitor_result.json")["result"]
        location = Path(result["directory"])
        checked(location / "closed.json", result["closed_sha256"])
        stderr = checked(location / "stderr.log", result["stderr_sha256"]).read_text(
            encoding="utf8"
        )
        if result["exit_code"] != 1 or "self.entry = next(p for p in manifest" not in stderr:
            raise ValueError("The failure is not the registered parent-opponent lookup")
        if ops.git("branch", "--show-current") != "codex/next-generation-ai" or ops.git(
            "diff", "--name-only", "HEAD", "--", SOURCE
        ):
            raise ValueError("DEV repair source is not frozen in the development branch")
        ops.git("ls-files", "--error-unmatch", SOURCE)
        prior, refs = prefix()
        digest = ops.put(
            REPAIR,
            dict(
                manifest=ops.authority_sha("manifest"),
                failed_unit=FAILED_UNIT,
                previous_state=state,
                exit_proof=proof,
                context=context,
                source_sha=sha(ops.ROOT / SOURCE),
                commit=ops.git("rev-parse", "HEAD"),
                inherited=prior,
                parents=refs,
                resumed_at=FAILED_INDEX,
                physical_attempts_at_registration=1729,
                added_games_budget=0,
            ),
        )
        print(dict(repair=digest, inherited_games=4 * len(prior)), flush=True)


def dev_admit(*, sources=False):
    _original_admit(sources=sources)
    signed_repair()


def register_retry():
    if time.time() >= ops.CUTS["07:00"]:
        raise TimeoutError("Engineering revision cutoff")
    proof = independent_exit()
    with (
        controller_lock(ops.OWNER),
        controller_lock(ops.CONTROL),
        controller_lock(control.WORKER_LOCK),
    ):
        ops.check_sources()
        repair = ops.get(REPAIR)
        fault = ops.get(f"control/faults/{QUAL_BUILD_FAILURE}.json")
        if (
            ops.exists(RETRY)
            or ops.exists(QUAL)
            or ops.exists("control/seal.json")
            or ops.get("control/status.json")["stage"] != "DEPENDENCY_STOP"
            or fault["phase"] != "q-dev"
            or fault["type"] != "ValueError"
            or "frozen source adapter anchor changed" not in fault["error"]
        ):
            raise ValueError("No matching zero-game adapter construction failure")
        inherited, _ = prefix()
        if inherited != repair["inherited"] or ops.git("diff", "--name-only", "HEAD", "--", SOURCE):
            raise ValueError("Retry changes the DEV prefix or uses uncommitted sources")
        digest = ops.put(
            RETRY,
            dict(
                parent=sha(ops.BACKUP / REPAIR),
                failure=QUAL_BUILD_FAILURE,
                exit_proof=proof,
                source_sha=sha(ops.ROOT / SOURCE),
                commit=ops.git("rev-parse", "HEAD"),
                unchanged_games=1728,
                physical_attempts=1729,
                qualification_games=0,
            ),
        )
        print(dict(adapter_retry=digest), flush=True)


def validity(stage, indices):
    if stage not in {"q-dev", "dev", "score"}:
        raise ValueError("Only repaired DEV and its adapter qualification can dispatch")
    baseline.validity(stage, indices)
    if stage == "dev" and indices[0] < FAILED_INDEX:
        raise ValueError("Already committed DEV units cannot be reissued")


def gates(stage, indices):
    signed_repair()
    if stage == "q-dev":
        if ops.exists(QUAL) or ops.budget_used("dev") != 1729:
            raise ValueError("Adapter qualification must precede DEV resumption")
        return
    proof = ops.get(QUAL)
    if (
        proof["status"] != "PASS"
        or proof["repair"] != sha(ops.BACKUP / REPAIR)
        or proof["source_sha"] != signed_repair()["source_sha"]
    ):
        raise ValueError("DEV parent adapter qualification missing")
    rev.gates(stage, indices)


def work_api():
    from scripts import e6_teaching_revision_work as work

    work._work.evaluate_game = evaluation_game()
    return work


@cache
def lane_class():
    from puerto_rico.rl import expert_pool_credit as credit
    from puerto_rico.rl.generalist_runtime import Lane, Neural

    class ParentLane(credit.Lane):
        _make_bots = adapted(
            credit.Lane._make_bots,
            {
                **credit.Lane._make_bots.__globals__,
                "Neural": Neural,
                "parents": signed_repair()["parents"],
            },
            [
                (
                    '        elif policy == "Strategic":',
                    "        elif policy in parents:\n"
                    "            bot = Neural(parents[policy], stream, seat)\n"
                    '        elif policy == "Strategic":',
                )
            ],
        )
        advance = Lane.advance

    return ParentLane


def evaluation_game():
    from puerto_rico.rl.expert_pool_credit import Lane
    from scripts import e6_teaching_revision_work as work

    def new_lane(assets, scene):
        return select_lane(scene, Lane, lane_class)(assets, scene)

    fn = work._work.evaluate_game
    return adapted(fn, {**fn.__globals__, "Lane": new_lane}, [])


def select_lane(scene, base, factory):
    has_parent = any(value in PARENTS for value in scene["opponents"])
    if has_parent != (scene["table"] in {"D7", "D8"}):
        raise ValueError("Parent opponents disagree with the registered table")
    return factory() if has_parent else base


def qualify_adapter(check):
    import pickle

    import torch

    from puerto_rico.rl import expert_pool_credit as credit
    from puerto_rico.rl.expert_pool_p2_state import capture
    from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State
    from puerto_rico.rl.generalist_runtime import Neural
    from scripts.e6_student_data import actor_step, parent_model
    from scripts.e6_teaching_revision_work import source_game
    from scripts.p2_transactions import fingerprint

    membership = rev.read_evidence()["membership"]
    receipt, fixture = source_game("qualification/intent_0.json", membership)
    env_bytes = fixture["joint"]["query"]["pending"]["before_env"]
    actor = pickle.loads(env_bytes).agent_selection
    refs = signed_repair()["parents"]
    comparisons = []

    class FirstAction(Exception):
        pass

    for table in ("D7", "D8"):
        for p, name in enumerate(PARENTS):
            check()
            scene = next(
                scene
                for scene in ops.schedule()["scenarios"]
                if scene["table"] == table
                and name in scene["opponents"]
                and (scene["seat"] + scene["opponents"].index(name) + 1) % 4 == actor
            )
            cls = select_lane(scene, credit.Lane, lane_class)
            lane = cls.__new__(cls)
            lane.assets, lane.spec, lane.seat = ops.EXPERT_BACKUP, scene, scene["seat"]
            lane.env = pickle.loads(env_bytes)
            seed = credit.seed("opponent", scene["stream"], table, scene["episode"], actor)
            global_rng = torch.get_rng_state()
            reference = Neural(refs[name], seed, actor)
            if not torch.equal(global_rng, torch.get_rng_state()):
                raise ValueError("Parent opponent construction changed global Torch RNG")
            lane._make_bots()
            bot = lane.bots[actor]
            model, digest = parent_model(p)
            rng = torch.Generator(device="cpu").manual_seed(seed)
            if (
                not isinstance(bot, Neural)
                or bot.reference != refs[name]
                or digest != refs[name]["sha256"]
            ):
                raise ValueError("Wrong registered opponent identity")
            if fingerprint(model.state_dict()) != fingerprint(bot.model.state_dict()):
                raise ValueError("Registered opponent differs from the frozen parent weights")
            action = bot.act_env(lane.env)
            if action != actor_step(lane.env, model, rng, "sample") or not torch.equal(
                bot.rng.get_state(), rng.get_state()
            ):
                raise ValueError("Registered opponent action or RNG differs")
            if not lane.env.action_mask()[action]:
                raise ValueError("Registered opponent selected an illegal action")
            if reference.act_env(lane.env) != action:
                raise ValueError("Existing Neural implementation disagrees with parent adapter")
            for offset, label in enumerate(scene["opponents"], 1):
                seat = (scene["seat"] + offset) % 4
                if label in PARENTS or label == "Strategic":
                    continue
                stream = credit.seed("opponent", scene["stream"], table, scene["episode"], seat)
                expected = FrozenExpert(lane.assets, label, seed=stream, seat=seat)
                State.compact(expected)
                if fingerprint(capture(expected)) != fingerprint(capture(lane.bots[seat])):
                    raise ValueError("Existing expert identity or random stream changed")
            lane.focal = None
            bot.rng.manual_seed(seed)

            def first_action(dispatched, expected=action):
                if dispatched != expected:
                    raise ValueError("Lane.advance dispatched a different action")
                raise FirstAction

            lane.step = first_action
            try:
                lane.advance()
            except FirstAction:
                pass
            else:
                raise ValueError("Lane.advance failed to reach the registered parent opponent")
            if not torch.equal(bot.rng.get_state(), rng.get_state()):
                raise ValueError("Lane.advance used a different opponent random stream")
            comparisons.append(
                dict(
                    table=table,
                    parent=name,
                    action=action,
                    opponent_seed=seed,
                    fixture=receipt["sha256"],
                    frozen_parent=digest,
                )
            )
    ops.put(
        QUAL,
        dict(
            status="PASS",
            repair=sha(ops.BACKUP / REPAIR),
            source_sha=signed_repair()["source_sha"],
            games=0,
            comparisons=comparisons,
        ),
    )


def science():
    if not ops.exists(QUAL):
        control.status("QUALIFICATION_DEV_ADAPTER", resumed_at=FAILED_INDEX)
        control.dispatch("q-dev")
    repair = signed_repair()
    for name, digest in repair["inherited"].items():
        for root in (ops.PRIMARY, ops.BACKUP):
            checked(root / name, digest)
    for index, key in enumerate(ops.dev_schedule()):
        if index < FAILED_INDEX:
            continue
        mode, table, start, parent, taught = key
        if not all(
            ops.exists(ops.dev_path(mode, table, i, parent, taught))
            for i in range(start, start + ops.EVAL_BLOCK)
        ):
            control.dispatch("dev", index)
        if (index + 1) % 6 == 0:
            control.status("DEV", games=(index + 1) * 16, target=2880)
    ops.put("dev/complete.json", dict(games=2880))
    if not ops.exists("dev/result.json"):
        control.dispatch("score")
    result = ops.get("dev/result.json")
    control.status(result["status"], False, games=2880, updates=1500, gates=result["gates"])


def install():
    ops.MODULE = MODULE
    ops.admit = dev_admit
    vars(control).update(
        validity=validity,
        gates=gates,
        science=science,
        worker_api=work_api,
        qualify_adapter=qualify_adapter,
        MAXIMA={**rev.MAXIMA, "q-dev": 420},
    )
    control.worker = adapted(
        baseline.worker,
        vars(control),
        [
            ("from scripts import e6_teaching_work as work", "work = worker_api()"),
            ("                from scripts.e6_teaching_score import score\n\n", ""),
            (
                'work.evaluate("H_role", "D2", 0, 0, 0, check, qualification=True)',
                "qualify_adapter(check)",
            ),
        ],
    )


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "register" and not args:
        register_repair()
    elif mode == "register-retry" and not args:
        register_retry()
    else:
        install()
        if mode == "worker" and len(args) >= 2:
            control.worker(args[0], args[1], [int(i) for i in args[2:]])
        elif not args and mode in {"run", "supervise", "seal", "witness", "finalize"}:
            getattr(control, mode)()
        else:
            raise SystemExit("Invalid DEV repair command")
