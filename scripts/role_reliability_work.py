"""Frozen H_role continuations using preserved native roots and a separate RNG domain."""

# ruff: noqa: E402
from __future__ import annotations

import copy
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import torch
from experiment_ops.core import Deadline, encoded
from experiment_ops.native import register

from puerto_rico.rl.expert_pool_credit_train import Resources, configure
from scripts import role_reliability_ops as ops
from scripts import role_value_work as old
from scripts.followup_work import choose
from scripts.role_diag_work import frame_fingerprint
from scripts.role_ident_replay import replay
from scripts.role_value_ops import manifest


def branch(domain: str, table: str, index: int, seat: int) -> None:
    register(ops.CONTROL)
    ops.freeze_check()
    expected = [(t, 0, 0) for t in ops.TABLES] if domain == "Q" else ops.selected()
    if domain not in ("A", "Q") or (table, index, seat) not in expected:
        raise ValueError("outside fixed sample")
    start = time.perf_counter()
    configure()
    m, resource = old.model(), Resources("cuda")
    lease = Deadline(ops.cutoff("07:30") - 120, 300)
    root = ops.load_root(domain, table, index, seat)
    before = old.policy_digest(m)
    records = []

    def one(action: int, rep: int, backup: bool = True) -> Any:
        source = root if backup else ops.load_root(domain, table, index, seat, backup=False)
        lane = old.RoleLane.restore(Path(manifest()["experts"]), copy.deepcopy(source["snapshot"]))
        frame = lane.frame()
        if frame_fingerprint(frame) != root["input_sha256"]:
            raise ValueError("root public fingerprint mismatch")
        if frame["decision"] != "choose_role" or not frame["mask"][action]:
            raise ValueError("root intervention illegal")
        rng = torch.Generator(device="cuda").manual_seed(ops.seed(domain, table, index, seat, rep))
        logits, hidden = old.output(m, frame)
        if (
            int(
                logits.masked_fill(
                    ~torch.as_tensor(frame["mask"], device="cuda"), -torch.inf
                ).argmax()
            )
            != root["greedy"]
        ):
            raise ValueError("root greedy changed")
        if not torch.allclose(
            hidden, torch.tensor(root["hidden"], device="cuda"), atol=1e-5, rtol=1e-5
        ):
            raise ValueError("root representation changed")
        choose(logits, torch.as_tensor(frame["mask"], device="cuda"), "H_role", "choose_role", rng)
        lane.transition(action)
        result = ops.canonical_game(old.play(lane, m, "H_role", rng, lease, resource))
        # A separate engine path checks every saved semantic action and terminal outcome.
        replay(result, root, action, lease.check)
        return result

    for rep in range(4):
        for action in root["legal"]:
            lease.check()
            records.append(dict(repeat=rep, role=action, game=one(action, rep)))
    if domain == "Q" and encoded(one(root["legal"][0], 0, backup=False)) != encoded(
        records[0]["game"]
    ):
        raise ValueError("independent replica cold continuation mismatch")
    if before != old.policy_digest(m):
        raise ValueError("frozen policy modified")
    value = dict(
        domain=domain,
        table=table,
        index=index,
        seat=seat,
        legal=root["legal"],
        records=records,
        root_input_sha256=root["input_sha256"],
        model_digest=before,
        resources=resource.check(),
        independent_semantic_replays=len(records),
        cold_repeat_verified=domain == "Q",
        supervised_updates=0,
        ppo_updates=0,
    )
    ops.commit(ops.relative(domain, table, index, seat), value, time.perf_counter() - start)
    print(
        "COMMITTED",
        domain,
        table,
        index,
        seat,
        len(records),
        time.perf_counter() - start,
        flush=True,
    )


if __name__ == "__main__":
    branch(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
