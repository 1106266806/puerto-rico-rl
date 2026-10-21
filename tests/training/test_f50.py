"""F50 explicit binding, legacy compatibility and full qualification contracts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from tests.training.validation_seeds import BINDING_KEYS, F50_PROTOCOL, resolve_replay_seed


def binding(tmp_path: Path, stage: str = "V1") -> tuple[Path, dict[str, str]]:
    path = tmp_path / "binding.json"
    path.write_text(
        json.dumps(
            dict(
                protocol=F50_PROTOCOL,
                namespaces={stage + "_REPLAY": dict(base=10, stride=3, count=2)},
            )
        ),
        encoding="utf-8",
    )
    return path, dict(
        VALIDATION_SEED_MANIFEST=str(path),
        VALIDATION_SEED_MANIFEST_SHA256=hashlib.sha256(path.read_bytes()).hexdigest().upper(),
        VALIDATION_SEED_PROTOCOL=F50_PROTOCOL,
        VALIDATION_SEED_STAGE=stage,
        VALIDATION_REPLAY_NAMESPACE=stage + "_REPLAY",
        F50_VALIDATION_STAGE=stage,
    )


@pytest.mark.parametrize("stage", ["TARGETED", "V1", "V2"])
def test_explicit_binding_and_registered_offset(tmp_path: Path, stage: str) -> None:
    _, environment = binding(tmp_path, stage)
    assert resolve_replay_seed(environment) == 10
    assert resolve_replay_seed(environment, 1) == 13
    with pytest.raises(ValueError, match="outside"):
        resolve_replay_seed(environment, 2)


@pytest.mark.parametrize(
    "key", [*BINDING_KEYS, "VALIDATION_SEED_MANIFEST", "VALIDATION_SEED_MANIFEST_SHA256"]
)
def test_partial_binding_never_falls_back(tmp_path: Path, key: str) -> None:
    _, environment = binding(tmp_path)
    del environment[key]
    with pytest.raises(ValueError, match="incomplete"):
        resolve_replay_seed(environment)


@pytest.mark.parametrize(
    "key,value",
    [
        ("VALIDATION_SEED_PROTOCOL", "old"),
        ("VALIDATION_SEED_STAGE", "E1"),
        ("VALIDATION_REPLAY_NAMESPACE", "G1_REPLAY"),
        ("F42_VALIDATION_STAGE", "G1"),
        ("F50_VALIDATION_STAGE", "V2"),
        ("VALIDATION_SEED_MANIFEST_SHA256", "0" * 64),
    ],
)
def test_conflicts_and_wrong_sha_rejected(tmp_path: Path, key: str, value: str) -> None:
    _, environment = binding(tmp_path)
    environment[key] = value
    with pytest.raises(ValueError):
        resolve_replay_seed(environment)


@pytest.mark.parametrize(
    "field,value",
    [
        ("base", True),
        ("base", -1),
        ("base", 2**32),
        ("count", 0),
        ("stride", 0),
        ("count", True),
        ("stride", 2**32),
    ],
)
def test_invalid_progression_rejected(tmp_path: Path, field: str, value: Any) -> None:
    path, environment = binding(tmp_path)
    data = json.loads(path.read_text())
    data["namespaces"]["V1_REPLAY"][field] = value
    path.write_text(json.dumps(data))
    environment["VALIDATION_SEED_MANIFEST_SHA256"] = (
        hashlib.sha256(path.read_bytes()).hexdigest().upper()
    )
    with pytest.raises(ValueError):
        resolve_replay_seed(environment)


@pytest.mark.parametrize("mode", ["protocol", "missing"])
def test_manifest_identity_and_required_key(tmp_path: Path, mode: str) -> None:
    path, environment = binding(tmp_path)
    data = json.loads(path.read_text())
    if mode == "protocol":
        data["protocol"] = "old"
    else:
        data["namespaces"] = {}
    path.write_text(json.dumps(data))
    environment["VALIDATION_SEED_MANIFEST_SHA256"] = (
        hashlib.sha256(path.read_bytes()).hexdigest().upper()
    )
    with pytest.raises(ValueError):
        resolve_replay_seed(environment)


@pytest.mark.parametrize("stage", ["G1", "G5", "TARGETED"])
def test_legacy_path_preserved(tmp_path: Path, stage: str) -> None:
    path = tmp_path / "legacy.json"
    path.write_text(json.dumps({"namespaces": {stage + "_REPLAY": {"base": 41}}}))
    environment = dict(
        VALIDATION_SEED_MANIFEST=str(path),
        VALIDATION_SEED_MANIFEST_SHA256=hashlib.sha256(path.read_bytes()).hexdigest().upper(),
        F42_VALIDATION_STAGE=stage,
    )
    assert resolve_replay_seed(environment) == 41
    environment["F50_CONTEXT"] = "active"
    with pytest.raises(ValueError, match="requires explicit"):
        resolve_replay_seed(environment)


def test_same_payload_is_checked_and_parsed(tmp_path: Path, monkeypatch: Any) -> None:
    path, environment = binding(tmp_path)
    original = Path.read_bytes
    reads = []

    def once(self: Path) -> bytes:
        data = original(self)
        if self == path:
            reads.append(self)
            self.write_text("{}")
        return data

    monkeypatch.setattr(Path, "read_bytes", once)
    assert resolve_replay_seed(environment) == 10
    assert reads == [path]


@pytest.mark.parametrize("offset", [-1, True, 1.5])
def test_invalid_offset_rejected(tmp_path: Path, offset: Any) -> None:
    _, environment = binding(tmp_path)
    with pytest.raises(ValueError):
        resolve_replay_seed(environment, offset)


def test_models_are_phase_bound() -> None:
    from scripts.f50_protocol import require_agent

    require_agent("gpt-6-astra", "high", "repair")
    require_agent("gpt-6.1-sol", "xhigh", "execution")
    with pytest.raises(ValueError):
        require_agent("gpt-6-astra", "high", "execution")
    with pytest.raises(ValueError):
        require_agent("gpt-6.1-sol", "xhigh", "repair")


def test_budget_is_once_and_keeps_reserves() -> None:
    from scripts.f50_context import R1_END
    from scripts.f50_protocol import formal_budget

    budget = formal_budget(R1_END, 6701)
    assert budget["required_seconds"] == 32400
    assert budget["fits"]
    assert not formal_budget(R1_END + 1, 6701)["fits"]
    with pytest.raises(ValueError):
        formal_budget(R1_END, float("nan"))


def test_production_contract_environment_and_required_consumers() -> None:
    from scripts.f50_context import ENGINEERING
    from scripts.f50_validation import preflight_seeds, qualification_environment

    for stage in ("V1", "V2", "TARGETED"):
        result = preflight_seeds(stage)
        assert result["status"] == "PASS"
        assert any(r["offset"] == 1 for r in result["consumers"])
        environment = qualification_environment(stage, ENGINEERING / "unused.jsonl", 123)
        assert environment["VALIDATION_REPLAY_NAMESPACE"] == stage + "_REPLAY"
        assert "F42_VALIDATION_STAGE" not in environment


def test_fifty_uses_full_two_gates_without_scientific_dispatch() -> None:
    from scripts.f50_run import qualification_commands

    for stage in ("V1", "V2"):
        commands = qualification_commands(stage)
        assert len(commands) == 12
        assert "tests.training.f41_restart_evidence" in commands[0]
        assert "tests.training.f50_collection" in commands[0]
    with pytest.raises(ValueError):
        qualification_commands("E1")


@pytest.mark.parametrize(
    "corruption", ["sha", "missing", "duplicate", "seat", "seed", "model", "boolean"]
)
def test_original_transaction_rejects_corruption(tmp_path: Any, corruption: str) -> None:
    import copy
    import json

    from scripts.f50_context import INPUT_ROOT
    from scripts.f50_data import tasks, transaction
    from scripts.f50_protocol import sha

    spec = tasks("CAL")[0]
    relative = Path("evaluation/CAL") / spec["model_id"] / spec["table_id"] / "seed_0000"
    directory = tmp_path / relative
    directory.mkdir(parents=True)
    shard = copy.deepcopy(
        json.loads((INPUT_ROOT / relative / "shard.json").read_text(encoding="utf-8"))
    )
    receipt = json.loads((INPUT_ROOT / relative / "commit.json").read_text(encoding="utf-8"))
    if corruption == "duplicate":
        shard["rows"][1] = copy.deepcopy(shard["rows"][0])
    elif corruption == "seat":
        shard["rows"][0]["players"][0]["seat"] = 1
    elif corruption == "seed":
        shard["spec"]["seed"] += 1
    elif corruption == "model":
        shard["spec"]["model_binding"]["role_source"]["checkpoint_sha256"] = "0" * 64
    elif corruption == "boolean":
        shard["rows"][0]["players"][0]["first_place"] = 1
    (directory / "shard.json").write_text(json.dumps(shard), encoding="utf-8")
    receipt["sha256"] = "0" * 64 if corruption == "sha" else sha(directory / "shard.json")
    (directory / "commit.json").write_text(json.dumps(receipt), encoding="utf-8")
    if corruption == "missing":
        (directory / "shard.json").unlink()
    with pytest.raises((ValueError, FileNotFoundError)):
        transaction(tmp_path, spec)


def test_full_synthetic_statistics_independent_paths(tmp_path: Path) -> None:
    import numpy as np
    from scripts.f46_statistics import compare
    from scripts.f50_context import TABLES
    from scripts.f50_independent import recompute
    from scripts.f50_statistics import calculate

    rng = np.random.default_rng(46046)
    draws = tmp_path / "draws.npz"
    np.savez(
        draws,
        seeds_64=rng.integers(0, 64, (10000, 64)),
        seeds_32=rng.integers(0, 32, (10000, 32)),
        repeats=rng.integers(0, 3, (10000, 3)),
    )
    matrices = {}
    for table in TABLES:
        n = 64 if table == "X01" else 32
        ranks = (np.arange(10 * n * 4).reshape(10, n, 4) % 4 + 1).astype(np.int64)
        matrices[table] = dict(
            rank=ranks,
            first=(ranks == 1).astype(np.int64),
            tied_last=(ranks == 4).astype(np.int64),
            native_fourth=(ranks == 4).astype(np.int64),
        )
    result = calculate(matrices, draws)
    proof = compare(result, recompute(matrices, draws))
    assert proof["max_absolute_error"] <= 1e-12
    assert result["primary"]["rescue"]["exact_point"]["numerator"] == 0
    assert result["primary"]["damage"]["exact_sign"] == 0


@pytest.mark.parametrize("version", ["F50", "F49"])
def test_archived_worker_output_context_is_explicit(monkeypatch: Any, version: str) -> None:
    from scripts.f50_context import WORKSPACE
    from tests.training.f27_legacy_web_compat import permitted_archive_test_output

    for name in ("F52", "F51", "F50", "F49", "F48", "F47"):
        monkeypatch.delenv(name + "_TEST_OUTPUT_ROOT", raising=False)
    expected = WORKSPACE / "runs" / (version.lower() + "t")
    monkeypatch.setenv(version + "_TEST_OUTPUT_ROOT", str(expected))
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "f50_archive_output_contract")
    assert permitted_archive_test_output(expected / "worker", WORKSPACE)
    assert not permitted_archive_test_output(WORKSPACE / "runs/other", WORKSPACE)
    monkeypatch.setenv(version + "_TEST_OUTPUT_ROOT", str(WORKSPACE / "runs/other"))
    assert not permitted_archive_test_output(expected / "worker", WORKSPACE)
    monkeypatch.setenv(version + "_TEST_OUTPUT_ROOT", str(expected))
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    assert not permitted_archive_test_output(expected / "worker", WORKSPACE)


@pytest.mark.parametrize("used", [0, 42, 50, 52, 100])
def test_quota_override_accepts_known_usage_only(used: int) -> None:
    from scripts.f50_quota import admission_policy, validate_api_evidence

    assert admission_policy()["weekly_used_percent_cap"] is None
    evidence = {
        "ordinaryUsageAllowed": True,
        "weekly": {"windowDurationMins": 10080, "usedPercent": used, "resetsAt": 1793082816},
    }
    validate_api_evidence(dict(weekly_used_percent=used, api_evidence=evidence))


@pytest.mark.parametrize(
    "mode", ["unknown", "disallowed", "missing_permission", "conflict", "reset", "boolean"]
)
def test_quota_override_does_not_bypass_account_or_evidence(mode: str) -> None:
    from scripts.f50_quota import validate_api_evidence

    evidence: dict[str, Any] = {
        "ordinaryUsageAllowed": True,
        "weekly": {"windowDurationMins": 10080, "usedPercent": 52, "resetsAt": 1793082816},
    }
    observed: Any = 52
    if mode == "unknown":
        observed = None
    elif mode == "boolean":
        observed = True
    elif mode == "disallowed":
        evidence["ordinaryUsageAllowed"] = False
    elif mode == "missing_permission":
        del evidence["ordinaryUsageAllowed"]
    elif mode == "conflict":
        evidence["other"] = {"windowDurationMins": 10080, "usedPercent": 1, "resetsAt": 1793082816}
    else:
        del evidence["weekly"]["resetsAt"]
    with pytest.raises(ValueError):
        validate_api_evidence(dict(weekly_used_percent=observed, api_evidence=evidence))
