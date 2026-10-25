"""Explicit independent migration authority; old qualifications are never rewritten."""

from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from scripts.f55_context import ENGINEERING, RUN_ROOT, WORKSPACE, read
from scripts.f55_protocol import artifact_files, publish, runtime_identity, sha, source_files

MIGRATION = "F55S_INDEPENDENT_MIGRATION01"
OLD = Path("C:/Users/Lenovo/.codex/worktrees/f55s-lease-recovery") / WORKSPACE.name
OLD_RUN = OLD / "runs/ppo_baseline/stage_f55s_lease_recovery"
OLD_ENG = OLD / "runs/engineering_validation/stage_f55s_lease_recovery"
EVIDENCE = WORKSPACE / "runs/engineering_validation/stage_f55s_independent_migration"
CORE_SHA = "B71537237E7343BD6B68897B5C7415C1853494F82E6C19B13BE0E1F5533F3836"
BINDING_SHA = "654176848C98286016FECEA356C5361865E8AF1FBC77F680CEC2F0C51F4B31F1"
PATCHED = {"scripts/f55_protocol.py", "scripts/f55_training.py", "scripts/f55_replay.py"}
RETAINED = {
    "validation_v1.json": "AA72B1558C746FC0641ACD6378F164CE5AC28564FECCAF387ABB9F3A39B4A659",
    "bank_result.json": "FC410A58681B3E290293668278B7D2D7C7E0E1C8FF2A15831DF690EDDAD23845",
    "bank/bank_manifest.json": "AEC0EEEBB36E21CAC148C0DA3CD9ACB67BA2C92E5388EEC9172A6DE9089DCADD",
    "pilot_result.json": "8CBF1188F02643500C168A61380BF1C2B70DA465B39C0C5F172115CCDA29B20A",
}
EXTRA_ARTIFACTS = (
    "original_source_manifest.json",
    "original_binding_manifest.json",
    "qualification_inheritance.json",
    "initialization.json",
    "rehearsal_window.json",
    "rehearsal_budget_inheritance.json",
)
FUNCTIONS = {
    "scripts/f55_protocol.py": {"verify_source"},
    "scripts/f55_training.py": {"verify_preflight", "build_runtime"},
    "scripts/f55_replay.py": {"load"},
}


def enabled() -> bool:
    path = RUN_ROOT / "source_manifest.json"
    return path.exists() and read(path).get("migration_protocol") == MIGRATION


def complete_inventory() -> list[str]:
    names = set(source_files())
    names.add("f55_migration_bootstrap.py")
    for folder in ("f55_continuation", "f55_registration_repair", "f55_night_preparation"):
        names.update(
            p.relative_to(WORKSPACE).as_posix() for p in (WORKSPACE / folder).rglob("*.py")
        )
    names.update(
        (
            "docs/stage-f55s-independent-source-migration.md",
            "prompts/109_STAGE_F55S_INDEPENDENT_SOURCE_MIGRATION_PROMPT.md",
        )
    )
    return sorted(names)


def stripped_algorithm(path: Path, removed: set[str]) -> str:
    class Gates(ast.NodeTransformer):
        def visit_FunctionDef(self, node: ast.FunctionDef) -> Any:
            if node.name in removed:
                return None
            return self.generic_visit(node)

    return ast.dump(Gates().visit(ast.parse(path.read_bytes())), include_attributes=False)


def verify_original() -> dict[str, Any]:
    if (
        sha(OLD_RUN / "source_manifest.json") != CORE_SHA
        or sha(OLD_ENG / "source_binding_manifest.json") != BINDING_SHA
    ):
        raise ValueError("original migration authority changed")
    original = read(OLD_RUN / "source_manifest.json")
    if len(original["files"]) != 733 or len(original["artifacts"]) != 148:
        raise ValueError("original complete inventory differs")
    for name, expected in original["files"].items():
        if sha(OLD / name) != expected:
            raise ValueError("old source changed: " + name)
        if name in PATCHED:
            if stripped_algorithm(OLD / name, FUNCTIONS[name]) != stripped_algorithm(
                WORKSPACE / name, FUNCTIONS[name]
            ):
                raise ValueError("migration changed non-gate scientific algorithm: " + name)
        elif sha(WORKSPACE / name) != expected:
            raise ValueError("unapproved original computation change: " + name)
    old_tree = ast.parse((OLD / "scripts/f55_training.py").read_bytes())
    new_tree = ast.parse((WORKSPACE / "scripts/f55_training.py").read_bytes())
    base_build = next(
        n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == "build_runtime"
    )
    new_build = next(
        n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == "build_runtime"
    )
    expected_tail = ast.parse(
        "from scripts.f55_migration import enabled\n"
        "if enabled():\n"
        "    from scripts.f55_migration_rehearsal import verify_restored_runtime\n"
        "    verify_restored_runtime(runtime)\n"
        "return runtime\n"
    ).body
    if ast.dump(ast.Module(body=new_build.body[-3:], type_ignores=[])) != ast.dump(
        ast.Module(body=expected_tail, type_ignores=[])
    ):
        raise ValueError("migration loader gate extension differs")
    new_build.body = new_build.body[:-3]
    assignment = new_build.body[-1]
    if not isinstance(assignment, ast.Assign) or ast.unparse(assignment.targets[0]) != "runtime":
        raise ValueError("migration loader result differs")
    new_build.body[-1] = ast.Return(value=assignment.value)
    if ast.dump(base_build) != ast.dump(new_build):
        raise ValueError("migration changed real PPO loader algorithm")
    for name, expected in original["artifacts"].items():
        if sha(OLD / name) != expected:
            raise ValueError("original artifact changed: " + name)
    return dict(original)


def retained() -> dict[str, Any]:
    original = verify_original()
    for name, expected in RETAINED.items():
        if sha(OLD_RUN / name) != expected or sha(RUN_ROOT / name) != expected:
            raise ValueError("retained qualification changed: " + name)
    first = read(OLD_RUN / "validation_v1.json")
    body = OLD_ENG / "development/body_execution01/result.json"
    if sha(body) != "7D315B2797C16F3D56E58E43C9615F4B7EE11149D96148B7DD63C62A81C77A4F":
        raise ValueError("retained body changed")
    if (
        first["status"] != "PASS"
        or len(first["results"]) != 12
        or (first["coverage"]["executed_count"], first["coverage"]["evidence_count"])
        != (1820, 5460)
        or first["source_manifest_sha256"] != CORE_SHA
    ):
        raise ValueError("inherited Q1 incomplete or foreign")
    bank = read(OLD_RUN / "bank_result.json")
    pilot = read(OLD_RUN / "pilot_result.json")
    if (bank["games"], bank["tasks"], pilot["samples"], pilot["updates"]) != (512, 128, 196608, 96):
        raise ValueError("inherited sample totals differ")
    for number, expected in bank["transaction_sha256"].items():
        path = Path("bank/transactions") / f"{int(number):05d}.json"
        if sha(OLD_RUN / path) != expected or sha(RUN_ROOT / path) != expected:
            raise ValueError("retained bank transaction changed")
    for value in pilot["endpoints"].values():
        if sha(Path(value["path"])) != value["sha256"]:
            raise ValueError("retained pilot checkpoint changed")
    manifest = read(OLD_RUN / "bank/bank_manifest.json")
    for row in manifest["records"]:
        relative = Path("bank") / row["relative_path"]
        if sha(OLD_RUN / relative) != row["sha256"] or sha(RUN_ROOT / relative) != row["sha256"]:
            raise ValueError("retained role-bank arrays changed")
    index = read(OLD_ENG / "registration_repair01/original_evidence_index.json")
    for name, row in index["files"].items():
        if sha(OLD / name) != row["sha256"] or sha(OLD / row["copy"]) != row["sha256"]:
            raise ValueError("original failure evidence changed")
    return {
        "status": "VERIFIED_INHERITED_QUALIFICATION_ONLY",
        "migration_protocol": MIGRATION,
        "old_core_sha256": CORE_SHA,
        "old_binding_sha256": BINDING_SHA,
        "retained": RETAINED,
        "body_tests": 1820,
        "body_events": 5460,
        "q1_tests": 1820,
        "q1_events": 5460,
        "bank_games": 512,
        "bank_transactions": 128,
        "pilot_samples": 196608,
        "pilot_updates": 96,
        "original_files": len(original["files"]),
        "original_artifacts": len(original["artifacts"]),
        "patched_gates": sorted(PATCHED),
        "new_entry_qualified_by_old_Q1": False,
        "scientific_semantics_changed": False,
        "old_cal_committed_transactions": 0,
        "old_failed_cal_manifest_sha256": sha(OLD_RUN / "cal_task_manifest.json"),
    }


def verify_inheritance() -> None:
    saved = read(EVIDENCE / "qualification_inheritance.json")
    actual = retained()
    if saved != actual:
        raise ValueError("qualification inheritance receipt differs")


def verify_migrated_source(value: dict[str, Any], digest: str) -> dict[str, Any]:
    if (
        value.get("migration_protocol") != MIGRATION
        or value.get("original_source_sha256") != CORE_SHA
    ):
        raise ValueError("unknown migration identity")
    if value["runtime"] != runtime_identity():
        raise ValueError("migration runtime differs")
    if set(value["files"]) != set(complete_inventory()):
        raise ValueError("migration complete execution source set changed")
    for name, expected in value["files"].items():
        if sha(WORKSPACE / name) != expected:
            raise ValueError("migration execution source changed: " + name)
    expected_artifacts = set(artifact_files()) | {
        (EVIDENCE / name).relative_to(WORKSPACE).as_posix() for name in EXTRA_ARTIFACTS
    }
    if set(value["artifacts"]) != expected_artifacts:
        raise ValueError("migration complete artifact set changed")
    for name, expected in value["artifacts"].items():
        if sha(WORKSPACE / name) != expected:
            raise ValueError("migration execution artifact changed: " + name)
    verify_inheritance()
    from validation.source_provenance import read_manifest

    binding = ENGINEERING / "source_binding_manifest.json"
    routed = read_manifest(binding, sha(binding), verify_files=True)
    if (
        Path(routed["current_root"]).resolve() != WORKSPACE.resolve()
        or Path(routed["native_registration_root"]).resolve()
        != (ENGINEERING / "source_bootstrap/native").resolve()
    ):
        raise ValueError("migration source router absolute root differs")
    if routed != derive_binding(read(EVIDENCE / "original_binding_manifest.json")):
        raise ValueError("migration source selection no longer matches original authority")
    old_current = str(OLD.resolve()).lower()
    for row in routed["modules"].values():
        if "path" in row and str(Path(row["path"]).resolve()).lower().startswith(old_current):
            raise ValueError("old worktree execution route refused")
    return dict(value)


def bank_source_allowed(source: str, manifest: Path) -> bool:
    if source != CORE_SHA or manifest.resolve() != (RUN_ROOT / "bank/bank_manifest.json").resolve():
        return False
    verify_inheritance()
    return sha(manifest) == RETAINED["bank/bank_manifest.json"]


def derive_binding(original: dict[str, Any]) -> dict[str, Any]:
    value = copy.deepcopy(original)

    def relocate(text: str) -> str:
        path = Path(text)
        if path.resolve().is_relative_to(OLD.resolve()):
            return str(WORKSPACE / path.resolve().relative_to(OLD.resolve()))
        return text

    value["current_root"] = str(WORKSPACE)
    value["native_registration_root"] = str(ENGINEERING / "source_bootstrap/native")
    value["allowed_source_roots"] = [relocate(p) for p in original["allowed_source_roots"]]
    value["bootstrap_runtime"]["path"] = relocate(value["bootstrap_runtime"]["path"])
    value["bootstrap_runtime"]["sha256"] = sha(Path(value["bootstrap_runtime"]["path"]))
    sources = {}
    for row in value["modules"].values():
        if "path" in row:
            original_path = Path(row["path"])
            if row["authority"] == "ARCHIVE_READ_ONLY" and sha(original_path) != row["sha256"]:
                archive = Path(original["allowed_source_roots"][1])
                relative = original_path.resolve().relative_to(archive.resolve())
                selected = WORKSPACE / relative
                frozen = read(EVIDENCE / "original_source_manifest.json")["files"]
                if (
                    relative.as_posix() not in frozen
                    or sha(selected) != frozen[relative.as_posix()]
                ):
                    raise ValueError("archive drift has no authenticated frozen local source")
                raw = selected.read_bytes()
                lf = raw.replace(b"\r\n", b"\n")
                variants = (raw, lf, lf.replace(b"\n", b"\r\n"))
                if row["sha256"] not in {
                    hashlib.sha256(data).hexdigest().upper() for data in variants
                }:
                    raise ValueError("archive/local algorithm equivalence not proven")
                row["original_archive_path"] = str(original_path)
                row["original_archive_sha256"] = row["sha256"]
                row["authority"] = "MIGRATED_AUTHENTICATED_FROZEN_SOURCE"
                row["path"] = str(selected)
            else:
                row["path"] = relocate(row["path"])
            row["sha256"] = sha(Path(row["path"]))
            sources[row["path"]] = {"sha256": row["sha256"], "authority": row["authority"]}
        else:
            row["locations"] = [relocate(p) for p in row["locations"]]
    for folder, prefix in (
        ("scripts", "scripts"),
        ("tests", "tests"),
        ("validation", "validation"),
    ):
        for path in (WORKSPACE / folder).rglob("*.py"):
            relative = path.relative_to(WORKSPACE / folder).with_suffix("")
            parts = list(relative.parts)
            package = parts[-1] == "__init__"
            if package:
                parts.pop()
            name = ".".join([prefix, *parts])
            if name in value["modules"]:
                continue
            value["modules"][name] = {
                "path": str(path),
                "sha256": sha(path),
                "package": package,
                "authority": "CURRENT_WORKTREE",
            }
            sources[str(path)] = {"sha256": sha(path), "authority": "CURRENT_WORKTREE"}
    value["source_files"] = sources
    value["migration"] = {"id": MIGRATION, "original_binding_sha256": BINDING_SHA}
    return value


def prepare() -> dict[str, Any]:
    if (RUN_ROOT / "cal_task_manifest.json").exists():
        raise ValueError("new migration CAL namespace must be empty")
    verify_original()
    inheritance = retained()
    publish(EVIDENCE / "qualification_inheritance.json", inheritance)
    binding = derive_binding(read(EVIDENCE / "original_binding_manifest.json"))
    # Replace only this independent candidate's copy; old authorities stay immutable.
    target = ENGINEERING / "source_binding_manifest.json"
    if sha(target) != BINDING_SHA:
        raise ValueError("migration binding already prepared")
    target.unlink()
    publish(target, binding)
    files = complete_inventory()
    artifacts = sorted(
        set(artifact_files())
        | {(EVIDENCE / name).relative_to(WORKSPACE).as_posix() for name in EXTRA_ARTIFACTS}
    )
    value = {
        "protocol": "stage_f55_role_state_replay_v3",
        "run_scope": "ROLE_STATE_REPLAY_RETENTION_TRAINING",
        "migration_protocol": MIGRATION,
        "original_source_sha256": CORE_SHA,
        "files": {name: sha(WORKSPACE / name) for name in files},
        "artifacts": {name: sha(WORKSPACE / name) for name in artifacts},
        "runtime": runtime_identity(),
    }
    publish(RUN_ROOT / "source_manifest.json", value)
    verify_migrated_source(value, sha(RUN_ROOT / "source_manifest.json"))
    return {
        "status": "MIGRATION_ENGINEERING_CANDIDATE_ONLY",
        "source_manifest_sha256": sha(RUN_ROOT / "source_manifest.json"),
        "binding_sha256": sha(target),
        "files": len(files),
        "artifacts": len(artifacts),
        "formal_training_started": False,
        "cal_started": False,
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "verify", "formal"))
    args = parser.parse_args()
    if args.mode == "formal":
        parser.exit(2, "Formal dispatch is not authorized by this migration preparation.\n")
    if args.mode == "prepare":
        result = prepare()
    else:
        from scripts.f55_protocol import verify_source

        result = verify_source()
        result = {"status": "VERIFIED_MIGRATED_SOURCE", "files": len(result["files"])}
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
