"""Freeze the common N05 baseline and dispatch factorial DEV whole games."""

from __future__ import annotations

import argparse
import sys
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psutil  # noqa: E402
from experiment_ops.core import checked, copy_verified, publish, sha  # noqa: E402
from experiment_ops.native import controller_lock, run  # noqa: E402

import n03_builder_operator as resources  # noqa: E402
import n04_builder_operator as upstream  # noqa: E402

PROTOCOL = "pr-final-20261202-role-economy-n5"
STUDY = resources.SHARED / "n05"
OPERATOR = STUDY / "operator"
ID = "FINAL_PROJECT_20261214_N05_ROLE_ECONOMY"
ROOTS = (Path("D:/PuertoRicoArtifacts") / ID, Path("F:/puertorico/PuertoRicoArtifactBackup") / ID)
AUDIT = "n05-seed-audit.json"
AUDIT_SHA = "80b8e9bbd96f21b9e53a7e322f6a4785ed8119409dc0fb62f5114a73db4ec8a9"
RUNNER = "scripts/n05_role_economy_games.py"
PROMPT = "prompts/prompt206_N05_ROLE_ECONOMY_DEV.md"
TEST = "tests/training/test_n05_role_economy_policy.py"
S0M_SHA = "f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639"
FILES = (
    "scripts/n05_role_economy_operator.py",
    RUNNER,
    "scripts/n05_role_economy_policy.py",
    "scripts/n05_role_economy_summary.py",
    "scripts/n04_builder_games.py",
    "scripts/n04_builder_model.py",
    "scripts/n04_builder_summary.py",
    "scripts/n03_builder_once.py",
    "scripts/n03_builder_operator.py",
    "scripts/n04_builder_operator.py",
    "scripts/n03_builder_gate.py",
    PROMPT,
    TEST,
)
BASE_FILE = "base-selection.json"
CUTOFF = resources.CUTOFF
TABLES = resources.TABLES
QUAL_SECONDS = 420
UNIT_SECONDS = 275

Chunk = tuple[str, int, int]


def chunks() -> list[Chunk]:
    pilots = [(table, 0, 0) for table in TABLES]
    return pilots + [(table, i, min(i + 1, 47)) for i in range(1, 48, 2) for table in TABLES]


def select_base(commit: str) -> dict[str, Any]:
    read_pair = upstream.verified_copy_pair
    summary, summary_sha = read_pair(upstream.ROOTS, "evidence/n04-builder-summary.json")
    exit_record, exit_sha = read_pair(upstream.ROOTS, "evidence/native-exit.json")
    fit, fit_sha = read_pair(upstream.ROOTS, upstream.FIT_RECEIPT)
    _, model_sha = read_pair(upstream.ROOTS, upstream.FIT_ARTIFACT)
    if (
        summary.get("protocol") != upstream.PROTOCOL
        or summary.get("games") != 1536
        or summary.get("triplets") != 512
        or summary.get("table_seed_blocks") != 128
        or summary.get("source_commit") != exit_record.get("source_commit")
        or exit_record.get("status") != "PASS"
        or fit.get("status") != "PASS"
        or model_sha != summary.get("model_sha256")
        or fit_sha != summary.get("fit_receipt_sha256")
        or model_sha != fit["artifacts"][Path(upstream.FIT_ARTIFACT).name]
    ):
        raise ValueError("N05 needs complete paired N04 results, closed jobs and frozen model")
    screens = summary["screens"]
    product_rank = summary["product_macro"]["arms"]["C"]["mean_rank"]
    primary = screens["primary"]["passed"] is True
    retention = screens["retention"]["passed"] is True
    target = product_rank <= 2
    return {
        "status": "PASS",
        "protocol": PROTOCOL,
        "source_commit": commit,
        "selected_base": "N04_C" if primary and retention and target else "s0M",
        "s0m_checkpoint_sha256": S0M_SHA,
        "n04_summary_sha256": summary_sha,
        "n04_exit_sha256": exit_sha,
        "n04_builder_model_sha256": model_sha,
        "n04_fit_receipt_sha256": fit_sha,
        "n04_criteria": {
            "primary_passed": primary,
            "retention_passed": retention,
            "product_mean_rank": product_rank,
            "C_target_passed": target,
        },
    }


def freeze(commit: str) -> dict[str, Any]:
    git = resources.git
    if git("rev-parse", "HEAD") != commit or git("branch", "--show-current") != (
        "codex/final-f21-m-product-screen"
    ):
        raise ValueError("N05 requires the exact current local development commit")
    for name in FILES:
        git("cat-file", "-e", f"{commit}:{name}")
    if git("status", "--porcelain", "--", "scripts", "src", "experiment_ops", PROMPT, TEST):
        raise ValueError("N05 execution scope differs from the local commit")
    for path in (resources.SHARED, *(root / "evidence" for root in ROOTS)):
        checked(path / AUDIT, AUDIT_SHA)
    baseline = select_base(commit)
    base_path = STUDY / BASE_FILE
    publish(base_path, baseline)
    for root in ROOTS:
        copy_verified(base_path, root / "evidence" / BASE_FILE)
    record = {
        "study": ID,
        "protocol": PROTOCOL,
        "source_commit": commit,
        "sources": {name: sha(ROOT / name) for name in FILES},
        "base_selection_sha256": sha(base_path),
        "seed_audit_sha256": AUDIT_SHA,
        "roots": [str(root) for root in ROOTS],
        "compute_end": CUTOFF,
        "hard_end": datetime.fromisoformat("2026-12-02T08:00:00+08:00").timestamp(),
        "budget": {"games": 3072, "scenes": 768, "blocks": 192, "chunks": len(chunks())},
        "chunk_plan": chunks(),
        "startup_base_gib": 9,
        "per_prospective_worker_gib": 1,
        "runtime_floor_gib": 6,
        "maximum_workers_before_all_first_blocks_and_after": [3, 4],
        "unit_ceiling_seconds": UNIT_SECONDS,
        "qualification_ceiling_seconds": QUAL_SECONDS,
    }
    manifest = STUDY / "execution-manifest.json"
    publish(manifest, record)
    for root in ROOTS:
        copy_verified(manifest, root / "evidence" / manifest.name)
    print(
        "FROZEN",
        manifest,
        sha(manifest),
        "BASE",
        baseline["selected_base"],
        sha(base_path),
        flush=True,
    )
    return record


def note(message: str) -> None:
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    text = f"{stamp} N05 {message}"
    print(text, flush=True)
    with (resources.SHARED / "handoff.md").open("a", encoding="utf-8") as output:
        output.write(f"\n- {text}\n")


def qualified(manifest: dict[str, Any]) -> str:
    row, fingerprint = upstream.verified_copy_pair(ROOTS, "evidence/qualification.json")
    if (
        row.get("status") != "PASS"
        or row.get("protocol") != PROTOCOL
        or row.get("source_commit") != manifest["source_commit"]
        or row.get("base_selection_sha256") != manifest["base_selection_sha256"]
    ):
        raise ValueError("N05 engineering qualification does not authenticate the common base")
    return fingerprint


def run_qualification(manifest: dict[str, Any]) -> None:
    with controller_lock(OPERATOR):
        target = Path("evidence/qualification.json")
        if not all((root / target).is_file() for root in ROOTS):
            paused = False
            while resources.safe_new_workers() == 0:
                if (OPERATOR / "STOP").exists() or time.time() + QUAL_SECONDS + 10 >= CUTOFF:
                    raise SystemExit("N05 qualification did not get a qualified resource slot")
                if not paused:
                    note("工程资格等待固定 RAM 与 C/D/F 空间保护。")
                    paused = True
                time.sleep(15)
            script = checked(ROOT / RUNNER, manifest["sources"][RUNNER])
            command = [
                sys.executable,
                "-X",
                "utf8",
                "-B",
                str(script),
                "qualify",
                "--unit-seconds",
                str(QUAL_SECONDS),
            ]
            result = run(command, ROOT, OPERATOR / "qualification", CUTOFF, QUAL_SECONDS)
            if result["exit_code"] != 0:
                raise ValueError(f"N05 qualification native failure: {result}")
            note(f"独立工程资格原生关闭记录 {result['directory']}。")
        note(f"工程资格双盘凭证 SHA256={qualified(manifest)}。")


def block_info(table: str, index: int) -> dict[str, Any] | None:
    name = f"dev/{table}/seed{index:02d}.json"
    if not all((root / name).is_file() for root in ROOTS):
        return None
    return upstream.verified_copy_pair(ROOTS, name)[0]


def complete(item: Chunk, manifest: dict[str, Any]) -> bool:
    table, first, last = item
    for index in range(first, last + 1):
        row = block_info(table, index)
        if row is None:
            return False
        if (
            row.get("protocol") != PROTOCOL
            or row.get("source_commit") != manifest["source_commit"]
            or row.get("base_selection_sha256") != manifest["base_selection_sha256"]
        ):
            raise ValueError(f"N05 found an incompatible previous block at {table}/{index}")
    return True


def worker_limit(manifest: dict[str, Any]) -> int:
    if not all(complete((table, 0, 0), manifest) for table in TABLES):
        return 3
    firsts = [block_info(table, 0) for table in TABLES]
    peak = max(row["resources"]["maximum"]["tree_rss"] for row in firsts if row is not None)
    return 4 if peak + resources.WRAPPER_BYTES <= resources.RESERVE_GIB * resources.GIB else 3


def dispatch(item: Chunk, manifest: dict[str, Any]) -> dict[str, Any]:
    table, first, last = item
    script = checked(ROOT / RUNNER, manifest["sources"][RUNNER])
    command = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        str(script),
        "play-block",
        "--table",
        table,
        "--seed-index",
        str(first),
        "--last-index",
        str(last),
        "--unit-seconds",
        str(UNIT_SECONDS),
    ]
    scope = OPERATOR / "units" / f"{table}-{first:02d}-{last:02d}"
    return run(command, ROOT, scope, CUTOFF, UNIT_SECONDS)


def supervise(manifest: dict[str, Any]) -> None:
    qualified(manifest)
    stopped = OPERATOR / "STOP"
    active: dict[Future[dict[str, Any]], Chunk] = {}
    passed = 0
    failures = []
    with controller_lock(OPERATOR), ThreadPoolExecutor(max_workers=4) as pool:
        pending = deque(item for item in chunks() if not complete(item, manifest))
        skipped = len(chunks()) - len(pending)
        note(f"正式开始，待派 {len(pending)}，已有完整单元 {skipped}。")
        limit = 3
        while active or (
            pending and not stopped.exists() and time.time() + UNIT_SECONDS + 10 < CUTOFF
        ):
            if limit != 4:
                limit = worker_limit(manifest)
                if limit == 4:
                    note("四桌首块实测及包装余量达标，资源满足时可最多四并行。")
            if not stopped.exists() and time.time() + UNIT_SECONDS + 10 < CUTOFF:
                count = min(limit - len(active), resources.safe_new_workers(), len(pending))
                if count > 0:
                    batch = [pending.popleft() for _ in range(count)]
                    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                    publish(
                        OPERATOR / "dispatch" / f"{stamp}.json",
                        {
                            "available_bytes": psutil.virtual_memory().available,
                            "active_units": list(active.values()),
                            "new_units": batch,
                            "worker_limit": limit,
                        },
                    )
                    active.update({pool.submit(dispatch, item, manifest): item for item in batch})
            if not active:
                time.sleep(15)
                continue
            done, _ = wait(active, timeout=15, return_when=FIRST_COMPLETED)
            for future in done:
                item = active.pop(future)
                try:
                    result = future.result()
                    if result["exit_code"] != 0 or not complete(item, manifest):
                        raise RuntimeError(str(result))
                    passed += 1
                    note(f"{item} 双盘完成。原生关闭凭证 {result['directory']}。")
                except Exception as error:
                    failures.append({"unit": item, "error": repr(error)})
                    note(f"{item} 按原身份待核查。{error!r}")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        publish(
            OPERATOR / f"dispatch-result-{stamp}.json",
            {
                "passed": passed,
                "resumed_complete": skipped,
                "failed": failures,
                "pending": list(pending),
            },
        )
    if failures or pending:
        raise SystemExit("N05 has unfinished units; inspect native closures before resume")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "qualify", "supervise"))
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    manifest = freeze(args.source_commit)
    if args.action == "qualify":
        run_qualification(manifest)
    elif args.action == "supervise":
        supervise(manifest)


if __name__ == "__main__":
    main()
