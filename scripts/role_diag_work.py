"""Inference-only state bank and paired hybrid evaluation; no optimizer is constructed."""

# ruff: noqa: E402
from __future__ import annotations

import gc
import hashlib
import sys
import time
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
import torch
from experiment_ops.core import Deadline, checked, encoded, sha

from scripts import followup_work as work
from scripts.followup_fresh_eval import FreshLane
from scripts.role_diag_ops import (
    CONDITIONS,
    TABLES,
    check_freeze,
    cutoff,
    get,
    manifest,
    old_block,
    put,
)


def load_model(condition: str) -> Any:
    row = manifest()["sources"][condition]
    for path in row["paths"].values():
        checked(Path(path), row["sha256"])
    group, update = condition.split("_")
    state = (
        work.source(group, backup=True)
        if update == "64"
        else work.load(work.get(f"runs/{group}/receipts/0128.json"), backup=True)
    )
    if (state["group"], state["updates"], state["kind"]) != (group, int(update), "A") or state[
        "partial"
    ]:
        raise ValueError("model endpoint mismatch")
    model = work.ActorCritic("A").to("cuda").eval()
    model.load_state_dict(state["model"], strict=True)
    for p in model.parameters():
        p.requires_grad_(False)
    del state
    gc.collect()
    return model


def game(spec: Any, model: Any, mode: str, lease: Any, resources: Any, recorded: Any = None) -> Any:
    # Clone globals instead of mutating frozen functions or inheriting expired output gates.
    fn = types.FunctionType(
        work.game.__code__,
        {**vars(work), "Lane": FreshLane, "manifest": manifest},
        "role_diagnostic_game",
        work.game.__defaults__,
    )
    result = fn(spec, model, mode, lease, resources, recorded)
    if recorded is not None:
        if result["diagnostics"]["rng_end_sha256"] != recorded["diagnostics"]["rng_end_sha256"]:
            raise ValueError("pure focal RNG differs")
        for a, b in zip(
            result["diagnostics"]["records"], recorded["diagnostics"]["records"], strict=True
        ):
            for key in ("decision_uid", "semantic_commit", "greedy_action", "forced"):
                if encoded(dict(v=a[key])) != encoded(dict(v=b[key])):
                    raise ValueError("pure discrete record differs: " + key)
            for key in ("value", "pmax", "entropy", "normalized_entropy", "top2_gap"):
                if a[key] is not None and not np.isclose(a[key], b[key], atol=1e-5, rtol=1e-5):
                    raise ValueError("pure numeric record differs: " + key)
    return result


def block(mode: str, table: str, index: int, qualification: bool) -> None:
    begin = time.perf_counter()
    check_freeze()
    if time.time() + 420 >= cutoff("11:20"):
        raise TimeoutError("complete block and recovery reservation")
    work.original.configure()
    model = load_model("C1M_128")
    resources = work.original.Resources("cuda")
    lease = Deadline(cutoff("11:20") - 120, 300)
    old = old_block("C1M_128", mode, table, index)["data"] if mode in ("argmax", "sample") else None
    games = []
    for seat in range(4):
        spec = work.episode(table, index, seat, True)
        games.append(
            game(spec, model, mode, lease, resources, None if old is None else old["games"][seat])
        )
    category = "qualification" if qualification else "production"
    rel = f"{category}/{mode}/{table}/{index:02}.json"
    value = dict(
        mode=mode,
        table=table,
        index=index,
        games=games,
        source=manifest()["sources"]["C1M_128"],
        resources=resources.check(),
        new_training_steps=0,
        optimizer_updates=0,
    )
    digest = put(rel, value)
    seconds = time.perf_counter() - begin
    if seconds > 300:
        raise TimeoutError("complete block exceeds 300sec")
    put(
        f"receipts/{rel}",
        dict(
            payload=rel,
            sha256=digest,
            seconds_with_save=time.perf_counter() - begin,
            games=4,
            resources=resources.check(),
        ),
    )
    print(f"BLOCK {category} {mode} {table} {index} {seconds:.3f}s", flush=True)


def output(model: Any, f: Any) -> dict[str, Any]:
    with torch.inference_mode():
        logits, value = model(
            torch.as_tensor(f["entities"][None], device="cuda"),
            torch.as_tensor(f["padding"][None], device="cuda"),
        )
        if not torch.isfinite(logits).all() or not torch.isfinite(value).all():
            raise FloatingPointError("nonfinite state-bank policy")
        mask = torch.as_tensor(f["mask"], device="cuda")
        probs = torch.softmax(logits[0].masked_fill(~mask, -torch.inf), -1)
        ordered = probs[mask].sort(descending=True).values
        return dict(
            probabilities={str(int(i)): float(probs[i]) for i in np.flatnonzero(f["mask"])},
            greedy=int(probs.argmax()),
            probability_gap=float(ordered[0] - ordered[1]),
            value=float(value[0]),
            **work.probabilities(logits[0], mask),
        )


def frame_fingerprint(f: Any) -> str:
    h = hashlib.sha256()
    for key in ("entities", "padding", "mask"):
        a = np.ascontiguousarray(f[key])
        h.update(str((key, a.dtype.str, a.shape)).encode())
        h.update(a.tobytes())
    return h.hexdigest()


def same_terminal(result: Any, recorded: Any) -> bool:
    """Compare canonical wire values, including JSON's string conversion of score keys."""
    return all(
        encoded(dict(v=result[k])) == encoded(dict(v=recorded[k]))
        for k in ("actions", "state_hash", "scores", "ranking_groups")
    )


def state_bank() -> None:
    check_freeze()
    work.original.configure()
    models = {c: load_model(c) for c in CONDITIONS}
    resources = work.original.Resources("cuda")
    selection = get("control/state_selection.json")
    rows = []
    for number, s in enumerate(selection["rows"]):
        lease = Deadline(cutoff("11:20") - 120, 300)
        old = old_block(s["condition"], "sample", s["table"], s["index"])
        if old["receipt"]["sha256"] != s["payload_sha256"]:
            raise ValueError("selected payload changed")
        recorded = old["data"]["games"][s["seat"]]
        lane = FreshLane(Path(manifest()["experts"]), recorded["spec"])
        for j, r in enumerate(recorded["diagnostics"]["records"]):
            lease.check()
            f = lane.frame()
            if (
                f["decision"],
                f["micro_index"],
                np.flatnonzero(f["mask"]).tolist(),
                list(f["decision_uid"]),
            ) != (r["decision"], r["micro"], r["legal"], r["decision_uid"]):
                raise ValueError("state bank focal trajectory mismatch")
            if j in s["records"]:
                fingerprint = frame_fingerprint(f)
                if fingerprint != frame_fingerprint(lane.frame()):
                    raise ValueError("repeated observation extraction differs")
                state = lane.env.state
                deck = state.plantation_deck[:]
                secrets = [p.secret_vp for p in state.players]
                try:
                    state.plantation_deck.reverse()
                    for seat, p in enumerate(state.players):
                        if seat != lane.seat:
                            p.secret_vp += 101
                    if fingerprint != frame_fingerprint(lane.frame()):
                        raise ValueError("hidden data reached observation")
                finally:
                    state.plantation_deck[:] = deck
                    for p, secret in zip(state.players, secrets, strict=True):
                        p.secret_vp = secret
                outputs = {c: output(m, f) for c, m in models.items()}
                source = outputs[s["condition"]]
                if source["greedy"] != r["greedy_action"]:
                    raise ValueError("source greedy differs on reconstructed input")
                for key in ("value", "pmax", "entropy", "normalized_entropy", "top2_gap"):
                    if not np.isclose(source[key], r[key], atol=1e-5, rtol=1e-5):
                        raise ValueError("source numeric diagnostic differs: " + key)
                p = state.players[lane.seat]
                rows.append(
                    dict(
                        **s,
                        record=j,
                        input_sha256=fingerprint,
                        entities=f["entities"].tolist(),
                        padding=f["padding"].tolist(),
                        mask=f["mask"].tolist(),
                        context=dict(
                            doubloons=p.doubloons,
                            goods={str(k): v for k, v in p.goods.items()},
                            buildings=len(p.buildings),
                            city_spaces=p.city_spaces_used,
                        ),
                        outputs=outputs,
                    )
                )
            if r["action"] not in np.flatnonzero(f["mask"]):
                raise ValueError("illegal inherited focal action")
            reward, done = lane.transition(r["action"])
            if lane.last_semantic_commit != r["semantic_commit"] or reward != r["reward"]:
                raise ValueError("inherited reward/commit differs")
            if done != (j == len(recorded["diagnostics"]["records"]) - 1):
                raise ValueError("inherited terminal cursor differs")
        result = lane.result()
        if not same_terminal(result, recorded):
            raise ValueError("reconstructed full trajectory differs")
        resources.check()
        print(f"BANK {number + 1}/96", flush=True)
    if len(rows) != 192:
        raise ValueError("state count differs")
    put(
        "analysis/state_bank.json",
        dict(
            states=rows,
            state_count=192,
            model_inferences=768,
            historical_trajectories_reconstructed=96,
            resources=resources.check(),
            selection_sha256=sha(Path(manifest()["primary"]) / "control/state_selection.json"),
            hidden_isolation="PASS",
            repeated_extraction="PASS",
            new_training_steps=0,
            optimizer_updates=0,
        ),
    )


if __name__ == "__main__":
    if sys.argv[1] == "bank":
        state_bank()
    else:
        _, _, mode, table, index, category = sys.argv
        if mode not in ("argmax", "sample", "H_role", "H_other") or table not in TABLES:
            raise ValueError("unknown mode/table")
        block(mode, table, int(index), category == "qualification")
