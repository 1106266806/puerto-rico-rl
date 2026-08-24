"""Authoritative server orchestration around the core engine."""

import random
from dataclasses import dataclass, field
from uuid import uuid4

from puerto_rico.core.actions import Action
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.model import GameState


@dataclass(slots=True)
class GameRecord:
    """One server-owned game and its semantic action log."""

    game_id: str
    state: GameState
    human_seat: int = 0
    bot_seats: frozenset[int] = frozenset({1, 2, 3})
    bot_rng: random.Random = field(default_factory=random.Random, repr=False)
    actions: list[Action] = field(default_factory=list)


@dataclass(slots=True)
class GameStore:
    """In-memory store for the first authoritative API implementation."""

    games: dict[str, GameRecord] = field(default_factory=dict)

    def create(
        self,
        *,
        seed: int | None = None,
        governor: int | None = None,
        human_seat: int = 0,
        bot_seats: frozenset[int] = frozenset({1, 2, 3}),
    ) -> GameRecord:
        record = GameRecord(
            game_id=f"game-{uuid4().hex[:12]}",
            state=new_game(seed=seed, governor=governor),
            human_seat=human_seat,
            bot_seats=bot_seats,
            bot_rng=random.Random(seed),
        )
        self.games[record.game_id] = record
        self.advance_bots(record)
        return record

    def get(self, game_id: str) -> GameRecord:
        try:
            return self.games[game_id]
        except KeyError as exc:
            raise KeyError(f"unknown game {game_id}") from exc

    def apply(self, record: GameRecord, action: Action) -> None:
        apply_action(record.state, action)
        record.actions.append(action)
        self.advance_bots(record)

    def advance_bots(self, record: GameRecord) -> None:
        """Let configured bot seats act until a human decision or terminal."""

        while not record.state.game_over:
            decision = record.state.pending_decision
            if decision is None or decision.actor not in record.bot_seats:
                return
            actions = legal_actions(record.state, decision.actor)
            if not actions:
                raise RuntimeError(f"bot has no legal action for decision {decision}")
            action = self._choose_bot_action(record, actions)
            apply_action(record.state, action)
            record.actions.append(action)

    @staticmethod
    def _choose_bot_action(record: GameRecord, actions: tuple[Action, ...]) -> Action:
        """Use a transparent deterministic heuristic for server opponents."""

        # Prefer actions that actually advance a decision; the first legal
        # choice is a stable, non-omniscient baseline for the web client.
        if len(actions) == 1:
            return actions[0]
        return record.bot_rng.choice(actions)
