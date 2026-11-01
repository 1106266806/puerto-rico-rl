"""Independent qualification worlds/RNG, using the exact production game evaluator."""

# ruff: noqa: E402
from __future__ import annotations

import gc
import sys
import time
from pathlib import Path

START = time.perf_counter()
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import Deadline

from puerto_rico.rl.expert_pool_credit import TABLES, ActorCritic, evaluation_episode, seed
from puerto_rico.rl.expert_pool_credit_train import Resources, configure
from scripts.credit_evaluation import evaluate_game
from scripts.credit_ops import manifest, put
from scripts.credit_work import load, receipt


def main(condition):
    m = manifest()
    configure()
    group = condition.split("_")[0]
    model = None
    source = None
    if condition not in ("Random", "E6"):
        source = receipt(
            f"qualification/full03/{'C0S' if group == 'init' else group}",
            0 if group == "init" else 3,
        )
        state = load(source, backup=True)
        model = ActorCritic("A").to("cuda").eval()
        model.load_state_dict(state["model"], strict=True)
        del state
        gc.collect()
    resources = Resources("cuda" if model is not None else "cpu")
    for position, table in enumerate(TABLES):
        if time.time() + 420 >= m["window"]["compute_end"]:
            raise TimeoutError("qualification evaluation plus recovery cannot fit")
        start = START if position == 0 else time.perf_counter()
        lease = Deadline(m["window"]["compute_end"] - 120, 300)
        specs = []
        for seat in range(4):
            spec = evaluation_episode(table, 0, seat)
            spec.update(
                seed=seed("qualification-evaluation-game", table),
                episode=seed("qualification-evaluation-id", table),
                stream="credit/qualification-evaluation",
            )
            specs.append(spec)
        games = [evaluate_game(spec, model, condition, lease, resources) for spec in specs]
        relative = f"qualification/independent_evaluation/{condition}/{table}_payload.json"
        fingerprint = put(
            relative,
            dict(
                condition=condition,
                table=table,
                games=games,
                source=source,
                resources=resources.check(),
            ),
        )
        elapsed = time.perf_counter() - start
        if elapsed > 300:
            raise TimeoutError("independent qualification block exceeds300sec")
        put(
            f"qualification/independent_evaluation/{condition}/{table}.json",
            dict(
                status="PASS",
                payload=relative,
                sha256=fingerprint,
                seconds_with_save=time.perf_counter() - start,
                games=4,
                seed_domain="qualification-evaluation; not production",
            ),
        )
        lease.check()


if __name__ == "__main__":
    main(sys.argv[1])
