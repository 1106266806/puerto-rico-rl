"""Test the release gate and local starter without dispatching games or HTTP."""

from pathlib import Path

import pytest
from scripts import assemble_qualified_playable as pack
from scripts import check_qualified_playable_http as http_check
from scripts import run_qualified_playable as launch


def inventory(
    domain: str, count: int, prefix: str, tables: tuple[str, ...] = pack.TABLES
) -> list[dict[str, object]]:
    return [
        {
            "table": table,
            "seed_index": index,
            "seed": int(pack.fingerprint(f"{prefix}/{index}".encode())[:15], 16),
            "file": f"{domain}/{table}/seed{index:02d}.json.gz",
        }
        for table in tables
        for index in range(count)
    ]


def test_n07_requires_the_full_native_close_and_actual_selection() -> None:
    result = {
        "arms": ["A", "M", "E0", "E1", "E2"],
        "games": 2560,
        "paired_scenes": 512,
        "table_seed_blocks": 128,
        "seed_blocks": 32,
        "inventory": inventory("dev", 32, f"{pack.N07.protocol}/dev"),
        "selection": {
            "selected_candidate": "M",
            "M_passed_all_required_gates": True,
            "primary": {"passed": True},
            "retention": {"passed": True},
            "product": {"passed": True},
            "baseline_passed": True,
            "incumbent_direct_comparison": None,
        },
    }
    closed = {
        "phase": "all",
        "generations": 24,
        "domain_totals": {
            "train": {"complete_double_blocks": 144, "actual_complete_games": 2880},
            "dev": {"complete_double_blocks": 128, "actual_complete_games": 2560},
        },
    }
    assert pack.validate_n07(result, closed) == 2560
    closed["generations"] -= 1
    with pytest.raises(ValueError, match="every frozen training"):
        pack.validate_n07(result, closed)
    closed["generations"] += 1
    result["selection"]["retention"]["passed"] = False
    with pytest.raises(ValueError, match="every frozen training"):
        pack.validate_n07(result, closed)


def test_n08_requires_final_incumbent_resolution() -> None:
    commit, binding = "a" * 40, "b" * 64
    core = {
        "games": 2304,
        "paired_triplets": 768,
        "table_seed_blocks": 192,
        "protocol": pack.N08.protocol,
        "source_commit": commit,
        "selection": {"core_candidate": "Y", "candidates": {"Y": {"passed": True}}},
        "inventory": inventory("dev", 48, pack.N08.protocol),
    }
    final = {
        "core_summary_sha256": binding,
        "source_commit": commit,
        "core_candidate": "Y",
        "selected_candidate": "Y",
        "replacement_passed": True,
        "supplement_games": 0,
        "selected_incumbent": "A",
        "incumbent": "A",
    }
    incumbent = {
        "core_candidate": "Y",
        "core_summary_sha256": binding,
        "selected_incumbent": "A",
        "supplement_plan": {"arm": "A", "games": 0, "status": "reuse_core_a"},
    }
    assert pack.validate_n08("Y", final, core, incumbent) == 2304
    final.update(selected_incumbent="M", incumbent="H")
    incumbent.update(selected_incumbent="M")
    with pytest.raises(ValueError, match="only when it is the frozen incumbent"):
        pack.validate_n08("Y", final, core, incumbent)
    final.update(
        supplement_games=768,
        paired_scenes=768,
        table_seed_blocks=192,
        mixed_positive_lower_95=True,
        candidate_product_no_higher_than_H=True,
    )
    incumbent["supplement_plan"] = {"arm": "H", "games": 768, "status": "registered_matched_h"}
    final["supplement_inventory"] = inventory("supplement", 48, pack.N08.protocol)
    assert pack.validate_n08("Y", final, core, incumbent) == 3072
    final["supplement_inventory"].pop()
    with pytest.raises(ValueError, match="Missing or duplicate"):
        pack.validate_n08("Y", final, core, incumbent)


def test_n09_requires_the_complete_proposal_and_one_frozen_base() -> None:
    bindings = {
        "execution_manifest_sha256": "a" * 64,
        "qualification_sha256": "b" * 64,
        "incumbent_selection_sha256": "c" * 64,
        "source_commit": "d" * 40,
        "selected_incumbent": "M",
    }
    result = {
        **bindings,
        "games": 1536,
        "paired_scenes": 768,
        "table_seed_blocks": 192,
        "seed_blocks": 48,
        "arms": ["A", "P"],
        "inventory": inventory("dev", 48, pack.N09.protocol),
        "selection": {
            "selected_candidate": "P",
            "P_passed_all_required_gates": True,
            **{key: {"passed": True} for key in ("primary", "retention", "product")},
        },
    }
    admission = {**bindings, "status": "PASS", "protocol": pack.N09.protocol}
    incumbent = {
        "status": "PASS",
        "protocol": pack.N09.protocol,
        "selected_incumbent": "M",
        "theta": ["1/2"] * 8,
    }
    closed = {
        "phase": "all",
        "domain_totals": {
            "dev": {"complete_double_blocks": 192, "actual_complete_games": 1536},
        },
    }
    assert pack.validate_n09(result, closed, admission, incumbent) == "M"
    admission["selected_incumbent"] = "Y"
    with pytest.raises(ValueError, match="share one verified frozen base"):
        pack.validate_n09(result, closed, admission, incumbent)
    admission["selected_incumbent"] = "M"
    incumbent["theta"] = None
    with pytest.raises(ValueError, match="share one verified frozen base"):
        pack.validate_n09(result, closed, admission, incumbent)
    incumbent["theta"] = ["1/2"] * 8
    closed["domain_totals"]["dev"]["actual_complete_games"] -= 8
    with pytest.raises(ValueError, match="does not confirm complete dev"):
        pack.validate_n09(result, closed, admission, incumbent)
    closed["domain_totals"]["dev"]["actual_complete_games"] += 8
    result["selection"]["selected_candidate"] = "A"
    with pytest.raises(ValueError, match="N09 P needs every frozen candidate gate"):
        pack.validate_n09(result, closed, admission, incumbent)


def test_n09_inherited_kernel_uses_the_frozen_dependency_hash(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inherited = "scripts/n03_builder_gate.py"
    shared = tmp_path / inherited
    shared.parent.mkdir()
    source = b"pass\n"
    shared.write_bytes(source.replace(b"\n", b"\r\n"))
    study = pack.Study(pack.N09.protocol, pack.N09.artifact, tmp_path, "", (), ())
    monkeypatch.setattr(pack, "git", lambda *args: source)
    digest = pack.fingerprint(source)
    assert pack.n09_policy_source(study, "a" * 40, inherited, {}, {inherited: digest}) == (
        source,
        digest,
    )
    with pytest.raises(ValueError, match="frozen dependency checksum"):
        pack.n09_policy_source(study, "a" * 40, inherited, {}, {inherited: "b" * 64})


def n10_documents() -> tuple[pack.Document, pack.Document, pack.Document]:
    upstream = {
        "source_commit": "b" * 40,
        "summary_sha256": "c" * 64,
        "native_exit_sha256": "d" * 64,
        "execution_manifest_sha256": "e" * 64,
        "dev_plan_sha256": "f" * 64,
        "centers_sha256": pack.N10_CENTERS_SHA,
    }
    summary = {
        "protocol": pack.N10.protocol,
        "source_commit": "a" * 40,
        "arms": ["A", "M"],
        "games": 1536,
        "paired_scenes": 768,
        "seed_blocks": 96,
        "table_seed_blocks": 192,
        "inventory": inventory("dev", 96, pack.N10.protocol, pack.N10_TABLES),
        "s0m_checkpoint_sha256": pack.WEIGHT_SHA["s0M"],
        "frozen_theta": list(pack.N10_THETA),
        "centers_sha256": pack.N10_CENTERS_SHA,
        "n07_source_commit": upstream["source_commit"],
        "n07_summary_sha256": upstream["summary_sha256"],
        "n07_native_exit_sha256": upstream["native_exit_sha256"],
        "production_admission_sha256": "1" * 64,
        "qualification_sha256": "2" * 64,
        "selection": {
            "selected_candidate": "M",
            "M_passed_all_required_gates": True,
            **{key: {"passed": True} for key in ("primary", "retention", "product")},
        },
    }
    execution = {
        "status": "PASS",
        "protocol": pack.N10.protocol,
        "source_commit": summary["source_commit"],
        "checkpoint_sha256": pack.WEIGHT_SHA["s0M"],
        "config_sha256": pack.CONFIG_SHA,
        "frozen_theta": list(pack.N10_THETA),
        "n07": upstream,
    }
    closed = {
        "status": "PASS",
        "phase": "all",
        "source_commit": summary["source_commit"],
        "survivors": [],
        "unknown": [],
        "domain_totals": {"dev": {"complete_double_blocks": 192, "actual_complete_games": 1536}},
    }
    return summary, execution, closed


def test_n10_requires_all_192_new_blocks_own_passing_decision_and_native_exit() -> None:
    summary, _, closed = n10_documents()
    assert pack.validate_n10(summary, closed) == 1536
    summary["inventory"][0]["seed"] += 1
    with pytest.raises(ValueError, match="seed/block identity"):
        pack.validate_n10(summary, closed)
    summary["inventory"][0]["seed"] -= 1
    closed["domain_totals"]["dev"]["complete_double_blocks"] = 191
    with pytest.raises(ValueError, match="complete dev"):
        pack.validate_n10(summary, closed)
    closed["domain_totals"]["dev"]["complete_double_blocks"] = 192
    closed["survivors"] = [{"pid": 42}]
    with pytest.raises(ValueError, match="surviving workers"):
        pack.validate_n10(summary, closed)
    closed["survivors"] = []
    summary["selection"]["retention"]["passed"] = False
    with pytest.raises(ValueError, match="independent DEV qualification"):
        pack.validate_n10(summary, closed)


def test_n10_frozen_median_uses_raw_n07_identity_even_when_old_selection_stays_a(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    summary, execution, _ = n10_documents()
    upstream = execution["n07"]
    old = {
        "protocol": pack.N07.protocol,
        "source_commit": upstream["source_commit"],
        "centers_sha256": pack.N10_CENTERS_SHA,
        "execution_manifest_sha256": upstream["execution_manifest_sha256"],
        "dev_plan_sha256": upstream["dev_plan_sha256"],
        "frozen_centers": {"M": list(pack.N10_THETA)},
        "selection": {"selected_candidate": "A", "M_passed_all_required_gates": False},
        "games": 2560,
        "paired_scenes": 512,
        "table_seed_blocks": 128,
    }
    original_execution = {
        "status": "PASS",
        "protocol": pack.N07.protocol,
        "source_commit": upstream["source_commit"],
        "s0m_checkpoint_sha256": pack.WEIGHT_SHA["s0M"],
    }
    closed = {
        "status": "PASS",
        "source_commit": upstream["source_commit"],
        "phase": "all",
        "generations": 24,
        "domain_totals": {
            "train": {"complete_double_blocks": 144, "actual_complete_games": 2880},
            "dev": {"complete_double_blocks": 128, "actual_complete_games": 2560},
        },
    }
    docs = {pack.N07.summary: old, pack.CLOSED: closed, pack.MANIFEST: original_execution}
    monkeypatch.setattr(pack, "paired_json", lambda roots, path, expected: (docs[path], expected))
    payload = tmp_path / "synthetic-mirror.json"
    payload.write_bytes(b"{}")
    monkeypatch.setattr(pack, "pair", lambda roots, path, expected: (payload, expected))
    monkeypatch.setattr(
        pack, "read_theta", lambda *args: (list(pack.N10_THETA), pack.N10_CENTERS_SHA)
    )

    def promotion(*args: object) -> None:
        pytest.fail("N10 never calls N07's original promotion gate")

    monkeypatch.setattr(pack, "validate_n07", promotion)
    theta, frozen, payloads = pack.n10_frozen_median(summary, execution)
    assert theta == list(pack.N10_THETA) and frozen is original_execution
    assert pack.N10_N07_SUMMARY in payloads and pack.N10_CENTERS in payloads
    assert old["selection"]["selected_candidate"] == "A"
    summary["n07_summary_sha256"] = "9" * 64
    with pytest.raises(ValueError, match="N07 source binding"):
        pack.n10_frozen_median(summary, execution)


def test_n10_launcher_requires_its_own_evidence_and_http_pins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    summary, execution, closed = n10_documents()
    docs = {
        "evidence/selection-summary.json": summary,
        "evidence/execution-manifest.json": execution,
        "evidence/native-exit.json": closed,
    }
    for name, doc in docs.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(pack.encoded(doc))
    monkeypatch.setattr(launch, "bundle_file", lambda name: tmp_path / name)
    descriptor = {
        "schema": 1,
        "candidate": "N10_M",
        "source_commit": summary["source_commit"],
        "selection_sha256": "a" * 64,
        "theta": list(pack.N10_THETA),
        "weights": {"s0M": {"path": "s0M.pt", "sha256": pack.WEIGHT_SHA["s0M"]}},
        "config": {"path": "ppo_config.json", "sha256": pack.CONFIG_SHA},
        "policy_sources": {},
        "qualification_scope": "N10 independent confirmation",
    }
    required = launch.n10_requirements(descriptor)
    assert required[pack.N10_N07_SUMMARY] == summary["n07_summary_sha256"]
    assert required[pack.N10_CENTERS] == pack.N10_CENTERS_SHA
    assert launch.PORTS["N10_M"] == 8775
    bad = {**descriptor, "theta": ["0"] * 8}
    with pytest.raises(ValueError, match="accepted confirmation"):
        launch.n10_requirements(bad)
    # Exercise the HTTP harness metadata without opening a socket or loading a model.
    for name, data in (("s0M.pt", b"synthetic"), ("ppo_config.json", b"{}")):
        (tmp_path / name).write_bytes(data)
    descriptor["weights"]["s0M"]["sha256"] = pack.fingerprint(b"synthetic")
    descriptor["config"]["sha256"] = pack.fingerprint(b"{}")
    data = pack.encoded(descriptor)
    (tmp_path / "candidate-descriptor.json").write_bytes(data)
    pins = http_check.candidate_pins(
        tmp_path, Path("candidate-descriptor.json"), "N10_M", pack.fingerprint(data)
    )
    assert pins["model_id"] == "N10_M"
    assert pins["action_selection"] == "public_theta_masked_argmax"
    assert set(pins["member_checkpoint_sha256"]) == {"s0M"}


def test_mirrored_input_refuses_alias_and_changed_content(tmp_path: Path) -> None:
    primary, backup = tmp_path / "D", tmp_path / "F"
    for root in (primary, backup):
        root.mkdir()
        (root / "receipt.json").write_bytes(b"{}")
    assert pack.pair((primary, backup), "receipt.json")[1] == pack.fingerprint(b"{}")
    with pytest.raises(ValueError, match="independent"):
        pack.pair((primary, primary), "receipt.json")
    (backup / "receipt.json").write_bytes(b'{"state":"changed"}')
    with pytest.raises(RuntimeError, match="SHA mismatch"):
        pack.pair((primary, backup), "receipt.json")


def test_build_refuses_before_reaching_application_or_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_qualification(*_args: str) -> None:
        raise ValueError("no complete selection")

    def early_application(*_args: str) -> None:
        pytest.fail("application preparation must follow study qualification")

    monkeypatch.setattr(pack, "qualify", fail_qualification)
    monkeypatch.setattr(pack, "reviewed_application", early_application)
    with pytest.raises(ValueError, match="no complete selection"):
        pack.build("N07_M", "a" * 64, "b" * 64, "c" * 40)


def test_launcher_template_and_cold_archive_are_reproducible() -> None:
    template = Path(launch.__file__).read_bytes()
    candidate = pack.launcher(template, "N08_V", "c" * 64)
    compile(candidate, "run_playable.py", "exec")
    assert b'EXPECTED_CANDIDATE = "N08_V"' in candidate
    assert b'EXPECTED_DESCRIPTOR_SHA256 = "' + b"c" * 64 + b'"' in candidate
    assert pack.cold_zip({"z": b"z", "b": b"b"}) == pack.cold_zip({"b": b"b", "z": b"z"})
