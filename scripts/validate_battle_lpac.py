"""Small CPU-only admission check for the real LPAC F21 worker; no training."""

from __future__ import annotations

import ctypes
import json
import os
from copy import deepcopy

for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[variable] = "1"
os.environ["CUDA_VISIBLE_DEVICES"] = ""


def main() -> None:
    from puerto_rico.server.windows_lpac import _api

    kernel, _, _ = _api()
    kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    if not kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000):
        raise OSError("below-normal priority unavailable")
    affinity, available = ctypes.c_size_t(), ctypes.c_size_t()
    if not kernel.GetProcessAffinityMask(
        kernel.GetCurrentProcess(), ctypes.byref(affinity), ctypes.byref(available)
    ):
        raise OSError("cannot inspect CPU affinity")
    kernel.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    if not kernel.SetProcessAffinityMask(
        kernel.GetCurrentProcess(), affinity.value & -affinity.value
    ):
        raise OSError("cannot limit to one CPU")

    from puerto_rico.rl.env import PuertoRicoEnv
    from puerto_rico.server.model_registry import ModelRegistry, inference_packet

    registry = ModelRegistry()
    provider = registry.resolve()
    env = PuertoRicoEnv()
    env.reset(seed=4921)
    print("Starting verified LPAC inference", flush=True)
    try:
        first = provider.act(env.observe(env.agent_selection), env.action_mask())
        print(f"First legal isolated action: {first}", flush=True)
        # The reference loads only the separately exported state_dict, never an experiment.
        import torch

        from puerto_rico.rl.crossplay import PPOModelPolicy
        from puerto_rico.rl.ppo import PPOConfig, build_policy, configure_torch_threads

        configure_torch_threads(1)
        model = build_policy(PPOConfig(hidden_dims=(128, 128)))
        weights = provider.registration.package / "assets" / "weights.pt"
        model.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
        reference = PPOModelPolicy(model, "cpu")
        cases = []
        saw_micro = False
        for step in range(32):
            obs, mask = env.observe(env.agent_selection), env.action_mask()
            if step < 8 or (env._micro is not None and not saw_micro):
                isolated = provider.act(obs, mask)
                expected = reference.act(obs, None, mask)
                assert isolated == expected and mask[isolated]
                changed = deepcopy(env)
                changed.state.seed = 81913
                changed.state.rng.seed(9091)
                changed.state.plantation_deck.reverse()
                changed_obs = changed.observe(changed.agent_selection)
                assert inference_packet(obs, mask) == inference_packet(
                    changed_obs, changed.action_mask()
                )
                hidden_action = provider.act(changed_obs, changed.action_mask())
                assert hidden_action == isolated
                cases.append(
                    {
                        "step": step,
                        "decision_kind": env.state.pending_decision.kind.value,
                        "micro": env._micro is not None,
                        "action": isolated,
                        "reference_equal": True,
                        "hidden_pair_equal": True,
                    }
                )
                saw_micro |= env._micro is not None
            legal = [index for index, allowed in enumerate(mask) if allowed]
            # Prefer Mayor as a role when available, then first legal bounded micro actions.
            chosen = 1 if step == 0 and mask[1] else legal[0]
            env.step(chosen)
            if saw_micro and step >= 8:
                break
        assert saw_micro, "validation must exercise a composite micro decision"
        output = provider.registration.package.parent / "lpac-inference-validation.json"
        result = {
            "identity": provider.identity(),
            "isolation": provider.isolation_evidence,
            "cases": cases,
            "torch_threads": torch.get_num_threads(),
            "torch_interop_threads": torch.get_num_interop_threads(),
            "no_training": True,
            "passed": True,
        }
        output.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(
            json.dumps(
                {"passed": True, "cases": len(cases), "micro": saw_micro, "evidence": str(output)}
            ),
            flush=True,
        )
    finally:
        registry.close()


if __name__ == "__main__":
    main()
