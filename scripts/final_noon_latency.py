"""CPU inference only. Reconstruct the first divergent Mayor state in DEV pairs."""

import json
from time import perf_counter_ns

import numpy as np
import torch

from final_noon_audit import DEV, ROOT, Path, action_from_dict, apply_action, new_game, read
from run_n08y_role_training import screen


def measure():
    torch.set_num_threads(1)
    screen.resources()
    policy = screen.FrozenN08Y(screen.BACKUP / screen.ASSET_NAME)
    timings = {"A": [], "Y": []}
    for table in ("T_S", "T_X", "T_E", "T_E6"):
        for index in range(6):
            for x in read(Path(DEV, "dev", table, f"seed{index:02d}.json.gz"))["scenes"]:
                diff = x["first_differences"]["Y"]
                if not diff:
                    continue
                state = new_game(seed=x["A"]["spec"]["seed"])
                for action in x["A"]["actions"][: diff["semantic_index"]]:
                    apply_action(state, action_from_dict(action))
                env = screen.ReplayEnv(state.config)
                env.state = state
                seat = x["seat"]
                if env.agent_selection != seat or diff["category"] != "mayor":
                    raise ValueError("unmatched historical decision")
                inputs = env.observe(seat), state.pending_decision, env.action_mask()
                methods = {"A": policy.policies[0].act, "Y": policy.choose}
                for method in methods.values():
                    method(*inputs)
                for r in range(10):
                    for a in "AY" if r % 2 else "YA":
                        start = perf_counter_ns()
                        answer = methods[a](*inputs)
                        timings[a].append((perf_counter_ns() - start) / 1e6)
                        if not inputs[-1][answer]:
                            raise ValueError("illegal")
    return {
        a: dict(calls=len(t), milliseconds=np.percentile(t, [50, 95]).tolist())
        for a, t in timings.items()
    }


if __name__ == "__main__":
    results = measure()
    (ROOT / "reports/evidence/report296_latency.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8"
    )
    print(results)
