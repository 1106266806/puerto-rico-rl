"""Real process-boundary qualification for the independent diagnostic evaluator."""
# ruff: noqa: E402 -- repository bootstrap precedes project imports.

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import torch
from experiment_ops.core import Deadline, checked, publish_bytes, read, sha

from puerto_rico.rl.expert_pool_p2_train import Resources, configure
from scripts.p2_diag_storage_eval import evaluate_game, manifest, model_for, put, schedule


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["export", "restore"])
    parser.add_argument("arm", choices=["A", "B"])
    args = parser.parse_args()
    configure()
    m = manifest()
    condition = f"{args.arm}_final_sample"
    spec = next(
        s for s in schedule() if s["table"] == "T2" and s["episode"] == 0 and s["seat"] == 0
    )
    resources = Resources("cuda")
    lease = Deadline(m["window"]["compute_end"] - 120, 300)
    model = model_for(m, condition, backup=args.mode == "restore")
    key = f"qualification/cold_{args.arm}"
    if args.mode == "export":
        baseline = evaluate_game(m, condition, spec, model, lease, resources)
        partial = evaluate_game(m, condition, spec, model, lease, resources, interrupt_at=13)
        if "lane" not in partial:
            raise ValueError("did not interrupt live game")
        data = io.BytesIO()
        torch.save(partial, data)
        for root in (m["primary"], m["backup"]):
            publish_bytes(Path(root) / (key + ".pt"), data.getvalue())
        fingerprint = sha(Path(m["primary"]) / (key + ".pt"))
        checked(Path(m["backup"]) / (key + ".pt"), fingerprint)
        put(m, key + "_baseline.json", dict(game=baseline, partial_sha256=fingerprint))
    else:
        row = read(Path(m["backup"]) / (key + "_baseline.json"))
        path = Path(m["backup"]) / (key + ".pt")
        checked(path, row["partial_sha256"])
        partial = torch.load(path, map_location="cpu", weights_only=False)
        game = evaluate_game(m, condition, spec, model, lease, resources, resume=partial)
        if (
            game["state_hash"] != row["game"]["state_hash"]
            or game["actions"] != row["game"]["actions"]
        ):
            raise ValueError("cold restored discrete trajectory differs")
        before = row["game"]["diagnostics"]["records"]
        after = game["diagnostics"]["records"]
        if len(before) != len(after):
            raise ValueError("transition count differs")
        for a, b in zip(before, after, strict=True):
            for k in a:
                if isinstance(a[k], float):
                    torch.testing.assert_close(
                        torch.tensor(a[k]), torch.tensor(b[k]), atol=1e-5, rtol=1e-5
                    )
                elif a[k] != b[k]:
                    raise ValueError("restored sample identity differs: " + k)
        put(
            m,
            key + "_restored.json",
            dict(
                status="PASS",
                state_hash=game["state_hash"],
                learner_transitions=len(after),
                resources=resources.check(),
                source_sha256=row["partial_sha256"],
            ),
        )
    print(json.dumps(dict(mode=args.mode, arm=args.arm, status="PASS")), flush=True)


if __name__ == "__main__":
    main()
