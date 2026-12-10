"""Preregistered stage-two role features, scorers and focal policy adapter."""

from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from n08y_builder_heads import FrozenN08Y
from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, PlantationType, Role
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.ppo import encode_policy_observation

ROLES = tuple(sorted(Role, key=lambda role: ActionCodec.encode(ChooseRole(role))))
ROLE_IDS = tuple(ActionCodec.encode(ChooseRole(role)) for role in ROLES)
ROLE_SLOT = {action: i for i, action in enumerate(ROLE_IDS)}
GOODS = tuple(Good)
PLANTATIONS = tuple(p for p in PlantationType if p != PlantationType.QUARRY)
BUILDINGS = tuple(BuildingKind)
WIDTH = 64
ROLE_START = 5
THRESHOLD = 0.10

# The field names and scales are frozen along with the executable feature layout.
PLAYER_FIELDS = (
    ("doubloons", 20),
    ("san_juan", 12),
    ("quarries", 8),
    ("staffed_quarries", 8),
    *((f"goods.{g}", 12) for g in GOODS),
    *((f"plantations.{p}", 12) for p in PLANTATIONS),
    *((f"staffed_plantations.{p}", 12) for p in PLANTATIONS),
    *((f"buildings.{b}", 1) for b in BUILDINGS),
    *((f"building_colonists.{b}", 3) for b in BUILDINGS),
    *((f"selected.{r}", 1) for r in ROLES),
)
PUBLIC_FIELDS = (
    ("round", 20),
    ("quarry_supply", 8),
    ("colonist_supply", 75),
    ("colonist_ship", 12),
    ("vp_supply", 100),
    ("end_triggered", 1),
    *((f"governor_relative.{i}", 1) for i in range(4)),
    *((f"goods_supply.{g}", 12) for g in GOODS),
    *((f"trading_house.{g}", 1) for g in GOODS),
    *((f"market.{p}", 5) for p in PLANTATIONS),
    *((f"building_supply.{b}", 4) for b in BUILDINGS),
)
ROLE_FIELDS = (("legal", 1), ("doubloons", 8), ("original", 1), ("legal_baseline_logit", 8))
SHIP_FIELDS = (
    ("capacity", 7),
    ("load", 7),
    ("space", 7),
    *((f"good.{g}", 1) for g in GOODS),
)
ROW_FIELDS = (PLAYER_FIELDS,) * 4 + (PUBLIC_FIELDS,) + (ROLE_FIELDS,) * 7 + (SHIP_FIELDS,) * 3
ENTITIES = len(ROW_FIELDS)
MAX_FIELDS = max(map(len, ROW_FIELDS))
INPUT_WIDTH = ENTITIES + 2 * MAX_FIELDS


def player_fields(player: dict[str, Any]) -> list[float | int]:
    planted = Counter(tile["kind"] for tile in player["plantations"])
    staffed = Counter(tile["kind"] for tile in player["plantations"] if tile["colonists"] > 0)
    built = Counter(tile["kind"] for tile in player["buildings"])
    occupants: Counter[str] = Counter()
    for tile in player["buildings"]:
        occupants[tile["kind"]] += tile["colonists"]
    return [
        player["doubloons"],
        player["san_juan_colonists"],
        len(player["quarries"]),
        sum(tile["colonists"] > 0 for tile in player["quarries"]),
        *(player["goods"][g] for g in GOODS),
        *(planted[p] for p in PLANTATIONS),
        *(staffed[p] for p in PLANTATIONS),
        *(built[b] for b in BUILDINGS),
        *(occupants[b] for b in BUILDINGS),
        *(player["selected_role"] == role for role in ROLES),
    ]


def public_fields(view: dict[str, Any], focus: int) -> list[float | int]:
    from puerto_rico.core.catalog import BUILDING_CATALOG

    owned = Counter(t["kind"] for player in view["players"] for t in player["buildings"])
    market = Counter(view["visible_plantations"])
    return [
        *(
            view[k]
            for k in ("round", "quarry_supply", "colonist_supply", "colonist_ship", "vp_supply")
        ),
        any(event["event_type"] == "game_end_triggered" for event in view["events"]),
        *((view["governor"] - focus) % 4 == i for i in range(4)),
        *(view["goods_supply"][g] for g in GOODS),
        *(g in view["trading_house"] for g in GOODS),
        *(market[p] for p in PLANTATIONS),
        *(BUILDING_CATALOG[b].quantity - owned[b] for b in BUILDINGS),
    ]


def encode_rows(
    view: dict[str, Any],
    focus: int,
    legal: np.ndarray,
    logits: np.ndarray,
    original: int,
) -> np.ndarray:
    """Return the same fixed public entity matrix for both models."""
    by_seat = {player["seat"]: player for player in view["players"]}
    if view["debug"] or view["game_over"] or by_seat.keys() != set(range(4)):
        raise ValueError("expected a live four-player rules-visible observation")
    if view["current_actor"] != focus or view["phase"] != "role_selection":
        raise ValueError("role scorer requires its own live role selection")
    if legal.shape != (len(ROLES),) or not legal[original] or not np.isfinite(logits[legal]).all():
        raise ValueError("incomplete frozen baseline role scores")
    if list(legal) != [view["role_availability"][role] for role in ROLES]:
        raise ValueError("role mask differs from the public role cards")

    role_rows = [
        (
            legal[i],
            view["role_doubloon_bonuses"][role],
            original == i,
            logits[i] if legal[i] else None,
        )
        for i, role in enumerate(ROLES)
    ]
    ships = sorted(view["cargo_ships"], key=lambda s: s["ship_id"])
    ship_rows = [
        [s["capacity"], s["load"], s["capacity"] - s["load"], *(s["good"] == g for g in GOODS)]
        for s in ships
    ]
    features = [
        *(player_fields(by_seat[(focus + offset) % 4]) for offset in range(4)),
        public_fields(view, focus),
        *role_rows,
        *ship_rows,
    ]
    rows = np.zeros((ENTITIES, INPUT_WIDTH), dtype=np.float32)
    for i, (values, fields) in enumerate(zip(features, ROW_FIELDS, strict=True)):
        rows[i, i] = 1.0
        for j, (value, (_name, scale)) in enumerate(zip(values, fields, strict=True)):
            if value is not None:
                rows[i, ENTITIES + j] = value / scale
                rows[i, ENTITIES + MAX_FIELDS + j] = 1.0
    return rows


@torch.inference_mode()
def baseline_role_scores(
    baseline: FrozenN08Y,
    observation: dict[str, Any],
) -> np.ndarray:
    tensor = torch.as_tensor(encode_policy_observation(observation), dtype=torch.float32)
    return baseline.focal_model(tensor.unsqueeze(0))[0][0, list(ROLE_IDS)].numpy()


def parameters(module: nn.Module) -> int:
    return sum(p.numel() for p in module.parameters() if p.requires_grad)


class RoleScorer(nn.Module):
    """Project identical entities and apply a shared readout to every role row."""

    def __init__(
        self,
        arm: str,
        bottleneck: int | None = None,
        *,
        width: int = WIDTH,
        layers: int = 2,
    ) -> None:
        super().__init__()
        self.arm = arm
        self.project = nn.Linear(INPUT_WIDTH, width)
        self.readout = nn.Sequential(nn.Linear(2 * width, width), nn.ReLU(), nn.Linear(width, 1))
        nn.init.zeros_(self.readout[-1].weight)
        nn.init.zeros_(self.readout[-1].bias)
        if arm == "B" and bottleneck is not None:
            self.encoder = nn.Sequential(
                nn.Linear(ENTITIES * WIDTH, bottleneck),
                nn.ReLU(),
                nn.Linear(bottleneck, WIDTH),
                nn.ReLU(),
            )
        elif arm in ("C", "S", "D", "W") and bottleneck is None:
            self.encoder = nn.Sequential(
                *(
                    nn.TransformerEncoderLayer(
                        d_model=width,
                        nhead=4,
                        dim_feedforward=2 * width,
                        dropout=0.0,
                        batch_first=True,
                        norm_first=True,
                    )
                    for _ in range(layers)
                ),
            )
        else:
            raise ValueError("unknown scorer configuration")

    def forward(self, rows: torch.Tensor) -> torch.Tensor:
        entity = self.project(rows)
        candidate = entity[:, ROLE_START : ROLE_START + len(ROLES)]
        if self.arm == "B":
            shared = self.encoder(entity.flatten(start_dim=1))
            context = shared.unsqueeze(1).expand(-1, len(ROLES), -1)
        else:
            context = self.encoder(entity)[:, ROLE_START : ROLE_START + len(ROLES)]
        return self.readout(torch.cat((candidate, context), dim=-1)).squeeze(-1)


def architecture() -> dict[str, Any]:
    """Find the nearest effective MLP parameter count before production intake."""
    target = parameters(RoleScorer("C").encoder)
    per_unit = ENTITIES * WIDTH + 1 + WIDTH
    lower = max(1, (target - WIDTH) // per_unit)
    bottleneck = min((lower, lower + 1), key=lambda d: (abs(d * per_unit + WIDTH - target), d))
    b, c = parameters(RoleScorer("B", bottleneck)), parameters(RoleScorer("C"))
    if abs(b - c) / c > 0.10:
        raise ValueError("trainable parameter match outside protocol")
    return dict(
        rows=ENTITIES,
        row_fields=ROW_FIELDS,
        input_width=INPUT_WIDTH,
        projection=WIDTH,
        roles=tuple(role.value for role in ROLES),
        role_ids=ROLE_IDS,
        bottleneck=bottleneck,
        layers=2,
        attention_heads=4,
        transformer_ff=128,
        dropout=0,
        prenorm=True,
        readout=[2 * WIDTH, WIDTH, 1],
        parameters={"B": b, "C": c},
        threshold=THRESHOLD,
    )


def centered_scores(model: RoleScorer, rows: torch.Tensor, original: torch.Tensor) -> torch.Tensor:
    scores = model(rows)
    return scores - scores.gather(1, original.reshape(-1, 1))


def role_loss(
    model: RoleScorer,
    rows: torch.Tensor,
    original: torch.Tensor,
    legal: torch.Tensor,
    target: torch.Tensor,
) -> torch.Tensor:
    errors = F.huber_loss(
        centered_scores(model, rows, original), target, reduction="none", delta=1.0
    )
    return (errors.masked_fill(~legal, 0.0).sum(dim=1) / legal.sum(dim=1)).mean()


def select_role(prediction: np.ndarray, legal: np.ndarray, original: int) -> int:
    if not legal[original] or not np.isfinite(prediction[legal]).all():
        raise ValueError("invalid predicted gains")
    alternatives = [i for i in np.flatnonzero(legal) if i != original]
    best = max(alternatives, key=lambda i: (prediction[i], -ROLE_IDS[i]))
    return int(best) if prediction[best] > THRESHOLD else original


class StageTwoPolicy:
    """A N08_Y wrapper with a candidate scorer at the focal role decision only."""

    def __init__(self, baseline: FrozenN08Y, models: list[RoleScorer]) -> None:
        if len(models) != 3 or len({m.arm for m in models}) != 1:
            raise ValueError("the fixed policy requires three same-arm replicas")
        self.baseline = baseline
        self.models = models

    @torch.inference_mode()
    def choose(self, env: Any) -> int:
        actor = env.agent_selection
        decision = env.state.pending_decision
        mask = env.action_mask(actor)
        observation = env.observe(actor)
        action = self.baseline.choose(observation, decision, mask)
        if decision.kind != DecisionKind.CHOOSE_ROLE:
            return action
        original = ROLE_SLOT[action]
        legal = np.asarray([mask[i] for i in ROLE_IDS], dtype=bool)
        logits = baseline_role_scores(self.baseline, observation)
        rows = torch.as_tensor(
            encode_rows(env.observe_structured(actor), actor, legal, logits, original)
        )
        origin = torch.as_tensor([original])
        predictions = [
            centered_scores(model, rows.unsqueeze(0), origin)[0].numpy() for model in self.models
        ]
        mean = np.mean(predictions, axis=0, dtype=np.float64)
        return ROLE_IDS[select_role(mean, legal, original)]
