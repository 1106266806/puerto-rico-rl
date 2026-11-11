"""Independent sealed-prefix integrity and native-exit audit, without policy calls.

The scientific controller never imports this module. Partial labels are checked
for integrity only; no label/effect averages or partial confirmation scores are
computed. Saved semantic logs are replayed by the headless core, without bots.
"""

from __future__ import annotations

import hashlib
import json
import os
import pickle
import re
import stat
import sys
import time
import zipfile
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from experiment_ops.core import checked, publish, read, sha, within
from experiment_ops.native import identities, verify_exit

from puerto_rico.core import scoring
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from scripts import e6_advice_precision as runner
from scripts import e6_advice_selection as source_runner
from scripts import e6_advice_selection_monitor as monitoring

MANIFEST = "c52b8b3e1770449602cfa09f06e7e7cd20c7bb6fd29ad8028a4bbd6b927fbf58"
FREEZE = "be763485e49aa7ba896917074fe643f9ae06354c1f74c5ba85a1a5208f9eb6d5"
BASE = runner.CONTROL.with_name(runner.CONTROL.name + "_closeout_audit")
BRANCH = re.compile(r"labels/(\d{3})_([2-7])_([PE])\.json")
PAIR = re.compile(r"labels/(\d{3})_([2-7])\.json")
SUPERVISOR = (43532, 134388986918919439)


def listing(root: Path, check: Callable[[], None]) -> dict[str, int]:
    """Reject reparse entries and unknown file kinds in the complete inventory."""
    if not root.is_dir() or root.is_symlink():
        raise ValueError("Missing ordinary audit root")
    root_info = root.lstat()
    if not stat.S_ISDIR(root_info.st_mode) or getattr(root_info, "st_file_attributes", 0) & 0x400:
        raise ValueError("Audit root is a reparse entry or non-directory")
    pending, result = [root], {}
    while pending:
        check()
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                    raise ValueError("Audit inventory encountered a reparse entry")
                path = Path(entry.path)
                if stat.S_ISDIR(info.st_mode):
                    pending.append(path)
                elif stat.S_ISREG(info.st_mode):
                    result[path.relative_to(root).as_posix()] = info.st_size
                else:
                    raise ValueError("Unknown audit file kind")
    return result


def replay_terminal(
    outcome: dict[str, Any],
    source: dict[str, Any],
    side: str,
    check: Callable[[], None],
) -> int:
    """Rebuild every semantic action and terminal score from the original seed."""
    root, scene = source["root"], source["result"]["spec"]
    if side not in {"P", "E"} or outcome["contract"] != "label-continuation-core-v1":
        raise ValueError("Unknown continuation representation or side")
    frame, result = outcome["terminal_core"], outcome["result"]
    saved = pickle.loads(frame["env"])
    actions = result["actions"]
    prefix = root["lane"]["actions"]
    if (
        frame["spec"] != scene
        or result["spec"] != scene
        or frame["actions"] != actions
        or actions[: len(prefix)] != prefix
        or len(actions) <= len(prefix)
        or actions[len(prefix)] != root[side]
        or result["replay_verified"] is not True
        or outcome["arbitrary_midgame_resume"] is not False
        or saved.terminated is not True
        or saved.truncated is not False
        or not saved.state.game_over
        or state_hash(saved.state) != result["state_hash"]
        or frame["state_hash"] != result["state_hash"]
        or saved.config.engine_version != frame["engine_version"]
        or saved.config.ruleset_version != frame["ruleset_version"]
        or saved.action_schema_version != frame["action_schema_version"]
        or saved.observation_schema_version != frame["observation_schema_version"]
        or saved.state.seed != scene["seed"]
    ):
        raise ValueError("Saved compact branch has a different source, action prefix or terminal")
    first = outcome["first"]
    first_length = None if first is None else len(first["core"]["actions"])
    if first is not None and (
        not first["micro"]
        or not first_length
        or first["core"]["spec"] != scene
        or first["core"]["actions"][-1] != first["action"]
        or actions[:first_length] != first["core"]["actions"]
        or first_length <= len(prefix)
    ):
        raise ValueError("Saved next complete focal action is not a terminal prefix")
    state = new_game(seed=scene["seed"])
    for count, action in enumerate(actions, 1):
        if count % 32 == 1:
            check()
        apply_action(state, action_from_dict(action))
        if first_length == count:
            first_env = pickle.loads(first["core"]["env"])
            if state_hash(state) != first["core"]["state_hash"] or state_hash(state) != state_hash(
                first_env.state
            ):
                raise ValueError("Independent next-action prefix replay differs")
    scores = scoring.final_scores(state.players)
    groups = scoring.ranking_groups(state.players, scores)
    if (
        not state.game_over
        or state_hash(state) != result["state_hash"]
        or scores != result["scores"]
        or scores != saved.final_scores
        or groups != result["ranking_groups"]
        or groups != saved.ranking_groups
        or frame["micro_actions"] != result["micro_actions"]
        or frame["expert_actions"] != result["expert_actions"]
    ):
        raise ValueError("Independent complete semantic replay or terminal scoring differs")
    return 4 * scores[scene["seat"]] - sum(scores.values())


def check_pair(record: dict[str, Any], branches: dict[str, Any]) -> None:
    """A completed pair must reference exactly both validated physical arms."""
    if set(record["arms"]) != {"P", "E"} or set(branches) != {"P", "E"}:
        raise ValueError("A completed pair lacks one of its physical branches")
    for side, branch in branches.items():
        if record["arms"][side] != branch["receipt"]:
            raise ValueError("Pair and branch durable receipts differ")
    if record["delta_thirds"] != branches["E"]["margin"] - branches["P"]["margin"]:
        raise ValueError("Pair label differs from independently reconstructed terminal scores")


def audit(check: Callable[[], None]) -> dict[str, Any]:
    """Audit sealed bytes and every submitted label; partial work remains partial."""
    began = time.monotonic()
    ops, p, f, c, owner = (
        runner.ops,
        runner.PRIMARY,
        runner.BACKUP,
        runner.CONTROL,
        runner.ops.OWNER,
    )
    manifest = ops.get("control/manifest.json")
    if ops.authority_sha("manifest") != MANIFEST or manifest["freeze"] != FREEZE:
        raise ValueError("Closeout target differs from the registered precision task")
    seal = ops.get("control/seal.json")
    status = ops.get("control/status.json")
    if seal["dispatch_allowed"] is not False or status["dispatch_allowed"] is not False:
        raise ValueError("The scientific scope must be sealed before independent closeout")
    if seal["task"] != runner.TASK or seal["status"] != status["stage"]:
        raise ValueError("Seal and closed task status differ")
    scopes = [c, owner]
    locks = [
        dict(path=str(path), sha256=sha(path))
        for root in scopes
        for path in root.rglob("controller.lock")
    ]
    if SUPERVISOR not in identities(scopes):
        raise ValueError("Expected supervisor identity is not registered")
    exit_proof = verify_exit(scopes, locks)
    if exit_proof["status"] != "PASS":
        raise ValueError("Original native scope has not independently exited")
    check()
    left, right = listing(p, check), listing(f, check)
    if left != right:
        raise ValueError("D/F file membership or byte lengths differ")
    digests: dict[str, str] = {}
    for index, name in enumerate(sorted(left)):
        if index % 64 == 0:
            check()
        a, b = within(p, name), within(f, name)
        if os.path.samestat(a.stat(), b.stat()):
            raise ValueError("D/F replicas are aliased")
        digests[name] = sha(a)
        checked(b, digests[name])
    inv = ops.get("control/inventory.json")
    inventory = {row["path"]: row for row in inv}
    post = {"control/inventory.json", "control/seal.json", "control/witness.zip"}
    if len(inv) != len(inventory) or set(inventory) & post or set(left) != set(inventory) | post:
        raise ValueError("Sealed inventory has duplicates, omissions or additions")
    for name, row in inventory.items():
        if row["size"] != left[name] or row["sha256"] != digests[name]:
            raise ValueError("Sealed inventory differs from independently hashed bytes")
    if digests["control/inventory.json"] != seal["inventory_sha256"] or (
        digests["control/witness.zip"] != seal["witness_archive_sha256"]
    ):
        raise ValueError("Seal lost its exact inventory or witness archive")
    freeze = ops.get("control/freeze.json")
    if ops.authority_sha("freeze") != FREEZE:
        raise ValueError("Frozen source pointer differs")
    for index, (name, digest) in enumerate(freeze["files"].items()):
        if index % 64 == 0:
            check()
        checked(within(ops.ROOT, name), digest)
    witness_files = 0
    control_files = listing(c, check)
    with zipfile.ZipFile(f / "control/witness.zip") as archive:
        members = archive.namelist()
        expected_members = {name for name in control_files if Path(name).name != "controller.lock"}
        if len(set(members)) != len(members) or set(members) != expected_members:
            raise ValueError("Duplicate, missing or additional witness archive members")
        for index, name in enumerate(members):
            if index % 64 == 0:
                check()
            path = within(c, name)
            if name.endswith("/") or not path.is_file() or path.name == "controller.lock":
                raise ValueError("Witness archive has an unexpected member")
            if hashlib.sha256(archive.read(name)).hexdigest() != sha(path):
                raise ValueError("Archived and original native witness bytes differ")
            witness_files += 1
    tickets: dict[tuple[int, int], list[dict[str, Any]]] = {}
    units, failures = [], []
    monitor = monitoring.make_monitor(ops)
    for ticket_path in sorted((c / "tickets").glob("*.json")):
        check()
        ticket = read(ticket_path)
        runner.validity(ticket["stage"], ticket["indices"])
        if ticket["manifest"] != MANIFEST:
            raise ValueError("Native ticket belongs to another frozen task")
        unit = c / "units" / ticket["token"]
        closed = read(unit / "monitor_result.json")
        result = closed["result"]
        checked(Path(result["directory"]) / "closed.json", result["closed_sha256"])
        qualified = closed["status"] == "PASS" and result["exit_code"] == 0
        if qualified:
            monitor.audit(unit)
        else:
            failures.append(
                dict(
                    token=ticket["token"],
                    stage=ticket["stage"],
                    indices=ticket["indices"],
                    native=result,
                    monitor_sha=sha(unit / "monitor_result.json"),
                )
            )
        row = dict(token=ticket["token"], qualified=qualified, indices=ticket["indices"])
        units.append(row | dict(stage=ticket["stage"]))
        if ticket["stage"] == "labels":
            tickets.setdefault(tuple(ticket["indices"]), []).append(row)
    closures = 0
    for scope in scopes:
        for path in scope.rglob("closed.json"):
            if read(path)["all_job_processes_exited"] is not True:
                raise ValueError("A registered native Job has no complete process closure")
            closures += 1
    from scripts.e6_advice_precision_work import SourceAdapter
    from scripts.p2_transactions import fingerprint

    source = SourceAdapter(source_runner)
    root_index: int | None = None
    root_value: Any = None
    branches: dict[tuple[int, int], dict[str, Any]] = {}
    qualified_pairs = set()
    reservations: Counter[tuple[int, int, str]] = Counter()
    for path in (f / "budget/continuation").glob("*.json"):
        budget = ops.get(path.relative_to(f).as_posix())
        logical = budget["logical"]
        if (
            budget["stage"] != "continuation"
            or not isinstance(logical, list)
            or len(logical) != 3
            or type(logical[0]) is not int
            or logical[0] not in range(384)
            or type(logical[1]) is not int
            or logical[1] not in range(2, 8)
            or logical[2] not in {"P", "E"}
        ):
            raise ValueError("An attempt reservation has an unregistered continuation identity")
        reservations[tuple(logical)] += 1
    branch_count, action_count = 0, 0
    for name in sorted(left):
        match = BRANCH.fullmatch(name)
        if match is None:
            continue
        check()
        i, repeat, side = int(match[1]), int(match[2]), match[3]
        if i >= 384:
            raise ValueError("Out-of-range source root")
        if i != root_index:
            root_value = source.collection(i)
            root_index = i
        original_receipt, value = root_value
        binding = source.binding(original_receipt, value)
        expected = dict(
            index=i,
            repeat=repeat,
            collection=binding["source_collection_sha"],
            **binding,
            task=runner.TASK,
            manifest=MANIFEST,
            side=side,
            seed=ops.seed("continuation", i, repeat),
            model=binding["oldparent_model"],
        )
        receipt = ops.get(name)
        if receipt["identity"] != expected or digests[receipt["payload"]] != receipt["sha256"]:
            raise ValueError(
                "New branch lost its original source, repeat, model or physical payload"
            )
        if reservations[(i, repeat, side)] < 1:
            raise ValueError("A complete physical branch lacks its prior attempt reservation")
        outcome = ops.load(receipt["payload"], receipt["sha256"])
        if outcome["references"] != expected:
            raise ValueError("Compact payload and durable receipt identify different branches")
        margin = replay_terminal(outcome, value, side, check)
        # RNG shape is validated without sampling or comparing statistical effects.
        import torch

        for state in [outcome["rng"]] + ([outcome["first"]["rng"]] if outcome["first"] else []):
            torch.Generator(device="cpu").set_state(state)
        branches.setdefault((i, repeat), {})[side] = dict(receipt=receipt, margin=margin)
        action_count += len(outcome["result"]["actions"])
        branch_count += 1
    pairs = 0
    for name in sorted(left):
        match = PAIR.fullmatch(name)
        if match is None:
            continue
        i, repeat = int(match[1]), int(match[2])
        record = ops.get(name)
        arms = branches.get((i, repeat), {})
        if record["status"] != "PASS":
            raise ValueError("A submitted label has no complete PASS pair")
        check_pair(record, arms)
        common = {
            k: v for k, v in arms["P"]["receipt"]["identity"].items() if k not in {"side", "model"}
        }
        if any(record.get(key) != val for key, val in common.items()):
            raise ValueError("Pair identity does not match its actual physical branches")
        owners = tickets.get((i, repeat), [])
        if not owners:
            raise ValueError("A submitted label lacks a registered native ticket")
        if all(row["qualified"] for row in owners):
            qualified_pairs.add((i, repeat))
        pairs += 1
    counts = {name: ops.budget_used(name) for name in runner.CAPS}
    if any(counts[name] > cap for name, cap in runner.CAPS.items()) or counts["test"] != 0:
        raise ValueError("Physical attempt ledger exceeds the registered budget")
    submitted_roots = sum(
        all((i, repeat) in qualified_pairs for repeat in range(2, 8)) for i in range(384)
    )
    # Fit/confirmation payloads remain separately identified, never scored here.
    scientific_complete = ops.exists("result.json")
    if scientific_complete and (pairs != 2304 or submitted_roots != 384 or failures):
        raise ValueError("A scientific result was published without a completely qualified dataset")
    if ops.exists("labels/complete.json") and (pairs != 2304 or submitted_roots != 384):
        raise ValueError("A completed-dataset cursor claims missing or unqualified labels")
    if ops.exists("learning/gate8.json") and (
        pairs != 2304 or submitted_roots != 384 or counts["fit"] < 1
    ):
        raise ValueError("A fitted endpoint precedes the complete fixed dataset or fit ledger")
    referenced_payloads = set()
    for name in left:
        if name.endswith(".json"):
            row = ops.get(name)
            if isinstance(row, dict) and "payload" in row:
                if row["payload"] not in digests or digests[row["payload"]] != row["sha256"]:
                    raise ValueError("Durable receipt has no matching physical payload")
                referenced_payloads.add(row["payload"])
    orphaned = sorted({name for name in left if name.endswith(".pkl.gz")} - referenced_payloads)
    temporary = sorted(name for name in left if name.endswith((".tmp", ".pending", ".part")))
    if temporary:
        raise ValueError("Unresolved temporary transactions remain in the sealed assets")
    if (
        listing(p, check) != left
        or listing(f, check) != right
        or listing(c, check) != control_files
    ):
        raise ValueError("A sealed file inventory changed during independent audit")
    return dict(
        status="PASS",
        task=runner.TASK,
        manifest=MANIFEST,
        freeze=FREEZE,
        task_stage=status["stage"],
        science_result_present=scientific_complete,
        dual_files=len(left),
        dual_bytes=sum(left.values()),
        witness_files=witness_files,
        source_files=len(freeze["files"]),
        seal_sha256=digests["control/seal.json"],
        exit_proof=exit_proof,
        native_units=len(units),
        native_closures=closures,
        native_failures=failures,
        orphaned_uncommitted_payloads=orphaned,
        counts=counts,
        submitted_label_pairs=pairs,
        qualified_label_pairs=len(qualified_pairs),
        roots_with_all_six_new_repeats=submitted_roots,
        complete_branch_payloads=branch_count,
        independent_semantic_actions_replayed=action_count,
        half_pairs=[list(key) for key, arms in branches.items() if len(arms) != 2],
        full_labels_required=2304,
        partial_scientific_inference=False,
        new_policy_calls=0,
        new_fits=0,
        effect_aggregates_computed=0,
        confirmation_statistics_audited=False,
        audit_scope="Sealed bytes, native exits and label replays; no effect scoring",
        seconds=time.monotonic() - began,
        byte_fingerprints=fingerprint(digests),
    )


def main() -> None:
    for name in (
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[name] = "1"
    if len(sys.argv) == 3 and sys.argv[1] == "body":
        import psutil  # type: ignore[import-untyped]  # Existing runtime without stubs.

        checked(Path(__file__), sys.argv[2])

        process = psutil.Process()
        allowed = process.cpu_affinity()
        process.cpu_affinity([allowed[0]])
        began = time.monotonic()

        def guard() -> None:
            if time.monotonic() - began > 870 or time.time() >= runner.ops.CUTS["08:10"]:
                raise TimeoutError("Independent engineering closeout deadline")
            runner.ops.guard()
            if (
                process.memory_info().rss > 6 * 2**30
                or psutil.virtual_memory().available < 6 * 2**30
            ):
                raise MemoryError("Independent closeout resources")

        body = audit(guard)
        checked(Path(__file__), sys.argv[2])
        publish(BASE.with_suffix(".json"), body | dict(audit_source_sha256=sys.argv[2]))
    elif not sys.argv[1:]:
        if BASE.exists() or BASE.with_suffix(".json").exists():
            raise FileExistsError("Preserve existing independent closeout evidence")
        if not runner.ops.exists("control/seal.json"):
            raise ValueError("Independent closeout requires the original sealed scope")
        relative = Path(__file__).resolve().relative_to(runner.ops.ROOT).as_posix()
        runner.ops.git("ls-files", "--error-unmatch", relative)
        if runner.ops.git("diff", "--name-only", "HEAD", "--", relative):
            raise ValueError("Independent audit source must be locally committed")
        source_sha = sha(Path(__file__))
        monitor = monitoring.make_monitor(runner.ops)
        native = monitor.run(
            [
                str(runner.ops.PYTHON),
                "-B",
                "-m",
                "scripts.e6_advice_precision_closeout",
                "body",
                source_sha,
            ],
            BASE,
            runner.ops.CUTS["08:10"],
            900,
        )
        if native["exit_code"] != 0:
            raise RuntimeError("Independent native closeout did not complete")
        publish(
            BASE / "execution.json",
            dict(
                native=native,
                resources=monitor.audit(BASE),
                source_sha256=sha(Path(__file__)),
                local_commit=runner.ops.git("rev-parse", "HEAD"),
            ),
        )
        saved = read(BASE.with_suffix(".json"))
        print(
            json.dumps(
                {
                    key: saved[key]
                    for key in (
                        "status",
                        "task_stage",
                        "submitted_label_pairs",
                        "qualified_label_pairs",
                        "independent_semantic_actions_replayed",
                        "counts",
                        "seconds",
                    )
                }
            ),
            flush=True,
        )
    else:
        raise SystemExit("Invalid independent closeout command")


if __name__ == "__main__":
    main()
