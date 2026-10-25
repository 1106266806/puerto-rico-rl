"""Preserve retained evidence and diagnose whether an entry-only migration is possible."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import time
from pathlib import Path
from typing import Any

from f55_night_preparation.contract import ADMISSION_END, COMPUTE_END, DEADLINE

ROOT = Path(__file__).resolve().parents[1]
OLD = Path("C:/Users/Lenovo/.codex/worktrees/f55s-lease-recovery") / ROOT.name
RUN = Path("runs/ppo_baseline/stage_f55s_lease_recovery")
ENG = Path("runs/engineering_validation/stage_f55s_lease_recovery")
OUTPUT = ROOT / "runs/engineering_validation/stage_f55s_night_preparation"
SOURCE_SHA = "B71537237E7343BD6B68897B5C7415C1853494F82E6C19B13BE0E1F5533F3836"
BINDING_SHA = "654176848C98286016FECEA356C5361865E8AF1FBC77F680CEC2F0C51F4B31F1"
RETAINED = {
    str(
        RUN / "validation_v1.json"
    ): "AA72B1558C746FC0641ACD6378F164CE5AC28564FECCAF387ABB9F3A39B4A659",
    str(
        RUN / "bank_result.json"
    ): "FC410A58681B3E290293668278B7D2D7C7E0E1C8FF2A15831DF690EDDAD23845",
    str(
        RUN / "bank/bank_manifest.json"
    ): "AEC0EEEBB36E21CAC148C0DA3CD9ACB67BA2C92E5388EEC9172A6DE9089DCADD",
    str(
        RUN / "pilot_result.json"
    ): "8CBF1188F02643500C168A61380BF1C2B70DA465B39C0C5F172115CCDA29B20A",
    str(
        ENG / "development/body_execution01/result.json"
    ): "7D315B2797C16F3D56E58E43C9615F4B7EE11149D96148B7DD63C62A81C77A4F",
}


def sha(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            value.update(block)
    return value.hexdigest().upper()


def read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_bytes()))


def once(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)


def verify_retained() -> dict[str, Any]:
    manifest_path = OLD / RUN / "source_manifest.json"
    binding_path = OLD / ENG / "source_binding_manifest.json"
    if sha(manifest_path) != SOURCE_SHA or sha(binding_path) != BINDING_SHA:
        raise ValueError("original core authority differs")
    manifest = read(manifest_path)
    checked = {}
    for name, expected in RETAINED.items():
        path = OLD / name
        if sha(path) != expected:
            raise ValueError("retained actual qualification changed: " + name)
        checked[Path(name).as_posix()] = expected
    if len(manifest["files"]) != 733:
        raise ValueError("frozen dependency inventory differs")
    for name, expected in manifest["files"].items():
        if sha(OLD / name) != expected or sha(ROOT / name) != expected:
            raise ValueError("original or candidate core dependency changed: " + name)
    q1 = read(OLD / RUN / "validation_v1.json")
    pilot = read(OLD / RUN / "pilot_result.json")
    bank = read(OLD / RUN / "bank_result.json")
    if (
        q1["status"] != "PASS"
        or len(q1["results"]) != 12
        or (q1["coverage"]["executed_count"], q1["coverage"]["evidence_count"]) != (1820, 5460)
        or (pilot["samples"], pilot["updates"]) != (196608, 96)
        or (bank["games"], bank["tasks"]) != (512, 128)
    ):
        raise ValueError("retained complete counts differ")
    for index, expected in bank["transaction_sha256"].items():
        if sha(OLD / RUN / "bank/transactions" / f"{int(index):05d}.json") != expected:
            raise ValueError("retained bank transaction changed")
    for value in pilot["endpoints"].values():
        if sha(Path(value["path"])) != value["sha256"]:
            raise ValueError("retained pilot endpoint changed")
    return {
        "status": "PASS_RETAINED_ONLY",
        "sha256": checked,
        "core_dependencies": 733,
        "bank_transactions": 128,
        "pilot_endpoints": 6,
        "source_manifest_sha256": SOURCE_SHA,
        "binding_sha256": BINDING_SHA,
        "new_entry_qualified_by_old_tests": False,
    }


def compatibility() -> dict[str, Any]:
    """Use actual frozen source and artifacts; do not bypass their root/source gates."""
    frozen = read(OLD / RUN / "source_manifest.json")
    binding = read(OLD / ENG / "source_binding_manifest.json")
    source = (OLD / "scripts/f55_protocol.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    function = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "verify_source"
    )
    validator = ast.get_source_segment(source, function)
    from scripts.f55_protocol import source_files

    actual = set(source_files())
    added = sorted(actual - frozen["files"].keys())
    missing = sorted(frozen["files"].keys() - actual)
    binding_name = (ENG / "source_binding_manifest.json").as_posix()
    if frozen["artifacts"].get(binding_name) != BINDING_SHA:
        raise ValueError("official binding not protected by frozen manifest")
    blocks: list[dict[str, Any]] = []
    if added or missing:
        blocks.append(
            {
                "code": "FROZEN_COMPLETE_SOURCE_SET_DIFFERS",
                "added": added,
                "missing": missing,
                "validator_sha256": sha(OLD / "scripts/f55_protocol.py"),
                "validator_body": validator,
            }
        )
    if Path(binding["current_root"]).resolve() != ROOT.resolve():
        blocks.append(
            {
                "code": "FROZEN_OFFICIAL_BINDING_POINTS_AT_OLD_WORKTREE",
                "original_current_root": binding["current_root"],
                "new_root": str(ROOT),
                "binding_is_frozen_artifact": True,
                "changing_binding_changes_core_manifest_and_retained_Q1_source_identity": True,
            }
        )
    old_cal = OLD / RUN / "cal_task_manifest.json"
    if old_cal.exists():
        blocks.append(
            {
                "code": "OLD_CAL_EXCLUSIVE_TASK_MANIFEST_ALREADY_EXISTS",
                "path": str(old_cal),
                "sha256": sha(old_cal),
                "overwriting_or_relabeling_failed_CAL_forbidden": True,
            }
        )
    return {
        "status": "BLOCKED_ENTRY_ONLY_MIGRATION" if blocks else "PASS_COMPATIBILITY_ONLY",
        "blockers": blocks,
        "core_dependencies_unchanged": True,
        "requires_new_source_artifact_identity_and_qualification_decision": bool(blocks),
        "scientific_launch_authorized": False,
        "cal_dispatch_allowed": False,
        "no_validator_or_frozen_source_patched": True,
    }


def preserve() -> dict[str, Any]:
    retained = verify_retained()
    original = OLD / ENG / "registration_repair01/original_evidence_index.json"
    index = read(original)
    for name, record in index["files"].items():
        if sha(OLD / name) != record["sha256"] or sha(OLD / record["copy"]) != record["sha256"]:
            raise ValueError("original failure authority changed: " + name)
    # Preserve the exact previously archived originals, including failed-source bytes.
    raw_root = OLD / ENG / "registration_repair01/original_raw"
    raw = {}
    destination = OUTPUT / "original_raw"
    destination.mkdir(parents=True, exist_ok=False)
    for path in sorted(raw_root.iterdir()):
        if path.is_file():
            data = path.read_bytes()
            target = destination / path.name
            with target.open("xb") as stream:
                stream.write(data)
            if sha(target) != sha(path):
                raise ValueError("original raw copy differs")
            raw[str(path)] = {"copy": str(target.relative_to(ROOT)), "sha256": sha(path)}
    value = {
        "at": time.time(),
        "retained": retained,
        "compatibility": compatibility(),
        "original_index_sha256": sha(original),
        "original_index": index,
        "raw_originals": raw,
        "scientific_status": "NOT_ASSESSED",
        "formal_training_started": False,
        "cal_started": False,
        "admission_end": ADMISSION_END,
        "compute_end": COMPUTE_END,
        "hard_deadline": DEADLINE,
    }
    once(OUTPUT / "preparation_audit.json", value)
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preserve", "status", "train", "cal"))
    args = parser.parse_args()
    if args.mode in {"train", "cal"}:
        parser.exit(2, "Scientific dispatch disabled: preparation and compatibility gates only.\n")
    value = preserve() if args.mode == "preserve" else read(OUTPUT / "preparation_audit.json")
    print(
        json.dumps(
            {
                "retained": value["retained"]["status"],
                "compatibility": value["compatibility"]["status"],
                "formal_training_started": False,
                "cal_started": False,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
