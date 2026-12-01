"""Test the release gate and local starter without dispatching games or HTTP."""

from pathlib import Path

import pytest
from scripts import assemble_qualified_playable as pack
from scripts import run_qualified_playable as launch


def inventory(domain: str, count: int, prefix: str) -> list[dict[str, object]]:
    return [
        {
            "table": table,
            "seed_index": index,
            "seed": int(pack.fingerprint(f"{prefix}/{index}".encode())[:15], 16),
            "file": f"{domain}/{table}/seed{index:02d}.json.gz",
        }
        for table in pack.TABLES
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
