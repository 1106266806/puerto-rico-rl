"""Read-only original F55 fixture identity; never an execution context."""

from dataclasses import dataclass
from pathlib import Path

from scripts.f46_context import read

WORKSPACE = Path(__file__).resolve().parents[1]
RUN_ROOT = WORKSPACE / "runs/ppo_baseline/stage_f55_role_state_replay"
ENGINEERING = WORKSPACE / "runs/engineering_validation/stage_f55_role_state_replay"
PROTOCOL = "stage_f55_role_state_replay_v1"
SCOPE = "ROLE_STATE_REPLAY_RETENTION_TRAINING"


@dataclass(frozen=True)
class ExecutionContext:
    workspace: Path = WORKSPACE
    run_root: Path = RUN_ROOT
    maintenance_root: Path = ENGINEERING
    protocol: str = PROTOCOL
    scope: str = SCOPE
    deadline: float = 1792974600.0

    @property
    def source_hash(self) -> str:
        return "E99B78B1CE04ECC2EC27DCF87F2FFA035C3AE97AF72767FE2DC1C2EEB947EBB8"

    def validate(self) -> None:
        if self != ExecutionContext():
            raise ValueError("original F55 descriptor differs")
        from scripts.f55_protocol import sha

        value = read(self.run_root / "implementation_window.json")
        expected = dict(
            protocol=PROTOCOL,
            run_scope=SCOPE,
            window_id="0001",
            started_at=1792742910.834,
            deadline_at=self.deadline,
        )
        if any(value.get(k) != v for k, v in expected.items()):
            raise ValueError("original F55 window identity differs")
        if sha(self.run_root / "source_manifest.json") != self.source_hash:
            raise ValueError("original F55 source identity differs")
