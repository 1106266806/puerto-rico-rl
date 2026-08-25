"""A small AEC-shaped environment wrapper around the core engine."""

from typing import Any

from puerto_rico.core.actions import Action
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import DecisionKind
from puerto_rico.core.model import GameConfig, GameState
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.action_codec import ActionCodec, MicroState
from puerto_rico.rl.observation import (
    OBSERVATION_SCHEMA_VERSION,
    observe,
    policy_observation,
)


class PuertoRicoEnv:
    """Framework-free RL environment with stable action ids."""

    def __init__(self, config: GameConfig | None = None) -> None:
        self.config = config or GameConfig()
        self.codec = ActionCodec()
        self.state: GameState | None = None
        self.terminated = False
        self.truncated = False
        self._last_action: Action | None = None
        self._micro: MicroState | None = None

    @property
    def done(self) -> bool:
        return self.terminated or self.truncated

    @property
    def agent_selection(self) -> int:
        if self.state is None or self.state.current_actor is None:
            raise RuntimeError("environment has not been reset")
        return self.state.current_actor

    @property
    def final_scores(self) -> dict[int, int]:
        return {} if self.state is None else dict(self.state.final_scores)

    @property
    def ranking(self) -> list[int]:
        return [] if self.state is None else list(self.state.ranking)

    @property
    def ranking_groups(self) -> list[list[int]]:
        return [] if self.state is None else [list(group) for group in self.state.ranking_groups]

    @property
    def action_schema_version(self) -> int:
        return self.codec.schema_version

    @property
    def observation_schema_version(self) -> int:
        return OBSERVATION_SCHEMA_VERSION

    @property
    def ruleset_version(self) -> str:
        return self.config.ruleset_version

    @property
    def replay_id(self) -> str | None:
        return None if self.state is None else state_hash(self.state)

    @property
    def episode_stats(self) -> dict[str, Any]:
        return {
            "round": self.state.round_index if self.state else 0,
            "event_count": len(self.state.events) if self.state else 0,
            "last_action": type(self._last_action).__name__ if self._last_action else None,
        }

    def reset(self, seed: int | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
        self.state = new_game(config=self.config, seed=seed)
        self.terminated = False
        self.truncated = False
        self._last_action = None
        self._micro = None
        return self.observe(self.agent_selection), self._metadata()

    def observe(self, player_id: int) -> dict[str, Any]:
        if self.state is None:
            raise RuntimeError("environment has not been reset")
        self._ensure_micro()
        return policy_observation(self.state, player_id, self.action_mask(player_id))

    def observe_structured(self, player_id: int) -> dict[str, Any]:
        """Return the canonical JSON-safe view for debugging and adapters."""

        if self.state is None:
            raise RuntimeError("environment has not been reset")
        return observe(self.state, player_id)

    def _metadata(self) -> dict[str, Any]:
        return {
            "replay_id": self.replay_id,
            "action_schema_version": self.action_schema_version,
            "observation_schema_version": self.observation_schema_version,
            "ruleset_version": self.ruleset_version,
        }

    def _ensure_micro(self) -> None:
        if self.state is None or self.state.pending_decision is None:
            self._micro = None
            return
        kind = self.state.pending_decision.kind
        if kind not in (DecisionKind.COLONIST_ALLOCATION, DecisionKind.STORAGE_PLAN):
            self._micro = None
            return
        if self._micro is None:
            self._micro = self.codec.begin_micro(self.state, self.state.pending_decision)

    def action_mask(self, player_id: int | None = None) -> tuple[bool, ...]:
        if self.state is None:
            raise RuntimeError("environment has not been reset")
        self._ensure_micro()
        actor = self.agent_selection if player_id is None else player_id
        decision = self.state.pending_decision
        if decision is None:
            return (False,) * self.codec.action_space_size
        if self._micro is not None:
            if actor != decision.actor:
                return (False,) * self.codec.action_space_size
            return self.codec.micro_action_mask(self._micro)
        return (
            self.codec.legal_action_mask(self.state, decision)
            if actor == decision.actor
            else (False,) * self.codec.action_space_size
        )

    def legal_action_mask(self, player_id: int | None = None) -> tuple[bool, ...]:
        return self.action_mask(player_id)

    def step(self, action_id: int) -> tuple[dict[str, Any], float, bool, bool, dict[str, Any]]:
        if self.state is None:
            raise RuntimeError("environment has not been reset")
        if self.done:
            raise RuntimeError("cannot step a terminated environment")
        self._ensure_micro()
        mask = self.action_mask()
        if action_id not in range(len(mask)) or not mask[action_id]:
            raise ValueError(f"action id {action_id} is not legal under the current mask")
        if self._micro is not None:
            action = self.codec.apply_micro_action(self._micro, action_id)
            if action is None:
                observation = self.observe(self.agent_selection)
                info = self._metadata()
                info.update(
                    {
                        "events": [],
                        "micro_step": True,
                        "micro_steps_remaining": self._micro.max_steps - self._micro.index,
                    }
                )
                return observation, 0.0, False, self.truncated, info
            self._micro = None
        else:
            action = self.codec.decode(action_id, self.state)
        transition = apply_action(self.state, action)
        self._last_action = action
        self.terminated = transition.terminal
        observation = self.observe(self.agent_selection) if not self.done else self.observe(0)
        info = self._metadata()
        info.update(
            {
                "events": [event.event_type.value for event in transition.events],
                "micro_step": False,
            }
        )
        return observation, 0.0, self.terminated, self.truncated, info
