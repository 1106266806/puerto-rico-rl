"""Ready gate inherits successful commands and references the real new fixture receipt."""

from scripts import followup_prepare
from scripts.followup_op02 import isolated
from scripts.followup_op03 import ready_function


def test_ready_uses_new_receipt_without_rewriting_failed_scope():
    f = ready_function()
    constants = str(f.__code__.co_consts)
    assert "evaluation02" in constants and "'evaluation'" not in constants


def test_preparation_routing_changes_only_operation_names():
    f = isolated(
        followup_prepare.main,
        {
            "prepare01": "prepare03",
            "scripts/followup_ready.py": "scripts/followup_op03.py",
            "scripts/followup_controller.py": "scripts/followup_op03.py",
        },
        {},
    )
    assert "prepare03" in f.__code__.co_consts
