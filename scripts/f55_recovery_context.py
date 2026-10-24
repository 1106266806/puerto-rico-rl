"""Read-only original F55R fixture identity; never an execution context."""

from dataclasses import dataclass
from pathlib import Path

from scripts.f46_context import read

WORKSPACE = Path(__file__).resolve().parents[1]
RUN_ROOT = WORKSPACE / "runs/ppo_baseline/stage_f55r_admit_cli_recovery"
ENGINEERING = WORKSPACE / "runs/engineering_validation/stage_f55r_admit_cli_recovery"
PROTOCOL = "stage_f55_role_state_replay_v2"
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
        return "D21C6B7529E1EE5C992C17775BCE7668D3BD2E951D30E09DB66F8A6FAD96249B"

    def validate(self) -> None:
        if self != ExecutionContext():
            raise ValueError("original F55R descriptor differs")
        from scripts.f55_protocol import sha

        value = read(self.run_root / "implementation_window.json")
        expected = dict(
            protocol=PROTOCOL,
            run_scope=SCOPE,
            window_id="0002",
            started_at=1792814061.918,
            deadline_at=self.deadline,
        )
        if any(value.get(k) != v for k, v in expected.items()):
            raise ValueError("original F55R window identity differs")
        if sha(self.run_root / "source_manifest.json") != self.source_hash:
            raise ValueError("original F55R source identity differs")
