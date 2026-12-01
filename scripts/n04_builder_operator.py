"""Qualify the frozen N04 Ridge gate and schedule paired whole games."""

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
from experiment_ops.core import checked, copy_verified, publish, read, sha  # noqa: E402
from experiment_ops.native import controller_lock, run  # noqa: E402

from n03_builder_operator import (  # noqa: E402
    CUTOFF,
    GIB,
    RESERVE_GIB,
    SHARED,
    TABLES,
    WRAPPER_BYTES,
    git,
    safe_new_workers,
)
from n03_builder_operator import (  # noqa: E402
    ROOTS as N03_ROOTS,
)

PROTOCOL = "pr-final-20261202-builder-gate-n4"
STUDY = SHARED / "n04"
OPERATOR = STUDY / "operator"
ID = "FINAL_PROJECT_20261214_N04_BUILDER_GATE"
ROOTS = (Path("D:/PuertoRicoArtifacts") / ID, Path("F:/puertorico/PuertoRicoArtifactBackup") / ID)
AUDIT = "n04-seed-audit.json"
AUDIT_SHA = "5bf8af97302c58c3aa0187b5ba13774c214d4e907f21d7f74c796e1f270595c6"
RUNNER = "scripts/n04_builder_games.py"
TRAINER = "scripts/n04_builder_model.py"
PROMPT = "prompts/prompt205_N04_BUILDER_RIDGE_GATE_DEV.md"
TEST = "tests/training/test_n04_builder_model.py"
FILES = (
    "scripts/n04_builder_operator.py",
    RUNNER,
    TRAINER,
    "scripts/n04_builder_summary.py",
    "scripts/n03_builder_gate.py",
    "scripts/n03_builder_once.py",
    "scripts/n03_builder_operator.py",
    "scripts/n03_builder_summary.py",
    PROMPT,
    TEST,
)
FIT_ARTIFACT = "evidence/n04-builder-ridge-model.json"
OOF_ARTIFACT = "evidence/n04-builder-oof.json"
FIT_RECEIPT = "evidence/n04-builder-fit-receipt.json"
FIT_SECONDS = 150
QUAL_SECONDS = 420
UNIT_SECONDS = 275

Chunk = tuple[str, int, int]


def chunks() -> list[Chunk]:
    pilots = [(table, 0, 0) for table in TABLES]
    return pilots + [(table, i, min(i + 2, 31)) for i in range(1, 32, 3) for table in TABLES]


def verified_copy_pair(roots: tuple[Path, Path], name: str) -> tuple[dict[str, Any], str]:
    primary, backup = (root / name for root in roots)
    fingerprint = sha(primary)
    checked(backup, fingerprint)
    return read(primary), fingerprint


def freeze(commit: str) -> dict[str, Any]:
    if git("rev-parse", "HEAD") != commit or git("branch", "--show-current") != (
        "codex/final-f21-m-product-screen"
    ):
        raise ValueError("N04 requires the exact current commit on the development branch")
    for name in FILES:
        git("cat-file", "-e", f"{commit}:{name}")
    if git("status", "--porcelain", "--", "scripts", "src", "experiment_ops", PROMPT, TEST):
        raise ValueError("N04 execution scope differs from the local commit")
    for path in (SHARED, *(root / "evidence" for root in ROOTS)):
        checked(path / AUDIT, AUDIT_SHA)
    summary, summary_sha = verified_copy_pair(N03_ROOTS, "evidence/n03-builder-summary.json")
    labels, labels_sha = verified_copy_pair(N03_ROOTS, "evidence/n03-builder-paired-labels.json")
    closure, closure_sha = verified_copy_pair(N03_ROOTS, "evidence/native-exit.json")
    if (
        summary.get("games") != 1536
        or summary.get("pairs") != 768
        or summary.get("table_seed_blocks") != 192
        or closure.get("status") != "PASS"
        or not labels
    ):
        raise ValueError("N04 requires complete, mirrored and closed-out N03 evidence")
    record = {
        "study": ID,
        "protocol": PROTOCOL,
        "source_commit": commit,
        "sources": {name: sha(ROOT / name) for name in FILES},
        "roots": [str(root) for root in ROOTS],
        "seed_audit_sha256": AUDIT_SHA,
        "n03_training_input_sha256": {
            "summary": summary_sha,
            "labels": labels_sha,
            "exit": closure_sha,
        },
        "compute_end": CUTOFF,
        "hard_end": datetime.fromisoformat("2026-12-02T08:00:00+08:00").timestamp(),
        "budget": {"games": 1536, "triplets": 512, "blocks": 128, "chunks": len(chunks())},
        "chunk_plan": chunks(),
        "startup_base_gib": 9,
        "per_prospective_worker_gib": 1,
        "runtime_floor_gib": 6,
        "maximum_workers_before_all_first_blocks_and_after": [3, 4],
        "unit_ceiling_seconds": UNIT_SECONDS,
        "qualification_ceiling_seconds": QUAL_SECONDS,
    }
    path = STUDY / "execution-manifest.json"
    publish(path, record)
    for root in ROOTS:
        copy_verified(path, root / "evidence" / path.name)
    print("FROZEN", path, sha(path), flush=True)
    return record


def note(message: str) -> None:
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    text = f"{stamp} N04 {message}"
    print(text, flush=True)
    with (SHARED / "handoff.md").open("a", encoding="utf-8") as output:
        output.write(f"\n- {text}\n")


def bounded_work(
    action: str, script: str, args: list[str], seconds: int, manifest: dict[str, Any]
) -> None:
    checked(ROOT / script, manifest["sources"][script])
    paused = False
    while safe_new_workers() == 0:
        if (OPERATOR / "STOP").exists() or time.time() + seconds + 10 >= CUTOFF:
            raise SystemExit(f"N04 {action} did not get a qualified resource slot")
        if not paused:
            note(f"{action} 等待固定 RAM 和 C/D/F 空间保护。")
            paused = True
        time.sleep(15)
    command = [sys.executable, "-X", "utf8", "-B", str(ROOT / script), *args]
    result = run(command, ROOT, OPERATOR / action, CUTOFF, seconds)
    if result["exit_code"] != 0:
        raise ValueError(f"N04 {action} native failure: {result}")
    note(f"{action} 原生关闭记录 {result['directory']}。")


def model_digest() -> str:
    _, fingerprint = verified_copy_pair(ROOTS, FIT_ARTIFACT)
    return fingerprint


def verify_fit(manifest: dict[str, Any]) -> str:
    fit, _ = verified_copy_pair(ROOTS, FIT_RECEIPT)
    provenance = fit["provenance"]
    upstream = manifest["n03_training_input_sha256"]
    digest = model_digest()
    _, oof = verified_copy_pair(ROOTS, OOF_ARTIFACT)
    if (
        fit["status"] != "PASS"
        or fit["protocol"] != PROTOCOL
        or provenance["source_commit"] != manifest["source_commit"]
        or provenance["n03_summary_sha256"] != upstream["summary"]
        or provenance["n03_labels_sha256"] != upstream["labels"]
        or fit["artifacts"][Path(FIT_ARTIFACT).name] != digest
        or fit["artifacts"][Path(OOF_ARTIFACT).name] != oof
    ):
        raise ValueError("N04 fit artifacts differ from the frozen source or label set")
    return digest


def run_fit(manifest: dict[str, Any]) -> None:
    with controller_lock(OPERATOR):
        if not all(
            (root / name).is_file()
            for root in ROOTS
            for name in (FIT_ARTIFACT, OOF_ARTIFACT, FIT_RECEIPT)
        ):
            upstream = manifest["n03_training_input_sha256"]
            args = [
                "fit",
                "--source-commit",
                manifest["source_commit"],
                "--n03-summary-sha256",
                upstream["summary"],
                "--n03-labels-sha256",
                upstream["labels"],
                "--output-primary",
                str(ROOTS[0] / "evidence"),
                "--output-backup",
                str(ROOTS[1] / "evidence"),
            ]
            bounded_work("fit", TRAINER, args, FIT_SECONDS, manifest)
        note(f"冻结 Ridge 系数 SHA256={verify_fit(manifest)}。")


def qualified(manifest: dict[str, Any]) -> str:
    receipt, fingerprint = verified_copy_pair(ROOTS, "evidence/qualification.json")
    if (
        receipt.get("status") != "PASS"
        or receipt.get("protocol") != PROTOCOL
        or receipt.get("source_commit") != manifest["source_commit"]
        or receipt.get("model_sha256") != model_digest()
    ):
        raise ValueError("N04 engineering qualification must match source and model")
    return fingerprint


def run_qualification(manifest: dict[str, Any]) -> None:
    with controller_lock(OPERATOR):
        verify_fit(manifest)
        relative = Path("evidence/qualification.json")
        if not all((root / relative).is_file() for root in ROOTS):
            bounded_work(
                "qualification",
                RUNNER,
                ["qualify", "--unit-seconds", str(QUAL_SECONDS)],
                QUAL_SECONDS,
                manifest,
            )
        note(f"独立工程资格 SHA256={qualified(manifest)}。")


def block_info(table: str, index: int) -> dict[str, Any] | None:
    name = f"dev/{table}/seed{index:02d}.json"
    if not all((root / name).is_file() for root in ROOTS):
        return None
    return verified_copy_pair(ROOTS, name)[0]


def complete(selection: Chunk, commit: str, model_sha: str) -> bool:
    table, first, last = selection
    for index in range(first, last + 1):
        row = block_info(table, index)
        if row is None:
            return False
        if (
            row.get("protocol") != PROTOCOL
            or row.get("source_commit") != commit
            or row.get("model_sha256") != model_sha
        ):
            raise ValueError(f"N04 block identity differs: {table}/{index}")
    return True


def worker_limit(commit: str, model_sha: str) -> int:
    if not all(complete((table, 0, 0), commit, model_sha) for table in TABLES):
        return 3
    firsts = [block_info(table, 0) for table in TABLES]
    peak = max(row["resources"]["maximum"]["tree_rss"] for row in firsts if row is not None)
    return 4 if peak + WRAPPER_BYTES <= RESERVE_GIB * GIB else 3


def dispatch(item: Chunk, manifest: dict[str, Any]) -> dict[str, Any]:
    table, first, last = item
    checked(ROOT / RUNNER, manifest["sources"][RUNNER])
    command = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        str(ROOT / RUNNER),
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
    model_sha = verify_fit(manifest)
    qualified(manifest)
    commit = manifest["source_commit"]
    stopped = OPERATOR / "STOP"
    active: dict[Future[dict[str, Any]], Chunk] = {}
    passed = 0
    failures = []
    with controller_lock(OPERATOR), ThreadPoolExecutor(max_workers=4) as pool:
        pending = deque(item for item in chunks() if not complete(item, commit, model_sha))
        skipped = len(chunks()) - len(pending)
        note(f"正式评测开始，待派 {len(pending)}，已存 {skipped}。")
        limit = 3
        while active or (
            pending and not stopped.exists() and time.time() + UNIT_SECONDS + 10 < CUTOFF
        ):
            if limit != 4:
                limit = worker_limit(commit, model_sha)
                if limit == 4:
                    note("首块实测及包装余量核验，资源达标时可四并行。")
            if not stopped.exists() and time.time() + UNIT_SECONDS + 10 < CUTOFF:
                count = min(limit - len(active), safe_new_workers(), len(pending))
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
                    if result["exit_code"] != 0 or not complete(item, commit, model_sha):
                        raise RuntimeError(str(result))
                    passed += 1
                    note(f"{item} 双盘完成。原生关闭记录 {result['directory']}。")
                except Exception as error:
                    failures.append({"unit": item, "error": repr(error)})
                    note(f"{item} 待按冻结身份检查。{error!r}")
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
        raise SystemExit("N04 has unfinished units; inspect native closures before resume")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "fit", "qualify", "supervise"))
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    manifest = freeze(args.source_commit)
    if args.action == "fit":
        run_fit(manifest)
    elif args.action == "qualify":
        run_qualification(manifest)
    elif args.action == "supervise":
        supervise(manifest)


if __name__ == "__main__":
    main()
