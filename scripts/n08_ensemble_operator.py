"""Qualify and dispatch N08 without advancing the N06 or N07 execution revisions."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import time
from collections import defaultdict, deque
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
import n06_role_router_operator as n06  # noqa: E402
import n07_policy_operator as n07  # noqa: E402

PROTOCOL = "pr-final-20261202-policy-ensemble-n8"
STUDY = resources.SHARED / "n08"
OPERATOR = STUDY / "operator"
ID = "FINAL_PROJECT_20261214_N08_POLICY_ENSEMBLE"
ROOTS = (Path("D:/PuertoRicoArtifacts") / ID, Path("F:/puertorico/PuertoRicoArtifactBackup") / ID)
RUNNER = "scripts/n08_ensemble_games.py"
PROMPT = "prompts/prompt209_N08_FROZEN_POLICY_ENSEMBLE_DEV.md"
TEST = "tests/training/test_n08_ensemble_policy.py"
FILES = (
    "scripts/n08_ensemble_operator.py",
    RUNNER,
    "scripts/n08_ensemble_policy.py",
    "scripts/n08_ensemble_summary.py",
    "scripts/n08_incumbent.py",
    "scripts/n03_builder_once.py",
    "scripts/n06_role_router_games.py",
    "scripts/n07_policy_games.py",
    PROMPT,
    TEST,
)
MODEL_SHA = {
    "s0M": "f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639",
    "s1M": "7f386ef58341033cbbcd2a08719cb7d22334092ba8d84ddb253a986f5b4ad3d5",
    "s2M": "69ea691e43e0da612f0c3cd603b4343fc0649ac97b96c978b93becc7dc5f9e4c",
}
CONFIG_SHA = "a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437"
AUDIT = "n08-seed-audit.json"
AUDIT_SHA = "e44d4d7fd569eb98078651b1ef297333c36c1e39029bc772cd4fa95e973501a8"
TABLES = ("T_X", "T_S", "T_E6", "T_E")
CORE_SUMMARY = "evidence/n08-ensemble-core-summary.json"
NATIVE_EXIT = "evidence/native-exit.json"
CUTOFF = resources.CUTOFF
QUAL_SECONDS = 420
UNIT_SECONDS = 280
Chunk = tuple[str, int, int]


def paired_publish(filename: str, value: dict[str, Any]) -> str:
    shared = STUDY / filename
    publish(shared, value)
    for root in ROOTS:
        copy_verified(shared, root / "evidence" / filename)
    return sha(shared)


def chunks() -> list[Chunk]:
    firsts = [(table, 0, 0) for table in TABLES]
    return firsts + [(table, i, min(i + 1, 47)) for i in range(1, 48, 2) for table in TABLES]


def freeze(commit: str) -> dict[str, Any]:
    git = resources.git
    if git("rev-parse", "HEAD") != commit or git("branch", "--show-current") != (
        "codex/final-n08-policy-ensemble"
    ):
        raise ValueError("N08 requires the exact isolated development commit")
    for name in FILES:
        git("cat-file", "-e", f"{commit}:{name}")
    if git("status", "--porcelain", "--", "scripts", "src", "experiment_ops", PROMPT, TEST):
        raise ValueError("N08 execution files differ from the commitment")
    for root in (resources.SHARED, *(path / "evidence" for path in ROOTS)):
        checked(root / AUDIT, AUDIT_SHA)
    record = {
        "schema": 1,
        "status": "PASS",
        "protocol": PROTOCOL,
        "study": ID,
        "source_commit": commit,
        "sources": {name: sha(ROOT / name) for name in FILES},
        "roots": [str(root) for root in ROOTS],
        "seed_audit_sha256": AUDIT_SHA,
        "checkpoint_sha256": MODEL_SHA,
        "checkpoint_order": list(MODEL_SHA),
        "config_sha256": CONFIG_SHA,
        "n06_exit_required_for_production": True,
        "compute_end": CUTOFF,
        "hard_end": datetime.fromisoformat("2026-12-02T08:00:00+08:00").timestamp(),
        "engine": "basic-4p-v2",
        "action_schema": 3,
        "observation_schema": 2,
        "inference": "cpu-fp32-member-logits-stable-legal-fp64-equal-probability-mean",
        "budget": {
            "core_games": 2304,
            "core_triplets": 768,
            "core_blocks": 192,
            "supplement_games_if_required": 768,
            "chunks": len(chunks()),
        },
        "chunk_plan": chunks(),
        "storage": {"encoding": "gzip", "mtime": 0, "compresslevel": 2},
        "unit_ceiling_seconds": UNIT_SECONDS,
        "qualification_ceiling_seconds": QUAL_SECONDS,
        "n07_priority": {"extra_available_gib": 2, "max_concurrent_n08_workers": 1},
    }
    fingerprint = paired_publish("execution-manifest.json", record)
    print("FROZEN", STUDY / "execution-manifest.json", fingerprint, flush=True)
    return record


def note(message: str) -> None:
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    text = f"{stamp} N08 {message}"
    print(text, flush=True)
    with (resources.SHARED / "handoff.md").open("a", encoding="utf-8") as stream:
        stream.write(f"\n- {text}\n")


def n07_active() -> bool:
    return not all((root / NATIVE_EXIT).is_file() for root in n07.ROOTS)


def n06_closed() -> bool:
    return all((root / NATIVE_EXIT).is_file() for root in n06.ROOTS)


def can_start(seconds: int = UNIT_SECONDS) -> bool:
    return not (OPERATOR / "STOP").exists() and time.time() + seconds + 10 < CUTOFF


def slots(active: int, peak: int) -> int:
    extra = (2 if n07_active() else 0) + (1 if not n06_closed() else 0)
    maximum = 1 if extra else 3
    if not extra and 0 < peak <= resources.GIB - resources.WRAPPER_BYTES:
        maximum = 4
    return max(0, min(maximum - active, resources.safe_new_workers() - extra))


def run_unit(
    action: str, args: list[str], scope: Path, seconds: int, manifest: dict[str, Any]
) -> dict[str, Any]:
    code = checked(ROOT / RUNNER, manifest["sources"][RUNNER])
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


def qualified(manifest: dict[str, Any]) -> str:
    q, fingerprint = mirrored.verified_copy_pair(ROOTS, "evidence/qualification.json")
    if (
        q.get("status") != "PASS"
        or q.get("protocol") != PROTOCOL
        or q.get("source_commit") != manifest["source_commit"]
        or q.get("execution_manifest_sha256") != sha(STUDY / "execution-manifest.json")
        or q.get("checkpoint_sha256") != MODEL_SHA
    ):
        raise ValueError("N08 engineering receipt differs from source or three weights")
    return fingerprint


def qualify(manifest: dict[str, Any]) -> None:
    with controller_lock(OPERATOR):
        if not all((root / "evidence/qualification.json").is_file() for root in ROOTS):
            paused = False
            while slots(0, 0) == 0:
                if not can_start(QUAL_SECONDS):
                    raise SystemExit("N08 qualification reached the protected compute cutoff")
                if not paused:
                    note("工程资格等待保护余量，N06 与 N07 在途工作继续。")
                    paused = True
                time.sleep(15)
            result = run_unit("qualify", [], Path("qualification"), QUAL_SECONDS, manifest)
            if result["exit_code"] != 0:
                raise ValueError(
                    f"N08 native qualification exited without a PASS receipt: {result}"
                )
            note(f"工程资格原生已关闭 {result['directory']}。")
        note(f"真实工程资格双盘 SHA256={qualified(manifest)}。")


def production_admission(manifest: dict[str, Any]) -> str:
    witness, upstream_sha = mirrored.verified_copy_pair(n06.ROOTS, NATIVE_EXIT)
    upstream, upstream_manifest_sha = mirrored.verified_copy_pair(
        n06.ROOTS, "evidence/execution-manifest.json"
    )
    if (
        witness.get("status") != "PASS"
        or witness.get("survivors")
        or witness.get("unknown")
        or upstream.get("protocol") != n06.PROTOCOL
        or witness.get("source_commit") != upstream.get("source_commit")
    ):
        raise ValueError("N08 formal games require the independent N06 native exit")
    return paired_publish(
        "production-admission.json",
        {
            "schema": 1,
            "status": "PASS",
            "protocol": PROTOCOL,
            "source_commit": manifest["source_commit"],
            "execution_manifest_sha256": sha(STUDY / "execution-manifest.json"),
            "n06_exit_sha256": upstream_sha,
            "n06_source_commit": witness["source_commit"],
            "n06_execution_manifest_sha256": upstream_manifest_sha,
        },
    )


def verify_block(domain: str, table: str, index: int, manifest: dict[str, Any]) -> int | None:
    stem = f"{domain}/{table}/seed{index:02d}"
    raw_path = f"{stem}.json.gz"
    receipt_path = f"evidence/blocks/{stem}.json"
    if not all((root / name).is_file() for root in ROOTS for name in (raw_path, receipt_path)):
        return None
    receipt, _ = mirrored.verified_copy_pair(ROOTS, receipt_path)
    raw = b""
    for root in ROOTS:
        packed = checked(root / raw_path, receipt["compressed_sha256"])
        raw = gzip.decompress(packed.read_bytes())
        if hashlib.sha256(raw).hexdigest() != receipt["decompressed_sha256"]:
            raise ValueError(f"N08 original bytes differ: {packed}")
    block = json.loads(raw)
    if (
        block.get("source_commit") != manifest["source_commit"]
        or block.get("protocol") != PROTOCOL
        or block.get("table") != table
        or block.get("seed_index") != index
    ):
        raise ValueError(f"N08 block identity differs: {stem}")
    return block["resources"]["maximum"]["tree_rss"]


def dispatch(domain: str, item: Chunk, manifest: dict[str, Any]) -> dict[str, Any]:
    table, first, last = item
    action = "play-block" if domain == "dev" else "supplement-block"
    args = ["--table", table, "--seed-index", str(first), "--last-index", str(last)]
    scope = Path(f"{domain}-units") / f"{table}-{first:02d}-{last:02d}"
    return run_unit(action, args, scope, UNIT_SECONDS, manifest)


def chunk_peak(domain: str, item: Chunk, manifest: dict[str, Any]) -> int | None:
    table, first, last = item
    peaks = [verify_block(domain, table, index, manifest) for index in range(first, last + 1)]
    return None if None in peaks else max(peak for peak in peaks if peak is not None)


def supervise(domain: str, manifest: dict[str, Any]) -> None:
    pending = deque(item for item in chunks() if chunk_peak(domain, item, manifest) is None)
    active: dict[Future[dict[str, Any]], Chunk] = {}
    attempts: dict[Chunk, int] = defaultdict(int)
    failures = []
    peak = 0
    note(f"{domain} 已完成 {len(chunks()) - len(pending)} 个原生分组，待派 {len(pending)}。")
    with ThreadPoolExecutor(max_workers=4) as pool:
        while active or (pending and can_start()):
            if can_start():
                count = min(len(pending), slots(len(active), peak))
                if count:
                    batch = [pending.popleft() for _ in range(count)]
                    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                    publish(
                        OPERATOR / f"{domain}-dispatch" / f"{stamp}.json",
                        {
                            "units": batch,
                            "already_active": len(active),
                            "N07_active": n07_active(),
                            "available_bytes": psutil.virtual_memory().available,
                        },
                    )
                    for item in batch:
                        attempts[item] += 1
                        active[pool.submit(dispatch, domain, item, manifest)] = item
            if not active:
                time.sleep(15)
                continue
            done, _ = wait(active, timeout=15, return_when=FIRST_COMPLETED)
            for future in done:
                item = active.pop(future)
                try:
                    result = future.result()
                    if result["exit_code"] != 0:
                        raise ValueError(str(result))
                    measured = chunk_peak(domain, item, manifest)
                    if measured is None:
                        raise ValueError("unit lacks verified paired payload and integrity receipt")
                    peak = max(peak, measured)
                    note(f"{domain} {item} 双盘完成，原生关闭 {result['directory']}。")
                except Exception as error:
                    note(f"{domain} {item} 有界退出 {error!r}。")
                    if attempts[item] < 2 and can_start():
                        pending.append(item)
                    else:
                        failures.append({"unit": item, "error": repr(error)})
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    publish(
        OPERATOR / f"{domain}-result-{stamp}.json",
        {"pending": list(pending), "failed": failures, "peak_worker_tree_rss": peak},
    )
    if failures or pending:
        raise SystemExit("N08 persists verified complete blocks and exact remaining identities")


def run_core(manifest: dict[str, Any]) -> None:
    qualified(manifest)
    with controller_lock(OPERATOR):
        paused = False
        while not n06_closed():
            if not can_start():
                raise SystemExit("N08 core waits for closed N06; compute cutoff reached")
            if not paused:
                note("等 N06 双盘原生退出凭证，再派核心新局。")
                paused = True
            time.sleep(15)
        note(f"生产准入双盘 SHA256={production_admission(manifest)}。")
        supervise("dev", manifest)


def run_supplement(manifest: dict[str, Any]) -> None:
    from n08_incumbent import load_incumbent

    qualified(manifest)
    with controller_lock(OPERATOR):
        core, fingerprint = mirrored.verified_copy_pair(ROOTS, CORE_SUMMARY)
        if core.get("selection", {}).get("core_candidate") not in ("Y", "V"):
            note("核心门槛没有候选，H 无需补局。")
            return
        h = load_incumbent(
            core_roots=ROOTS,
            core_summary_relative=CORE_SUMMARY,
            core_summary_sha256=fingerprint,
        )
        binding = h.binding()
        digest = paired_publish("incumbent-selection.json", binding)
        note(f"现行政策身份 {binding['selected_incumbent']} SHA256={digest}。")
        if binding["supplement_plan"]["games"] == 0:
            note("原 s0M 为现行，核心已有直接对照。")
            return
        if binding["supplement_plan"]["games"] != 768:
            raise ValueError("N08 supplement budget must be exactly 768")
        supervise("supplement", manifest)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("freeze", "qualify", "supervise", "supplement"))
    cli.add_argument("--source-commit", required=True)
    args = cli.parse_args()
    manifest = freeze(args.source_commit)
    if args.action == "qualify":
        qualify(manifest)
    elif args.action == "supervise":
        run_core(manifest)
    elif args.action == "supplement":
        run_supplement(manifest)


if __name__ == "__main__":
    main()
