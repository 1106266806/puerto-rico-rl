"""Long command caps must not consume the unit startup reservation."""

from scripts import followup_prepare, followup_supervisor
from scripts.followup_op02 import isolated, reservation


def test_training_reserves_one_update_not_full_command():
    assert reservation(["scripts/followup_work.py", "train", "C0M"], 38000) == 720
    assert reservation(["scripts/followup_work.py", "eval", "C0M"], 9600) == 9720


def test_operation_ast_exact_changes_only():
    p = isolated(
        followup_prepare.main,
        {"prepare01": "prepare02", "scripts/followup_controller.py": "scripts/followup_op02.py"},
        {},
    )
    c = isolated(followup_supervisor.controller, {"controller01": "controller02"}, {})
    o = isolated(followup_supervisor.outer, {"outer01": "outer02"}, {})
    assert "prepare02" in p.__code__.co_consts and "prepare01" not in p.__code__.co_consts
    assert "controller02" in c.__code__.co_consts and "outer02" in o.__code__.co_consts
