"""Freeze, qualify and dispatch independent N10 paired economic confirmation."""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter, deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import psutil  # noqa: E402
from experiment_ops.core import checked, copy_verified, publish, sha  # noqa: E402
from experiment_ops.native import controller_lock, run  # noqa: E402

import n03_builder_operator as resources  # noqa: E402
import n04_builder_operator as mirrored  # noqa: E402
import n08_incumbent as prior  # noqa: E402
import n09_settler_operator as similar  # noqa: E402

PROTOCOL = "pr-final-20261202-economic-confirm-n10"
STUDY_ID = "FINAL_PROJECT_20261214_N10_ECONOMIC_CONFIRM"
ROOTS = tuple(
    Path(base) / STUDY_ID
    for base in (
        "D:/PuertoRicoArtifacts",
        "F:/puertorico/PuertoRicoArtifactBackup",
    )
)
STUDY = resources.SHARED / "n10"
OPERATOR = STUDY / "operator"
RUNNER = "scripts/n10_economic_games.py"
PROMPT = "prompts/prompt211_N10_ECONOMIC_CONFIRM_DEV.md"
SEED_AUDIT = "n10-seed-audit.json"
SEED_AUDIT_SHA = "670ed6207d9a3968f0a55c7e21c832302eef0274de2502581fdf156db5a9cbf2"
N07_COMMIT = "ec70553a3f3a746646c56559da172e2e54659662"
N07_CENTERS = "4fe716f486bec886f4ecb88c9aa31bad18778bc0b57d5c0da9613449df771320"
N07_SUMMARY = "b6ced8ea2b939318dca0637eb7ac84f6beaa4472089cc5d845bedf526f5f341b"
N07_EXIT = "88013dbce5937759d098e5f25742c6d31968b7168c85e2c6a8d0724ce38e4a43"
THETA = ("-13/20", "13/5", "39/20", "0", "-143/40", "39/20", "-91/20", "-39/20")
CHECKPOINT_SHA = "f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639"
CONFIG_SHA = "a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437"
OLD_POLICY_FILES = (
    "scripts/n07_policy_games.py",
    "scripts/n07_public_policy.py",
    "scripts/n07_es.py",
    "scripts/n05_role_economy_policy.py",
    "scripts/n03_builder_gate.py",
    "src/puerto_rico/core/engine.py",
    "src/puerto_rico/rl/action_codec.py",
    "src/puerto_rico/rl/observation.py",
)
FILES = (
    RUNNER,
    "scripts/n10_economic_operator.py",
    "scripts/n10_economic_summary.py",
    PROMPT,
    *OLD_POLICY_FILES,
)
TABLES = ("T_X", "T_S")
QUAL_SECONDS = 420
UNIT_SECONDS = 240
CUTOFF = resources.CUTOFF
Chunk = tuple[str, int, int]
Document = dict[str, Any]


def paired_publish(name: str, row: Document) -> str:
    shared = STUDY / name
    publish(shared, row)
    for root in ROOTS:
        copy_verified(shared, root / "evidence" / name)
    return sha(shared)


def note(message: str) -> None:
    row = f"{datetime.now().astimezone().isoformat(timespec='seconds')} N10 {message}"
    print(row, flush=True)
    with (resources.SHARED / "handoff.md").open("a", encoding="utf-8") as stream:
        stream.write(f"\n- {row}\n")


def chunk_plan() -> list[Chunk]:
    first = [(table, 0, 0) for table in TABLES]
    rest = [(table, i, min(i + 2, 95)) for i in range(1, 96, 3) for table in TABLES]
    return first + rest


def source_provenance() -> Document:
    n06, summary_sha, exit_sha = prior._finished_n06()
    context, summary, digest, closed = prior._finished_n07(n06, summary_sha, exit_sha)
    checks = (
        summary["source_commit"] == N07_COMMIT,
        context.centers_sha256 == N07_CENTERS,
        digest == N07_SUMMARY,
        closed == N07_EXIT,
        summary["selection"]["selected_candidate"] == "A",
        summary["selection"]["M_passed_all_required_gates"] is False,
        context.centers is not None and tuple(context.centers["M"]) == THETA,
        context.execution["s0m_checkpoint_sha256"] == CHECKPOINT_SHA,
    )
    if not all(checks):
        raise ValueError("N10 inputs do not match the completed and retained N07 decision")
    return {
        "source_commit": N07_COMMIT,
        "centers_sha256": N07_CENTERS,
        "summary_sha256": N07_SUMMARY,
        "native_exit_sha256": N07_EXIT,
        "execution_manifest_sha256": context.execution_manifest_sha256,
        "dev_plan_sha256": context.dev_plan_sha256,
    }


def freeze(commit: str) -> Document:
    git = resources.git
    if (git("rev-parse", "HEAD"), git("branch", "--show-current")) != (
        commit,
        "codex/final-n10-economic-confirm",
    ):
        raise ValueError("N10 requires the exact isolated development commit")
    for path in FILES:
        git("cat-file", "-e", f"{commit}:{path}")
    for path in OLD_POLICY_FILES:
        if git("rev-parse", f"{commit}:{path}") != git("rev-parse", f"{N07_COMMIT}:{path}"):
            raise ValueError(f"N10 requires the unchanged N07 policy and core source: {path}")
    if git("status", "--porcelain", "--", "scripts", "src", "experiment_ops", PROMPT):
        raise ValueError("N10 execution scope differs from its local commit")
    for root in (resources.SHARED, *(root / "evidence" for root in ROOTS)):
        checked(root / SEED_AUDIT, SEED_AUDIT_SHA)
    row = {
        "schema": 1,
        "status": "PASS",
        "study": STUDY_ID,
        "protocol": PROTOCOL,
        "source_commit": commit,
        "roots": [str(root) for root in ROOTS],
        "sources": {name: sha(ROOT / name) for name in FILES},
        "seed_audit_sha256": SEED_AUDIT_SHA,
        "checkpoint_sha256": CHECKPOINT_SHA,
        "config_sha256": CONFIG_SHA,
        "n07": source_provenance(),
        "frozen_theta": list(THETA),
        "engine": "basic-4p-v2",
        "action_schema": 3,
        "observation_schema": 2,
        "inference": "cpu-fp32-frozen-n07-public-economic-policy",
        "teacher": False,
        "arms": ["A", "M"],
        "budget": {"dev_games": 1536, "dev_pairs": 768, "table_seed_blocks": 192},
        "chunk_plan": chunk_plan(),
        "storage": {"encoding": "gzip", "mtime": 0, "compresslevel": 2},
        "compute_end": CUTOFF,
        "hard_end": datetime.fromisoformat("2026-12-02T08:00:00+08:00").timestamp(),
        "bounded_seconds": {"qualification": QUAL_SECONDS, "unit": UNIT_SECONDS},
        "resource_admission": {"base_gib": 9, "new_worker_gib": 1, "running_floor_gib": 6},
    }
    print(
        "FROZEN",
        STUDY / "execution-manifest.json",
        paired_publish("execution-manifest.json", row),
        flush=True,
    )
    return row


def can_start(seconds: int) -> bool:
    return not (OPERATOR / "STOP").exists() and time.time() + seconds + 10 < CUTOFF


def run_unit(action: str, args: list[str], scope: Path, seconds: int, row: Document) -> Document:
    code = checked(ROOT / RUNNER, row["sources"][RUNNER])
    command = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        str(code),
        action,
        *args,
        "--unit-seconds",
        str(seconds),
    ]
    return run(command, ROOT, OPERATOR / scope, CUTOFF, seconds)


def qualified(row: Document) -> str:
    receipt, fingerprint = mirrored.verified_copy_pair(ROOTS, "evidence/qualification.json")
    if (
        receipt.get("status") != "PASS"
        or receipt.get("protocol") != PROTOCOL
        or receipt.get("source_commit") != row["source_commit"]
        or receipt.get("execution_manifest_sha256") != sha(STUDY / "execution-manifest.json")
        or receipt.get("real_games", 0) < 4
        or not receipt.get("cases")
    ):
        raise ValueError("N10 qualification does not show two-table N07 parity")
    return fingerprint


def qualify(row: Document) -> None:
    with controller_lock(OPERATOR):
        if not all((root / "evidence/qualification.json").is_file() for root in ROOTS):
            paused = False
            while resources.safe_new_workers() == 0:
                if not can_start(QUAL_SECONDS):
                    raise SystemExit("N10 engineering reached the protected cutoff")
                if not paused:
                    note("工程复演等待安全进程余量。")
                    paused = True
                time.sleep(8)
            if not can_start(QUAL_SECONDS):
                raise SystemExit("N10 engineering stopped before obtaining a bounded lease")
            result = run_unit("qualify", [], Path("qualification"), QUAL_SECONDS, row)
            if result["exit_code"] != 0:
                raise ValueError(f"N10 parity qualification failed: {result}")
            note(f"工程复演原生已退出 {result['directory']}。")
        note(f"两桌 N07 重演资格双盘 SHA256={qualified(row)}。")


def production_admission(row: Document) -> str:
    admission = {
        "schema": 1,
        "status": "PASS",
        "protocol": PROTOCOL,
        "source_commit": row["source_commit"],
        "execution_manifest_sha256": sha(STUDY / "execution-manifest.json"),
        "qualification_sha256": qualified(row),
        "n07": row["n07"],
        "frozen_theta": row["frozen_theta"],
    }
    fingerprint = paired_publish("production-admission.json", admission)
    note(f"独立生产已准入，SHA256={fingerprint}；无需 N08/N09 科学结果。")
    return fingerprint


def supervise(row: Document) -> None:
    from n10_economic_games import block_paths, block_receipt_paths, load_context, read_block

    with controller_lock(OPERATOR):
        production_admission(row)
        context = load_context()

        def group_peak(item: Chunk) -> int | None:
            table, first, last = item
            peaks = []
            for index in range(first, last + 1):
                paths = (*block_paths(table, index), *block_receipt_paths(table, index))
                if not all(path.is_file() for path in paths):
                    return None
                proof = read_block(table, index, context=context, replay=False)
                peaks.append(proof["resources"]["maximum"]["tree_rss"])
            return max(peaks)

        def dispatch(item: Chunk) -> Document:
            table, first, last = item
            return run_unit(
                "play-block",
                ["--table", table, "--seed-index", str(first), "--last-index", str(last)],
                Path("dev-units") / f"{table}-{first:02d}-{last:02d}",
                UNIT_SECONDS,
                row,
            )

        pending = deque(item for item in chunk_plan() if group_peak(item) is None)
        active: dict[Future[Document], Chunk] = {}
        attempts: Counter[Chunk] = Counter()
        failures: list[Document] = []
        peak = 0
        with ThreadPoolExecutor(max_workers=4) as pool:
            while active or (pending and can_start(UNIT_SECONDS)):
                if pending and can_start(UNIT_SECONDS):
                    slots = similar.available_slots(len(active), peak, upstream_closed=True)
                    if slots:
                        batch = [pending.popleft() for _ in range(min(slots, len(pending)))]
                        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                        publish(
                            OPERATOR / "dev-dispatch" / f"{stamp}.json",
                            {
                                "units": batch,
                                "already_active": len(active),
                                "available_bytes": psutil.virtual_memory().available,
                            },
                        )
                        for item in batch:
                            attempts[item] += 1
                            active[pool.submit(dispatch, item)] = item
                if not active:
                    time.sleep(8)
                    continue
                done, _ = wait(active, timeout=8, return_when=FIRST_COMPLETED)
                for future in done:
                    item = active.pop(future)
                    try:
                        result = future.result()
                        measured = group_peak(item)
                        if result["exit_code"] != 0 or measured is None:
                            raise ValueError(f"incomplete registered paired group: {result}")
                        peak = max(peak, measured)
                        note(f"DEV {item} 双盘、原生退出 {result['directory']}。")
                    except Exception as error:
                        note(f"DEV {item} 有界退出 {error!r}。")
                        if attempts[item] < 2 and can_start(UNIT_SECONDS):
                            pending.append(item)
                        else:
                            failures.append({"unit": item, "error": repr(error)})
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        publish(
            OPERATOR / f"dev-result-{stamp}.json",
            {
                "pending": list(pending),
                "failed": failures,
                "peak_worker_tree_rss": peak,
            },
        )
        if failures or pending:
            raise SystemExit("N10 saved complete paired blocks and exact remaining units")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "qualify", "supervise", "run"))
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    row = freeze(args.source_commit)
    if args.action in ("qualify", "run"):
        qualify(row)
    if args.action in ("supervise", "run"):
        supervise(row)


if __name__ == "__main__":
    main()
