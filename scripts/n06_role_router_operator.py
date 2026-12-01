"""Select the frozen N06 fixed reference, fit the router and dispatch whole games."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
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
import n04_builder_operator as mirrored  # noqa: E402
import n05_role_economy_operator as upstream  # noqa: E402

PROTOCOL = "pr-final-20261202-role-router-n6"
STUDY = resources.SHARED / "n06"
OPERATOR = STUDY / "operator"
ID = "FINAL_PROJECT_20261214_N06_ROLE_ROUTER"
ROOTS = (Path("D:/PuertoRicoArtifacts") / ID, Path("F:/puertorico/PuertoRicoArtifactBackup") / ID)
AUDIT = "n06-seed-audit.json"
AUDIT_SHA = "111a9f25c814948b5e38ad40f0a254e8b0eda97b415456cb6dcaa9be6b8a698d"
RUNNER = "scripts/n06_role_router_games.py"
TRAINER = "scripts/n06_role_router_model.py"
PROMPT = "prompts/prompt207_N06_PUBLIC_ROLE_ROUTER_DEV.md"
TEST = "tests/training/test_n06_role_router_model.py"
SUMMARY = "scripts/n06_role_router_summary.py"
FILES = (
    "scripts/n06_role_router_operator.py",
    RUNNER,
    TRAINER,
    SUMMARY,
    "scripts/n05_role_economy_games.py",
    "scripts/n05_role_economy_policy.py",
    "scripts/n05_role_economy_operator.py",
    "scripts/n05_role_economy_summary.py",
    "scripts/n04_builder_operator.py",
    "scripts/n02_s0m_replication.py",
    PROMPT,
    TEST,
)
FIXED_FILE = "fixed-selection.json"
MODEL = "evidence/n06-role-router-ridge-model.json"
OOF = "evidence/n06-role-router-oof.json"
FIT = "evidence/n06-role-router-fit-receipt.json"
R0A_SHA = "580cbf55fa05022f126656e28758b0445d2e8e1dbf94befac44f0b5ab2a6d349"
CUTOFF = resources.CUTOFF
TABLES = ("T_X", "T_S", "T_1E6", "T_E6", "T_E")
TRIAL_ARMS = ("B", "C", "D")
FIT_SECONDS = 330
QUAL_SECONDS = 420
UNIT_SECONDS = 275

Chunk = tuple[str, int, int]


def chunks() -> list[Chunk]:
    pilots = [(table, 0, 0) for table in TABLES]
    return pilots + [(table, i, min(i + 1, 47)) for i in range(1, 48, 2) for table in TABLES]


def choose_fixed(summary: dict[str, Any]) -> dict[str, Any]:
    screens = summary["screens"]
    d_rank = summary["product_macro"]["arms"]["D"]["mean_rank"]
    d_primary = screens["primary"]["passed"] is True
    d_retained = screens["retention"]["passed"] is True
    effects = {}
    eligible = []
    for arm in TRIAL_ARMS:
        table_points = {}
        for table in ("T_S", "T_X"):
            contrast = summary["by_table"][table]["contrasts"][f"{arm}_minus_A"]
            rank = contrast["rank_improvement"]["point"]
            share = contrast["split_first_difference"]["point"]
            table_points[table] = {"rank_improvement": rank, "split_first_difference": share}
        effects[arm] = table_points
        if all(
            row["rank_improvement"] >= -0.10 and row["split_first_difference"] >= -0.03
            for row in table_points.values()
        ):
            eligible.append(arm)
    if d_primary and d_retained and d_rank <= 2:
        fixed, reason = "D", "N05_D_PASSED_ALL"
    elif eligible:
        fixed = max(eligible, key=lambda arm: effects[arm]["T_X"]["rank_improvement"])
        reason = "N05_FALLBACK_POINT_SCREEN"
    else:
        fixed, reason = "D", "N05_D_CONTROL_ONLY"
    return {
        "fixed_arm": fixed,
        "selection_reason": reason,
        "eligible_fallback_arms": eligible,
        "registered_tie_order": list(TRIAL_ARMS),
        "point_screens": effects,
        "D_primary_passed": d_primary,
        "D_retention_passed": d_retained,
        "D_product_mean_rank": d_rank,
    }


def select_reference(commit: str) -> dict[str, Any]:
    summary, summary_sha = mirrored.verified_copy_pair(
        upstream.ROOTS, "evidence/n05-role-economy-summary.json"
    )
    exit_row, exit_sha = mirrored.verified_copy_pair(upstream.ROOTS, "evidence/native-exit.json")
    if (
        summary.get("protocol") != upstream.PROTOCOL
        or summary.get("games") != 3072
        or summary.get("paired_scenes") != 768
        or summary.get("table_seed_blocks") != 192
        or summary.get("selected_base") != "s0M"
        or exit_row.get("source_commit") != summary.get("source_commit")
        or exit_row.get("successful_production_chunks") != 100
        or exit_row.get("status") != "PASS"
        or exit_row.get("survivors")
        or exit_row.get("unknown")
    ):
        raise ValueError("N06 requires the full mirrored N05 s0M experiment after native exit")
    return {
        "status": "PASS",
        "protocol": PROTOCOL,
        "source_commit": commit,
        "n05_source_commit": summary["source_commit"],
        "n05_summary_sha256": summary_sha,
        "n05_exit_sha256": exit_sha,
        "s0m_checkpoint_sha256": upstream.S0M_SHA,
        "r0a_checkpoint_sha256": R0A_SHA,
        **choose_fixed(summary),
    }


def freeze(commit: str) -> dict[str, Any]:
    git = resources.git
    if git("rev-parse", "HEAD") != commit or git("branch", "--show-current") != (
        "codex/final-f21-m-product-screen"
    ):
        raise ValueError("N06 requires the exact current commit on the development branch")
    for name in FILES:
        git("cat-file", "-e", f"{commit}:{name}")
    if git("status", "--porcelain", "--", "scripts", "src", "experiment_ops", PROMPT, TEST):
        raise ValueError("N06 execution scope differs from the local commit")
    for root in (resources.SHARED, *(path / "evidence" for path in ROOTS)):
        checked(root / AUDIT, AUDIT_SHA)
    fixed = select_reference(commit)
    fixed_file = STUDY / FIXED_FILE
    publish(fixed_file, fixed)
    for root in ROOTS:
        copy_verified(fixed_file, root / "evidence" / FIXED_FILE)
    record = {
        "study": ID,
        "protocol": PROTOCOL,
        "source_commit": commit,
        "sources": {name: sha(ROOT / name) for name in FILES},
        "fixed_selection_sha256": sha(fixed_file),
        "fixed_arm": fixed["fixed_arm"],
        "seed_audit_sha256": AUDIT_SHA,
        "n05_input_sha256": {
            "summary": fixed["n05_summary_sha256"],
            "exit": fixed["n05_exit_sha256"],
        },
        "roots": [str(root) for root in ROOTS],
        "compute_end": CUTOFF,
        "hard_end": datetime.fromisoformat("2026-12-02T08:00:00+08:00").timestamp(),
        "budget": {"games": 3840, "scenes": 960, "blocks": 240, "chunks": len(chunks())},
        "chunk_plan": chunks(),
        "startup_base_gib": 9,
        "per_prospective_worker_gib": 1,
        "runtime_floor_gib": 6,
        "maximum_workers_before_all_first_blocks_and_after": [3, 4],
        "unit_ceiling_seconds": UNIT_SECONDS,
        "qualification_ceiling_seconds": QUAL_SECONDS,
        "storage": {"encoding": "gzip", "mtime": 0, "compresslevel": 2},
    }
    path = STUDY / "execution-manifest.json"
    publish(path, record)
    for root in ROOTS:
        copy_verified(path, root / "evidence" / path.name)
    print("FROZEN", path, sha(path), "FIXED", fixed["fixed_arm"], sha(fixed_file), flush=True)
    return record


def note(message: str) -> None:
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    text = f"{stamp} N06 {message}"
    print(text, flush=True)
    with (resources.SHARED / "handoff.md").open("a", encoding="utf-8") as output:
        output.write(f"\n- {text}\n")


def bounded_work(
    action: str, script: str, args: list[str], seconds: int, manifest: dict[str, Any]
) -> None:
    checked(ROOT / script, manifest["sources"][script])
    paused = False
    while resources.safe_new_workers() == 0:
        if (OPERATOR / "STOP").exists() or time.time() + seconds + 10 >= CUTOFF:
            raise SystemExit(f"N06 {action} did not get a qualified resource slot")
        if not paused:
            note(f"{action} 等待固定 RAM 与 C/D/F 空间保护。")
            paused = True
        time.sleep(15)
    command = [sys.executable, "-X", "utf8", "-B", str(ROOT / script), *args]
    result = run(command, ROOT, OPERATOR / action, CUTOFF, seconds)
    if result["exit_code"] != 0:
        raise ValueError(f"N06 {action} native failure: {result}")
    note(f"{action} 原生关闭记录 {result['directory']}。")


def verify_fit(manifest: dict[str, Any]) -> str:
    fit, _ = mirrored.verified_copy_pair(ROOTS, FIT)
    provenance = fit["provenance"]
    _, model_sha = mirrored.verified_copy_pair(ROOTS, MODEL)
    _, oof_sha = mirrored.verified_copy_pair(ROOTS, OOF)
    expected = manifest["n05_input_sha256"]
    if (
        fit.get("status") != "PASS"
        or fit.get("protocol") != PROTOCOL
        or provenance.get("source_commit") != manifest["source_commit"]
        or provenance.get("n05_summary_sha256") != expected["summary"]
        or provenance.get("n05_exit_sha256") != expected["exit"]
        or fit["artifacts"][Path(MODEL).name] != model_sha
        or fit["artifacts"][Path(OOF).name] != oof_sha
    ):
        raise ValueError("N06 router fit differs from the frozen local source and prior results")
    return model_sha


def run_fit(manifest: dict[str, Any]) -> None:
    with controller_lock(OPERATOR):
        if not all((root / name).is_file() for root in ROOTS for name in (MODEL, OOF, FIT)):
            source = manifest["n05_input_sha256"]
            args = [
                "fit",
                "--source-commit",
                manifest["source_commit"],
                "--n05-summary-sha256",
                source["summary"],
                "--n05-exit-sha256",
                source["exit"],
                "--output-primary",
                str(ROOTS[0] / "evidence"),
                "--output-backup",
                str(ROOTS[1] / "evidence"),
            ]
            bounded_work("fit", TRAINER, args, FIT_SECONDS, manifest)
        note(f"冻结三输出 Ridge 系数 SHA256={verify_fit(manifest)}。")


def qualified(manifest: dict[str, Any], model_sha: str) -> str:
    receipt, digest = mirrored.verified_copy_pair(ROOTS, "evidence/qualification.json")
    if (
        receipt.get("status") != "PASS"
        or receipt.get("protocol") != PROTOCOL
        or receipt.get("source_commit") != manifest["source_commit"]
        or receipt.get("fixed_selection_sha256") != manifest["fixed_selection_sha256"]
        or receipt.get("model_sha256") != model_sha
    ):
        raise ValueError("N06 qualification must match sources, fixed reference and router model")
    return digest


def run_qualification(manifest: dict[str, Any]) -> None:
    with controller_lock(OPERATOR):
        model_sha = verify_fit(manifest)
        if not all((root / "evidence/qualification.json").is_file() for root in ROOTS):
            bounded_work(
                "qualification",
                RUNNER,
                ["qualify", "--unit-seconds", str(QUAL_SECONDS)],
                QUAL_SECONDS,
                manifest,
            )
        note(f"独立真局资格 SHA256={qualified(manifest, model_sha)}。")


def block_info(table: str, index: int) -> dict[str, Any] | None:
    file = f"dev/{table}/seed{index:02d}.json.gz"
    receipt = f"evidence/blocks/{table}/seed{index:02d}.json"
    if not all((root / name).is_file() for root in ROOTS for name in (file, receipt)):
        return None
    binding, _ = mirrored.verified_copy_pair(ROOTS, receipt)
    raw = b""
    for root in ROOTS:
        packed = checked(root / file, binding["compressed_sha256"])
        raw = gzip.decompress(packed.read_bytes())
        if hashlib.sha256(raw).hexdigest() != binding["decompressed_sha256"]:
            raise ValueError(f"N06 original JSON bytes differ from receipt: {packed}")
    return json.loads(raw)


def complete(item: Chunk, manifest: dict[str, Any], model_sha: str) -> bool:
    table, first, last = item
    for index in range(first, last + 1):
        row = block_info(table, index)
        if row is None:
            return False
        if (
            row.get("protocol") != PROTOCOL
            or row.get("source_commit") != manifest["source_commit"]
            or row.get("fixed_selection_sha256") != manifest["fixed_selection_sha256"]
            or row.get("model_sha256") != model_sha
        ):
            raise ValueError(f"N06 found an incompatible previous block at {table}/{index}")
    return True


def worker_limit(manifest: dict[str, Any], model_sha: str) -> int:
    if not all(complete((table, 0, 0), manifest, model_sha) for table in TABLES):
        return 3
    pilots = [block_info(table, 0) for table in TABLES]
    peak = max(row["resources"]["maximum"]["tree_rss"] for row in pilots if row is not None)
    return 4 if peak + resources.WRAPPER_BYTES <= resources.RESERVE_GIB * resources.GIB else 3


def dispatch(item: Chunk, manifest: dict[str, Any]) -> dict[str, Any]:
    table, start, end = item
    runner = checked(ROOT / RUNNER, manifest["sources"][RUNNER])
    command = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        str(runner),
        "play-block",
        "--table",
        table,
        "--seed-index",
        str(start),
        "--last-index",
        str(end),
        "--unit-seconds",
        str(UNIT_SECONDS),
    ]
    scope = OPERATOR / "units" / f"{table}-{start:02d}-{end:02d}"
    return run(command, ROOT, scope, CUTOFF, UNIT_SECONDS)


def supervise(manifest: dict[str, Any]) -> None:
    model_sha = verify_fit(manifest)
    qualified(manifest, model_sha)
    stopped = OPERATOR / "STOP"
    active: dict[Future[dict[str, Any]], Chunk] = {}
    passed = 0
    failures = []
    with controller_lock(OPERATOR), ThreadPoolExecutor(max_workers=4) as pool:
        pending = deque(item for item in chunks() if not complete(item, manifest, model_sha))
        skipped = len(chunks()) - len(pending)
        note(f"正式开始，待派 {len(pending)}，已有完整单元 {skipped}。")
        limit = 3
        while active or (
            pending and not stopped.exists() and time.time() + UNIT_SECONDS + 10 < CUTOFF
        ):
            if limit != 4:
                limit = worker_limit(manifest, model_sha)
                if limit == 4:
                    note("五桌首块及包装余量均已核验，按现有资源门槛可最多四并行。")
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
                    if result["exit_code"] != 0 or not complete(item, manifest, model_sha):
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
        raise SystemExit("N06 has unfinished units; inspect native closures before resuming")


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
