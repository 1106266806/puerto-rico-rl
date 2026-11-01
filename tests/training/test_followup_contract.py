"""Independent policy selection, observer selector, and source identity contracts."""

import ast
import inspect

import pytest
import torch
from scripts import followup_work as work


@pytest.mark.parametrize("decision", ["choose_role", "colonist_allocation"])
@pytest.mark.parametrize("mode", ["argmax", "sample", "H_role", "H_other"])
def test_hybrid_uses_same_candidate_stream(decision, mode):
    logits = torch.tensor([1.0, 99.0, 0.9])
    mask = torch.tensor([True, False, True])
    expected = torch.Generator().manual_seed(77)
    actual = torch.Generator().manual_seed(77)
    for _ in range(30):
        candidate = int(
            torch.multinomial(
                torch.softmax(logits.masked_fill(~mask, -torch.inf), -1), 1, generator=expected
            )
        )
        selected = work.choose(logits, mask, mode, decision, actual)
        use = (
            mode == "sample"
            or (mode == "H_role" and decision == "choose_role")
            or (mode == "H_other" and decision != "choose_role")
        )
        assert selected == (candidate if use else 0)
        assert torch.equal(expected.get_state(), actual.get_state())


def test_unknown_mode_rejects_and_forced_metrics_not_defined():
    with pytest.raises(ValueError):
        work.choose(
            torch.zeros(2),
            torch.ones(2, dtype=torch.bool),
            "typo",
            "choose_role",
            torch.Generator(),
        )
    row = work.probabilities(torch.tensor([0.0, 2.0]), torch.tensor([False, True]))
    assert row["top2_gap"] is None and row["normalized_entropy"] is None and row["pmax"] == 1
    tied = work.probabilities(torch.zeros(2), torch.ones(2, dtype=torch.bool))
    assert tied["exact_tie"] and tied["near_tie"]


def test_observer_only_ast_delta():
    # The runtime core may differ only in the observer selector, not PPO mathematics.
    old = ast.parse(inspect.getsource(work.original.Trainer))
    method = next(
        n for n in old.body[0].body if isinstance(n, ast.FunctionDef) and n.name == "_unit"
    )
    assert work.Trainer._unit.__globals__["compute_gae"] is work.original.compute_gae
    assert work.Trainer._unit.__globals__["gradient_record"] is work.original.gradient_record
    assert (
        work.Trainer._unit.__code__.co_argcount == work.original.Trainer._unit.__code__.co_argcount
    )
    assert "qualification_logging" in work.Trainer._unit.__code__.co_names
    assert any(
        isinstance(n, ast.Tuple) and [getattr(x, "value", None) for x in n.elts] == [1, 32, 64]
        for n in ast.walk(method)
    )


def test_fresh_scenes_have_new_domain_keep_combinations():
    for table in work.TABLES:
        for index in range(4):
            a = work.episode(table, index, 0, False)
            b = work.episode(table, index, 0, True)
            assert a["seed"] != b["seed"] and a["stream"] != b["stream"]
            assert a["opponents"] == b["opponents"] and a["combination"] == b["combination"]
