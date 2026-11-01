"""Registry changes provenance metadata only and ready uses the actual replacement receipt."""

from scripts.followup_equivalence import view
from scripts.followup_op04 import ready_function
from scripts.followup_ops import manifest


def test_all_four_source_labels_without_mutating_manifest():
    before = manifest()
    result = view()
    assert set(result["sources"]) == {"C0S", "C1S", "C0M", "C1M"}
    assert result["sources"]["C0M"] == before["sources"]["C0M"]
    assert manifest() == before and set(before["sources"]) == {"C0M", "C1M"}


def test_ready_keeps_failed_attempt_separate():
    f = ready_function()
    constants = str(f.__code__.co_consts)
    assert "evaluation02" in constants and "02" in constants
