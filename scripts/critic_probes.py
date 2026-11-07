"""Use frozen initial public probes; never use old-policy returns to score new V."""

# ruff: noqa: E402
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
import torch

from puerto_rico.rl.critic_runtime import Neural, registry
from scripts import critic_ops as ops
from scripts.critic_work import setup


def main(u):
    lease = setup("Q-probes" if u == 0 else "train", 900)
    output = {}
    for s in range(3):
        cells = {}
        for table in ("D1", "D2", "D3", "D7"):
            for i in range(4):
                row = ops.get(f"evaluation/P{s}/sample/{table}/{i:03}.json")
                for game in ops.load(row["payload"], row["sha256"]):
                    for cell, probes in game["public_probes"].items():
                        cells.setdefault(cell, {}).update(probes)
        cells = {k: {digest: v[digest] for digest in sorted(v)[:32]} for k, v in cells.items()}
        base = Neural(registry()["parents"][f"P{s}"], 0, 0).model
        models = {"P": base}
        if u:
            for arm in ("S", "D"):
                row = ops.get(f"train/{arm}/s{s}/policies/{u:04}.json")
                models[arm] = Neural(row, 0, 0).model
        summary = {}
        for cell, frames in cells.items():
            lease.check()
            values = list(frames.values())
            e = torch.from_numpy(np.stack([v["entities"] for v in values]))
            pad = torch.from_numpy(np.stack([v["padding"] for v in values]))
            mask = torch.from_numpy(np.stack([v["mask"] for v in values]))
            distributions = {}
            with torch.inference_mode():
                for name, model in models.items():
                    logits, _ = model(e, pad)
                    log = torch.log_softmax(logits.double().masked_fill(~mask, -torch.inf), -1)
                    distributions[name] = (log, log.exp())
            record = dict(count=len(values), normalized_entropy={})
            for name, (log, p) in distributions.items():
                record["normalized_entropy"][name] = float(
                    -(p * torch.where(mask, log, 0)).sum(1).div(mask.sum(1).double().log()).mean()
                )
            for front, back in [("S", "P"), ("D", "P"), ("S", "D")]:
                if front not in distributions or back not in distributions:
                    continue
                log_p, p = distributions[front]
                r, q = distributions[back]
                delta = torch.where(mask, log_p - r, 0)
                record[front + "_vs_" + back] = dict(
                    kl=float((p * delta).sum(1).mean()),
                    symmetric_kl=float((0.5 * (p - q) * delta).sum(1).mean()),
                    top1_mismatch=float((p.argmax(1) != q.argmax(1)).double().mean()),
                )
            summary[cell] = record
        output[f"P{s}"] = summary
    ops.put(
        f"diagnostics/probes/{u:04}.json",
        dict(update=u, parents=output, new_games=0, new_updates=0),
    )


if __name__ == "__main__":
    main(int(sys.argv[1]))
