"""Check C10 public features and CPU decisions on sealed DEV actions, without fitting or rollout."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puerto_rico.core.replay import action_from_dict  # noqa: E402
from puerto_rico.rl.env import PuertoRicoEnv  # noqa: E402
from puerto_rico.server.battle_c10_frame import make_packet, public_land  # noqa: E402
from puerto_rico.server.battle_c10_worker import MEMBERS, distribution, load_models  # noqa: E402


def check(research: Path, archive: Path, weights: Path) -> None:
    """Recorded focal actions are the authority. Recompute tensors from the research encoder."""
    sys.path.insert(0, str(research / "scripts"))
    import full_evolver_policy as ref
    import torch
    from land_memory import Memory, projection
    from sprint_features import augment

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)

    class ReferencePolicy(ref.Policy):
        def __init__(self) -> None:
            super().__init__()
            self.memory = torch.nn.Linear(4, 64, bias=False)

    nets = []
    for sha in MEMBERS:
        raw = (archive / "models" / f"{sha}.pt").read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError("bad reference file")
        model = ReferencePolicy()
        state = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)
        model.load_state_dict(state["model"], strict=True)
        nets.append(model.eval())
    portable = load_models(weights)
    counts: Counter[str] = Counter()
    max_error = 0.0
    for i in range(4):
        key = f"eval/DEV/{i:04}/C10"
        receipt = json.loads((archive / f"{key}.ref").read_bytes())
        sha = receipt["sha"]
        data = (archive / "objects" / f"{sha}.gz").read_bytes()
        if (
            hashlib.sha256(data).hexdigest() != sha
            or receipt["key"] != key
            or receipt["window"] != "LAND_EXT_1218_1517_S"
        ):
            raise ValueError("bad DEV receipt")
        game = json.loads(gzip.decompress(data))
        spec = game["spec"]
        if (spec["seat"], spec["domain"], spec["index"]) != (i, "DEV", i):
            raise ValueError("unexpected DEV scenario")
        env = PuertoRicoEnv()
        env.reset(seed=spec["seed"])
        memory = Memory(projection(env.state, 0))
        original: list[int] = []
        for action in game["actions"]:
            env.action_mask()
            for action_id in ref.micro_ids(env._micro, action_from_dict(action)):
                mask = env.action_mask()
                if env.agent_selection == i:
                    original.append(action_id)
                    packet = make_packet(env, mask)
                    ids = packet["ids"]
                    if len(ids) == 1:
                        if ids != [action_id]:
                            raise ValueError("wrong forced action")
                        counts["forced"] += 1
                    else:
                        assert env.state is not None and env.state.pending_decision is not None
                        counts[env.state.pending_decision.kind.value] += 1
                        sample = augment(
                            env.state,
                            env._micro,
                            mask,
                            ids,
                            ref.encode(env.state, env._micro, mask, ids),
                        )
                        for name, tensor in zip(("x", "keys", "extra"), sample, strict=True):
                            np.testing.assert_array_equal(packet[name], tensor)
                        np.testing.assert_array_equal(packet["memory"], memory.features("C"))
                        with torch.inference_mode():
                            x, keys, extra = (torch.from_numpy(v[None]) for v in sample)
                            mem = torch.from_numpy(memory.features("C")[None])
                            scores = []
                            for net in nets:
                                hidden = net.layers(net.project(x) + net.types + net.memory(mem))
                                h = net.context(
                                    torch.cat((hidden[:, 0], hidden[:, 1], hidden[:, -1]), dim=-1)
                                )
                                choice = net.embed(keys) + net.detail(extra)
                                ctx = h[:, None, :].expand_as(choice)
                                logits = net.policy(torch.cat((choice, ctx, choice * ctx), dim=-1))
                                scores.append(logits[0, : len(ids), 0].double().softmax(0))
                            expected = torch.stack(scores).mean(0).numpy()
                        actual = distribution(portable, packet)
                        max_error = max(max_error, float(np.max(np.abs(actual - expected))))
                        if ids[expected.argmax()] != action_id or ids[actual.argmax()] != action_id:
                            raise ValueError(f"recorded C10 choice differs: {key}/{len(original)}")
                env.step(action_id)
                memory.update(projection(env.state, memory.seq))
                assert env.state is not None
                np.testing.assert_array_equal(public_land(env.state), memory.features("C"))
        if original != game["focal_ids"] or not env.done:
            raise ValueError("sealed DEV decision sequence differs")
        print(key, len(original), "recorded focal actions", memory.shuffles, "reshuffles")
    if max_error > 1e-5:
        raise ValueError("unexpected FP32 numerical drift")
    print(dict(counts), "max probability error", max_error)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("research", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("weights", type=Path)
    args = parser.parse_args()
    check(args.research, args.archive, args.weights)
