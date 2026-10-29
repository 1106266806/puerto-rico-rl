"""Two serial functional games with real isolated F21; not training or evaluation.

Human seats are driven by a deterministic test heuristic. All resulting data
is explicitly labelled TEST, never human demonstrations or performance claims.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
import time
from copy import deepcopy
from pathlib import Path
from typing import Any
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[variable] = "1"
os.environ["CUDA_VISIBLE_DEVICES"] = ""


class CountedPolicy:
    def __init__(self, policy: Any, owner: CountedRegistry) -> None:
        self.policy, self.owner = policy, owner

    def identity(self) -> dict[str, Any]:
        return self.policy.identity()

    def act(self, observation: Any, mask: Any) -> int:
        self.owner.calls += 1
        return self.policy.act(observation, mask)


class CountedRegistry:
    def __init__(self, registry: Any) -> None:
        self.registry, self.calls = registry, 0

    def list_models(self) -> Any:
        return self.registry.list_models()

    def resolve(self, model_id: str, frozen_identity: Any = None) -> CountedPolicy:
        return CountedPolicy(self.registry.resolve(model_id, frozen_identity), self)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["H1_A3", "H3_A1", "both"], default="both")
    args = parser.parse_args()
    from puerto_rico.server.windows_lpac import _api

    kernel, _, _ = _api()
    kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    if not kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000):
        raise OSError("cannot lower verifier priority")
    available, system = ctypes.c_size_t(), ctypes.c_size_t()
    kernel.GetProcessAffinityMask(
        kernel.GetCurrentProcess(), ctypes.byref(available), ctypes.byref(system)
    )
    kernel.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    if not kernel.SetProcessAffinityMask(
        kernel.GetCurrentProcess(), available.value & -available.value
    ):
        raise OSError("cannot limit verification to one CPU")
    from fastapi.testclient import TestClient

    from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
    from puerto_rico.server.app import create_app
    from puerto_rico.server.battle_execution import execution_identity
    from puerto_rico.server.battle_session import BattleSessionStore
    from puerto_rico.server.model_registry import ModelRegistry

    root = ROOT / "runs" / "battle_ux_validation" / uuid4().hex
    registry = ModelRegistry()
    counted = CountedRegistry(registry)
    identity = execution_identity()
    store = BattleSessionStore(root, counted, test_mode=True, execution_identity=identity)
    client = TestClient(create_app(battle_store=store))
    human = StrategicHeuristicBot()
    summaries = []
    modes = ["H1_A3", "H3_A1"] if args.mode == "both" else [args.mode]
    try:
        for mode in modes:
            started = time.monotonic()
            response = client.post(
                "/api/v2/human-games",
                json={
                    "request_id": f"integration-{mode}",
                    "mode": mode,
                    "human_seats": [2] if mode == "H1_A3" else [0, 1, 3],
                    "seat_names": ["TEST seat 1", "TEST seat 2", "TEST seat 3", "TEST seat 4"],
                    "model_id": "F21_r0A",
                },
            )
            assert response.status_code == 200, response.text
            view = response.json()
            identifier = view["game_id"]
            base = f"/api/v2/human-games/{identifier}"
            game = store.get(identifier)
            calls_before = counted.calls
            micro_kinds: set[str] = set()
            allocation_count = 0
            for step in range(4000):
                assert "seed" not in view and "plantation_deck" not in view["view"]
                assert all(not p["secret_vp_hidden"] for p in view["view"]["players"])
                if view["view"]["game_over"]:
                    break
                if time.monotonic() - started > 900:
                    raise TimeoutError("functional-game safety budget reached")
                body = {
                    "request_id": f"step-{step}",
                    "branch_id": view["branch_id"],
                    "revision": view["revision"],
                    "decision_seq": view["decision_seq"],
                }
                if view["bot_pending"]:
                    route = "/advance"
                    body["submitter"] = "SYSTEM"
                elif view.get("allocation") is not None:
                    # A test heuristic prepares the whole form locally, just as
                    # a person edits the UI. Only the completed plan is sent.
                    candidate = deepcopy(game.env)
                    actor = candidate.agent_selection
                    for _ in range(26):
                        action = human.act(
                            candidate.observe(actor),
                            candidate.state.pending_decision,
                            candidate.action_mask(actor),
                        )
                        _, _, _, _, info = candidate.step(int(action))
                        if not info["micro_step"]:
                            break
                    else:
                        raise AssertionError("Mayor test plan exceeded bounded micro steps")
                    chosen = dict(candidate._last_action.placements)
                    route = "/colonist-allocation"
                    body.update(
                        actor=actor,
                        submitter="REFEREE",
                        placements=[
                            {"target_id": t["target_id"], "amount": chosen.get(t["target_id"], 0)}
                            for t in view["allocation"]["targets"]
                        ],
                    )
                    micro_kinds.add("mayor")
                    allocation_count += 1
                else:
                    if view["micro"]:
                        micro_kinds.add(view["micro"]["kind"])
                    actor = game.env.agent_selection
                    action = human.act(
                        game.env.observe(actor),
                        game.env.state.pending_decision,
                        game.env.action_mask(actor),
                    )
                    route = "/actions"
                    body.update(actor=actor, action_id=int(action), submitter="REFEREE")
                response = client.post(base + route, json=body)
                assert response.status_code == 200, response.text
                view = response.json()
                if step % 100 == 0:
                    print(
                        json.dumps(
                            {
                                "mode": mode,
                                "step": step,
                                "seconds": round(time.monotonic() - started, 1),
                            }
                        ),
                        flush=True,
                    )
                if step == 5:
                    seq = view["decision_seq"]
                    repeated = client.post(base + route, json=body)
                    assert repeated.status_code == 200
                    assert repeated.json()["decision_seq"] == seq
            else:
                raise AssertionError("functional game did not terminate")
            before_restore = counted.calls
            restored = BattleSessionStore(
                root, counted, test_mode=True, execution_identity=identity
            ).get(identifier)
            assert counted.calls == before_restore
            assert restored.fingerprint() == game.fingerprint()
            exported = client.get(base + "/replay")
            assert exported.status_code == 200, exported.text
            assert '"seed"' not in exported.text and '"plantation_deck"' not in exported.text
            assert exported.json()["manifest"]["data_labels"] == ["TEST"]
            assert exported.json()["terminal"]["final_scores"] == view["view"]["final_scores"]
            jsonl = client.get(base + "/replay.jsonl")
            assert jsonl.status_code == 200
            assert all(json.loads(line) for line in jsonl.text.splitlines())
            assert (
                json.loads(jsonl.text.splitlines()[-1])["terminal"] == exported.json()["terminal"]
            )
            assert allocation_count > 0
            summaries.append(
                {
                    "mode": mode,
                    "game_id": identifier,
                    "decisions": game.sequence,
                    "model_calls": counted.calls - calls_before,
                    "micro_kinds": sorted(micro_kinds),
                    "whole_allocations": allocation_count,
                    "terminal": True,
                    "exact_recovery": True,
                    "restore_model_calls": 0,
                    "seconds": round(time.monotonic() - started, 2),
                }
            )
            print(json.dumps(summaries[-1]), flush=True)
        result = {
            "passed": True,
            "games": summaries,
            "execution_identity": identity,
            "data_labels": ["TEST"],
            "performance_evaluation": False,
            "training": False,
        }
        (root / "verification.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps({"evidence": str(root / "verification.json"), "passed": True}), flush=True)
    finally:
        registry.close()
        client.close()


if __name__ == "__main__":
    main()
