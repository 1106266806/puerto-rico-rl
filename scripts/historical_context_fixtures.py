"""Discover and authenticate every historical context fixture before qualification."""

from __future__ import annotations

import ast
import hashlib
import importlib
import os
from pathlib import Path
from typing import Any

from scripts.f51_context import ENGINEERING, RUN_ROOT, WORKSPACE, read
from scripts.f51_protocol import publish, sha

ORIGINS = {
    "f42_context": "f42-offline-retention-audit",
    "f43_context": "f43-fresh-seed-retention-replication",
    "f44_context": "f44-fresh-seed-retention-restart",
    "f45_context": "f45-audit-repair-ck-pairing",
    "f46_context": "f46-bidirectional-role-swap",
    "f47_context": "f47-f46-repair-and-reaudit",
    "f48_context": "f48-session-path-repair",
    "f49_context": "f49-fault-isolation-qualification",
    "f50_context": "f50-seed-binding-repair-and-reaudit",
}
ROOT_FILES = (
    "implementation_window.json",
    "source_manifest.json",
    "input_manifest.json",
    "seed_manifest.json",
    "original_checkout_guard.json",
)
ENGINEERING_FILES = (
    "engineering_seed_scope/seed_manifest.json",
    "engineering_eval_scope/seed_manifest.json",
    "quota_policy_override.json",
    "qualification_test_map.json",
)


def discover(workspace: Path = WORKSPACE) -> list[str]:
    names = []
    for path in sorted((workspace / "scripts").glob("*_context.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        if any(isinstance(n, ast.ClassDef) and n.name == "ExecutionContext" for n in tree.body):
            if path.stem not in {
                "f51_context",
                "f52_context",
                "f53_context",
                "f54_context",
                "f55_context",
                "f55_original_context",
                "f55_recovery_context",
            }:
                names.append(path.stem)
    if set(names) != set(ORIGINS):
        raise ValueError(
            f"historical context registry coverage: expected={sorted(ORIGINS)} actual={names}"
        )
    return names


def copy_authenticated(source: Path, target: Path, expected: str) -> str:
    """Read-only original bytes, exclusive new copy, fsync and hash readback."""
    if not target.resolve().is_relative_to(WORKSPACE.resolve()):
        raise ValueError("historical fixture destination outside new tree")
    payload = source.read_bytes()
    digest = hashlib.sha256(payload).hexdigest().upper()
    if digest != expected:
        raise ValueError(f"fixture.origin.{source}: expected={expected} actual={digest} error=SHA")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    actual = sha(target)
    if actual != digest:
        raise ValueError(f"fixture.copy.{target}: expected={digest} actual={actual} error=SHA")
    return digest


def prepare_registry() -> dict[str, Any]:
    inventory = read(RUN_ROOT / "protected_inventory.json")["files"]
    files = {}
    contexts = {}
    for name in discover():
        module = importlib.import_module("scripts." + name)
        filename = module.__file__
        if (
            not isinstance(filename, str)
            or Path(filename).resolve() != (WORKSPACE / "scripts" / (name + ".py")).resolve()
        ):
            raise ValueError(f"context.{name}: implementation not in new tree")
        origin = Path("C:/Users/Lenovo/.codex/worktrees") / ORIGINS[name] / WORKSPACE.name
        run_relative = module.RUN_ROOT.relative_to(WORKSPACE)
        engineering_relative = module.ENGINEERING.relative_to(WORKSPACE)
        requested = [(run_relative / item, item in ROOT_FILES[:2]) for item in ROOT_FILES]
        requested += [(engineering_relative / item, False) for item in ENGINEERING_FILES]
        for relative, required in requested:
            source, target = origin / relative, WORKSPACE / relative
            if not source.is_file():
                if required:
                    raise FileNotFoundError(f"required historical dependency missing: {source}")
                continue
            record = inventory.get(str(source))
            if not record:
                raise ValueError(f"unregistered historical dependency: {source}")
            digest = copy_authenticated(source, target, record["sha256"])
            files[relative.as_posix()] = dict(
                origin=str(source),
                sha256=digest,
                context=name,
                purpose="READ_ONLY_HISTORICAL_FIXTURE_NOT_EXECUTION",
            )
        window = read(WORKSPACE / run_relative / "implementation_window.json")
        if window.get("protocol") != module.PROTOCOL or window.get("run_scope") != module.SCOPE:
            raise ValueError(f"context.{name}: original window protocol/scope differs")
        contexts[name] = dict(
            run_root=run_relative.as_posix(),
            engineering_root=engineering_relative.as_posix(),
            origin=str(origin),
            module_sha256=sha(WORKSPACE / "scripts" / (name + ".py")),
            protocol=module.PROTOCOL,
            scope=module.SCOPE,
        )
    value = dict(
        status="AUTHENTICATED_HISTORICAL_FIXTURES",
        contexts=contexts,
        files=files,
        inventory_sha256=sha(RUN_ROOT / "protected_inventory.json"),
    )
    prepare_authorities(value)
    publish(ENGINEERING / "historical_context_registry.json", value)
    return value


def qualification_engineering() -> Path:
    if os.getenv("VALIDATION_SEED_PROTOCOL") in {
        "stage_f55_role_state_replay_v1",
        "stage_f55_role_state_replay_v2",
        "stage_f55_role_state_replay_v3",
    }:
        from scripts.f55_context import ENGINEERING as qualified

        return qualified
    """Select the explicit current qualification input; never rebind old globals."""
    if os.getenv("VALIDATION_SEED_PROTOCOL") == "stage_f54_existing_data_reaudit_v1":
        from scripts.f54_context import ENGINEERING as qualified

        return qualified
    if os.getenv("VALIDATION_SEED_PROTOCOL") == "stage_f53_ready_barrier_execution_preflight_v1":
        from scripts.f52_historical_contexts import qualification_engineering as selected

        return selected()
    if os.getenv("VALIDATION_SEED_PROTOCOL") == "stage_f52_spawn_provenance_repair_and_reaudit_v1":
        from validation.source_provenance import current

        from scripts.f52_context import ENGINEERING as qualified

        if Path(current().manifest["current_root"]).resolve() != WORKSPACE.resolve():
            raise ValueError("qualification source workspace differs")
        return qualified
    return ENGINEERING


def verify_registry(value: dict[str, Any]) -> None:
    if os.getenv("VALIDATION_SEED_PROTOCOL") in {
        "stage_f55_role_state_replay_v1",
        "stage_f55_role_state_replay_v2",
        "stage_f55_role_state_replay_v3",
    }:
        from scripts.f55_historical_contexts import verify_registry as selected

        selected(value)
        return
    if os.getenv("VALIDATION_SEED_PROTOCOL") == "stage_f54_existing_data_reaudit_v1":
        from scripts.f54_historical_contexts import verify_registry as selected

        selected(value)
        return
    if qualification_engineering() != ENGINEERING:
        from scripts.f52_historical_contexts import verify_registry as qualified_verify

        qualified_verify(value)
        return
    if set(value["contexts"]) != set(discover()):
        raise ValueError("historical registry context coverage changed")
    if value["inventory_sha256"] != sha(RUN_ROOT / "protected_inventory.json"):
        raise ValueError("historical fixture original baseline differs")
    for name, record in value["contexts"].items():
        if sha(WORKSPACE / "scripts" / (name + ".py")) != record["module_sha256"]:
            raise ValueError(f"historical context implementation differs: {name}")
    expected_files = set()
    for name, record in value["contexts"].items():
        origin = Path("C:/Users/Lenovo/.codex/worktrees") / ORIGINS[name] / WORKSPACE.name
        requested = [
            (Path(record["run_root"]) / item, item in ROOT_FILES[:2]) for item in ROOT_FILES
        ]
        requested += [
            (Path(record["engineering_root"]) / item, False) for item in ENGINEERING_FILES
        ]
        for relative, required in requested:
            source = origin / relative
            if required and not source.is_file():
                raise FileNotFoundError(f"required historical dependency missing: {source}")
            if source.is_file():
                expected_files.add(relative.as_posix())
    if set(value["files"]) != expected_files:
        raise ValueError("historical registry file dependency coverage differs")
    verify_authorities()
    for relative, item in value["files"].items():
        path = WORKSPACE / relative
        if not path.resolve().is_relative_to(WORKSPACE.resolve()):
            raise ValueError("historical fixture path escaped new tree")
        for actual in (path, Path(item["origin"])):
            digest = sha(actual)
            if digest != item["sha256"]:
                raise ValueError(
                    f"fixture.{relative}: expected={item['sha256']} actual={digest} error=SHA"
                )


def preflight_registry(*, record: bool = False) -> dict[str, Any]:
    if os.getenv("VALIDATION_SEED_PROTOCOL") in {
        "stage_f55_role_state_replay_v1",
        "stage_f55_role_state_replay_v2",
        "stage_f55_role_state_replay_v3",
    }:
        if record:
            raise ValueError("legacy cannot publish current qualification")
        from scripts.f55_historical_contexts import preflight_registry as selected

        value = selected()
        return {
            **value,
            "contexts": {name: value["contexts"][name] for name in ORIGINS},
            "qualification_protocol": os.environ["VALIDATION_SEED_PROTOCOL"],
        }
    if os.getenv("VALIDATION_SEED_PROTOCOL") == "stage_f54_existing_data_reaudit_v1":
        if record:
            raise ValueError("legacy cannot publish current qualification")
        from scripts.f54_historical_contexts import preflight_registry as selected

        value = selected()
        return {
            **value,
            "contexts": {name: value["contexts"][name] for name in ORIGINS},
            "qualification_protocol": "stage_f54_existing_data_reaudit_v1",
        }
    if qualification_engineering() != ENGINEERING:
        if record:
            raise ValueError("legacy registry cannot publish a new qualification identity")
        from scripts.f52_historical_contexts import preflight_registry as qualified_preflight

        result = qualified_preflight()
        return {
            **result,
            "contexts": {name: result["contexts"][name] for name in ORIGINS},
            "qualification_protocol": result.get(
                "qualification_protocol", "stage_f52_spawn_provenance_repair_and_reaudit_v1"
            ),
            "legacy_contract_scope": sorted(ORIGINS),
        }
    value = read(ENGINEERING / "historical_context_registry.json")
    verify_registry(value)
    checked = {}
    for name in discover():
        module = importlib.import_module("scripts." + name)
        context = module.ExecutionContext()
        context.validate()
        digest = getattr(context, "source_hash", None)
        if digest is not None and digest != sha(context.run_root / "source_manifest.json"):
            raise ValueError(f"context.{name}: source property identity differs")
        checked[name] = dict(
            status="PASS",
            original_deadline=context.deadline,
            source_hash=digest,
            original_window_sha256=sha(context.run_root / "implementation_window.json"),
        )
    result = dict(
        status="PASS",
        contexts=checked,
        files=len(value["files"]),
        registry_sha256=sha(ENGINEERING / "historical_context_registry.json"),
        old_deadlines_unchanged=True,
    )
    if record:
        publish(ENGINEERING / "historical_context_preflight.json", result)
    return result


def exact_authority(source: Path, target: Path, expected: str) -> dict[str, Any]:
    """Preserve authority bytes; only Git newline normalization may be corrected."""
    payload = source.read_bytes()
    if hashlib.sha256(payload).hexdigest().upper() != expected:
        raise ValueError("authority original SHA differs")
    if not target.resolve().is_relative_to(WORKSPACE.resolve()):
        raise ValueError("authority destination outside new tree")
    before = target.read_bytes() if target.exists() else None
    if before is not None and before != payload:
        if before.replace(b"\r\n", b"\n") != payload.replace(b"\r\n", b"\n"):
            raise ValueError("authority content differs beyond Git newlines; preserve current work")
        saved = (
            ENGINEERING / "authority_checkout_bytes" / (hashlib.sha256(before).hexdigest() + ".bin")
        )
        saved.parent.mkdir(parents=True, exist_ok=True)
        if not saved.exists():
            with saved.open("xb") as stream:
                stream.write(before)
                stream.flush()
                os.fsync(stream.fileno())
    if before != payload:
        temporary = target.with_name(target.name + ".f51-authority." + str(os.getpid()) + ".tmp")
        target.parent.mkdir(parents=True, exist_ok=True)
        with temporary.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if sha(temporary) != expected:
            raise ValueError("authority readback SHA differs")
        os.replace(temporary, target)
    if sha(target) != expected:
        raise ValueError("authority final SHA differs")
    return dict(
        origin=str(source),
        sha256=expected,
        newline_only_recovery=before is not None and before != payload,
    )


def prepare_authorities(registry: dict[str, Any]) -> dict[str, Any]:
    inventory = read(RUN_ROOT / "protected_inventory.json")["files"]
    files = {}
    for relative, item in registry["files"].items():
        if not relative.endswith("quota_policy_override.json"):
            continue
        policy = read(WORKSPACE / relative)
        authority = Path(policy["authorization_prompt"])
        if authority.is_absolute() or ".." in authority.parts:
            raise ValueError("invalid historical authority reference")
        origin = (
            Path("C:/Users/Lenovo/.codex/worktrees") / ORIGINS[item["context"]] / WORKSPACE.name
        )
        source = origin / authority
        expected = policy["authorization_prompt_sha256"]
        if inventory.get(str(source), {}).get("sha256") != expected:
            raise ValueError("authority not authenticated by inherited history")
        from scripts.f51_native import capture_command
        from scripts.f51_protocol import env

        code, blob, error = capture_command(
            ["git", "show", "6559ee1fdc2f6253697567259fe8844598ad27bf:" + authority.as_posix()],
            30,
            env(),
        )
        if code or blob.replace(b"\r\n", b"\n") != source.read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError(f"historical authority Git blob differs: {error!r}")
        files[authority.as_posix()] = exact_authority(source, WORKSPACE / authority, expected)
    result = dict(status="AUTHENTICATED_AUTHORITY_REFERENCES", files=files)
    publish(ENGINEERING / "historical_authority_registry.json", result)
    return result


def verify_authorities() -> None:
    value = read(ENGINEERING / "historical_authority_registry.json")
    for relative, item in value["files"].items():
        for path in (WORKSPACE / relative, Path(item["origin"])):
            if sha(path) != item["sha256"]:
                raise ValueError(f"historical authority SHA differs: {path}")
