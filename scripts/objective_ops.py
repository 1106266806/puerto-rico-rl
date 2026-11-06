"""New objective identity with the existing immutable D/F transaction store."""

# ruff: noqa: E402
from __future__ import annotations

import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, copy_verified, read, sha

from puerto_rico.rl import objective_spec as spec
from scripts import generalist_ops as original
from scripts.objective_binding import adapted, bind

CONTROL = ROOT / "runs/engineering_validation/objective_refinement_01"
PRIMARY = Path("D:/PuertoRicoArtifacts") / spec.TASK
BACKUP = Path("F:/PuertoRicoArtifactBackup") / spec.TASK
OLD = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_GENERALIST_FACTORIAL_01")
PYTHON = original.PYTHON


def cutoff(clock: str) -> float:
    return datetime.fromisoformat(f"2026-11-09T{clock}:00+08:00").timestamp()


def receipt(arm: str, s: int, u: int, domain: str = "train") -> str:
    spec.kind(arm)
    if s not in range(3) or not 0 <= u <= 128:
        raise ValueError("objective checkpoint identity outside fixed domain")
    return f"{domain}/{arm}/s{s}/receipts/{u:04}.json"


_ops = bind(
    original,
    spec=spec,
    CONTROL=CONTROL,
    PRIMARY=PRIMARY,
    BACKUP=BACKUP,
    OLD=OLD,
    cutoff=cutoff,
    receipt=receipt,
)
_ops.authority_path.__defaults__ = (PRIMARY,)
guard, put, get = _ops.guard, _ops.put, _ops.get
authority_path, authority_sha = _ops.authority_path, _ops.authority_sha
save, load, git = _ops.save, _ops.load, _ops.git
registry, configure, latest = _ops.registry, _ops.configure, _ops.latest
commit_state, publish_weights = _ops.commit_state, _ops.publish_weights
snapshots, freeze_check = _ops.snapshots, _ops.freeze_check
freeze = adapted(
    original.freeze,
    vars(_ops),
    [
        ('"generalist-factorial" in n', '"generalist-factorial" in n or "objective" in n.lower()'),
    ],
)


def failure_history():
    return [read(p) for p in sorted((PRIMARY / "control/engineering_failures").glob("*.json"))]


def failure(issue, reason, evidence):
    import uuid

    n = 1 + sum(r["issue"] == issue for r in failure_history())
    put(
        f"control/engineering_failures/{time.time_ns()}_{uuid.uuid4().hex}.json",
        dict(
            issue=issue,
            reason=reason,
            evidence=evidence,
            attempts_by_issue={issue: n},
            repair_duration_unknown=True,
            at=time.time(),
        ),
    )


def prepare() -> None:
    from scripts.role_window_control import actual_context

    actual = actual_context()
    if PRIMARY.exists() or BACKUP.exists() or CONTROL.exists():
        raise ValueError("objective identity already exists")
    guard()
    for root in (PRIMARY, BACKUP, CONTROL):
        root.mkdir(parents=True, exist_ok=False)
    old_registry = read(OLD / "control/registry.json")
    parents = {}
    for name, row in old_registry["parents"].items():
        source = OLD / "inputs" / (name + ".pkl.gz")
        other = Path(row["path"])
        checked(source, row["sha256"])
        checked(other, row["sha256"])
        if os.path.samestat(source.stat(), other.stat()):
            raise ValueError("old parent replicas alias")
        for root in (PRIMARY, BACKUP):
            copy_verified(source, root / "inputs" / source.name)
        parents[name] = {
            **row,
            "path": str(BACKUP / "inputs" / source.name),
            "source_registry": str(OLD / "control/registry.json"),
        }
    put("control/registry.json", dict(parents=parents))
    prompt = ROOT / "prompts/prompt166_OBJECTIVE_REFINEMENT_IMPLEMENTATION.md"
    put(
        "control/manifest.json",
        dict(
            task=spec.TASK,
            window=spec.WINDOW,
            context=actual,
            thread=os.environ["CODEX_THREAD_ID"],
            arms=list(spec.ARMS),
            seeds=3,
            updates=128,
            samples=2359296,
            dev_games=7040,
            paired_old_modes=True,
            conditional_test_games=3584,
            primary=str(PRIMARY),
            backup=str(BACKUP),
            control=str(CONTROL),
            experts="D:/PuertoRicoArtifacts/EXPERT_POOL_P0P1_01",
            expert_backup="F:/PuertoRicoArtifactBackup/EXPERT_POOL_P0P1_01",
            authorization=str(prompt.relative_to(ROOT)),
            authorization_sha256=sha(prompt),
            objectives={a: spec.objective(a) for a in spec.ARMS},
            created=time.time(),
            cutoffs={
                k: cutoff(v)
                for k, v in dict(
                    repair="07:00",
                    compute="07:30",
                    report="08:00",
                    writer="08:10",
                    verify="08:20",
                    hard="08:30",
                ).items()
            },
            full_estimate_admission_gate=False,
            promotion=False,
        ),
    )
    put(
        "control/inherited_history.json",
        dict(
            parent=read(OLD / "control/inherited_history.json"),
            failures=[
                dict(path=str(p), sha256=sha(p), record=read(p))
                for p in sorted((OLD / "control").glob("*recovery*.json"))
            ],
        ),
    )
    put(
        "control/preproduction_history.json",
        dict(attempts=[], attempts_by_issue={}, repair_seconds=0),
    )
    put("control/status.json", dict(status="IMPLEMENTING", completed_updates=0, new_samples=0))
    configure()


def inventory() -> None:
    from scripts import generalist_inventory

    module = bind(generalist_inventory, ops=sys.modules[__name__], spec=spec)
    fn = adapted(
        generalist_inventory.prepare,
        vars(module),
        [
            (
                '("train", "Q-MF", "Q-MS", "Q-TF", "Q-TS", "Q-pair", "Q-dynamic")',
                '("train", "Q-A", "Q-B", "Q-C", "Q-pair", "Q-equivalence")',
            ),
        ],
    )
    fn()


if __name__ == "__main__":
    {"prepare": prepare, "freeze": freeze, "inventory": inventory}[sys.argv[1]]()
