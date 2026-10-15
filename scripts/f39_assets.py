"""Read-only historical assets, separate from this worktree's outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.stage_f21 import read_json

ROOT = Path(__file__).resolve().parents[1]


def asset_root() -> Path:
    common = Path((ROOT / ".git").read_text(encoding="utf-8").strip().split(": ", 1)[1])
    shared = (common / (common / "commondir").read_text(encoding="utf-8").strip()).resolve()
    root = shared.parent
    if not (root / "runs/ppo_baseline/stage_f33_f35_curriculum_confirmation/final.json").is_file():
        raise ValueError("historical asset root missing")
    return root


ASSET_ROOT = asset_root()
F35_ROOT = ASSET_ROOT / "runs/ppo_baseline/stage_f33_f35_curriculum_confirmation"
F21_ROOT = ASSET_ROOT / "runs/ppo_baseline/stage_f21_role_exploration_v3"
H_PATH = (
    ASSET_ROOT
    / "runs/ppo_baseline/stage_f32_frozen_state_rehearsal/formal/s0U/milestone_000262144.pt"
)
P_PATH = F21_ROOT / "formal/r0A/milestone_001048576.pt"
H_SHA = "4C3BC648F248D7411A5F7F6AD6C448CB6060466BD5C1AB9A9D00DC14FC38C7EA"
P_SHA = "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349"


def pool_source() -> dict[str, Any]:
    contract = read_json(ASSET_ROOT / "configs/ppo_stage_f21_role_exploration.json")
    return read_json(ASSET_ROOT / contract["f4_source_config"])


PREVIOUS_ROOT = Path("C:/Users/Lenovo/.codex/worktrees/f36-f38-h-continuation") / ASSET_ROOT.name
F38_ROOT = PREVIOUS_ROOT / "runs/ppo_baseline/stage_f36_f38_h_continuation"
DIAGNOSTIC_TABLES = ("X01", "X02", "M13_EXPERT_TRIPLE", "D01")
