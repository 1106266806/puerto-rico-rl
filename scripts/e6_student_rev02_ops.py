"""REV02 storage and lineage; original logical task/seed/window are unchanged."""

from __future__ import annotations

import sys
from pathlib import Path

from experiment_ops.core import read, sha

from scripts import e6_student_ops as parent
from scripts import generalist_ops as store
from scripts.critic_binding import adapted, bind

ROOT, TASK, WINDOW = parent.ROOT, parent.TASK, parent.WINDOW
PRIMARY = Path(str(parent.PRIMARY) + "_REV02")
BACKUP = Path(str(parent.BACKUP) + "_REV02")
CONTROL = ROOT / "runs/engineering_validation/e6_student_imitation_01_rev02"
EXPERTS, EXPERT_BACKUP, PYTHON = parent.EXPERTS, parent.EXPERT_BACKUP, parent.PYTHON
cutoff, guard, git = parent.cutoff, parent.guard, parent.git
_store = bind(store, CONTROL=CONTROL, PRIMARY=PRIMARY, BACKUP=BACKUP, guard=guard)
_store.authority_path.__defaults__ = (PRIMARY,)
put, get, save, load = _store.put, _store.get, _store.save, _store.load
authority_path, authority_sha = _store.authority_path, _store.authority_sha
_scope = {**vars(parent), **globals()}
freeze = adapted(
    parent.freeze,
    _scope,
    [
        (
            '"prompts/prompt171_E6_STUDENT_IMITATION_IMPLEMENTATION.md"',
            '"prompts/prompt173_E6_INTENT_TRANSACTION_REV02_IMPLEMENTATION.md"',
        )
    ],
)
_scope["freeze"] = freeze
_prepare = adapted(
    parent.prepare,
    _scope,
    [
        (
            'authorization="prompts/prompt171_E6_STUDENT_IMITATION_IMPLEMENTATION.md"',
            'authorization="prompts/prompt173_E6_INTENT_TRANSACTION_REV02_IMPLEMENTATION.md"',
        ),
        (
            'ROOT / "prompts/prompt171_E6_STUDENT_IMITATION_IMPLEMENTATION.md"',
            'ROOT / "prompts/prompt173_E6_INTENT_TRANSACTION_REV02_IMPLEMENTATION.md"',
        ),
    ],
)
freeze_check = bind(parent, **globals()).freeze_check


def prepare():
    seal = read(parent.PRIMARY / "control/seal.json")
    if seal["dispatch_allowed"] or seal["status"] != "SEALED_FOR_MANUAL_REVIEW":
        raise ValueError("parent must remain sealed for manual review")
    ancestry = dict(
        primary=str(parent.PRIMARY),
        backup=str(parent.BACKUP),
        seal_sha256=sha(parent.PRIMARY / "control/seal.json"),
        authority=seal["authority"],
        attempts_by_issue={"teacher_cross_decision_intent": 1},
        failed_games_started=1,
        failed_games_completed=0,
        semantic_comparisons=3,
        diagnostic_legacy_procedure_calls=4,
        updates=0,
        ppo_updates=0,
        current_repair_seconds_unmeasured=True,
    )
    _prepare()
    put("control/inherited_history.json", ancestry)
    manifest = get("control/manifest.json")
    manifest.update(
        revision="REV02", query_contract="e6-semantic-query-transaction-v2", parent=ancestry
    )
    put("control/manifest.json", manifest)


if __name__ == "__main__":
    if sys.argv[1:] != ["prepare"]:
        raise ValueError("explicit prepare required")
    prepare()
    print("PREPARED REV02", authority_sha("manifest"), flush=True)
