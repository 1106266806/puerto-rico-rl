"""Explicit-source continuation and hybrid evaluation; immutable parent computation."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import ast
import copy
import gc
import gzip
import hashlib
import inspect
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

BOOT = time.perf_counter()
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
import numpy as np
import torch
from experiment_ops.core import Deadline, checked, copy_verified, io, read, sha

from puerto_rico.rl import expert_pool_credit_train as original
from puerto_rico.rl.expert_pool_credit import (
    TABLES,
    ActorCritic,
    evaluation_episode,
)
from puerto_rico.rl.expert_pool_credit import (
    seed as old_seed,
)
from scripts import credit_work as parent
from scripts.credit_evaluation import EvaluationLane as Lane
from scripts.followup_ops import CONTROL, check_freeze, get, manifest, put
from scripts.p2_transactions import fingerprint
from scripts.qualify_expert_pool_p2 import equal


def seed(*labels: Any) -> Any:
    return (
        int.from_bytes(
            hashlib.sha256(
                json.dumps(
                    ["EXPERT_POOL_CREDIT_FOLLOWUP_01", 9500000, *labels], separators=(",", ":")
                ).encode()
            ).digest()[:4],
            "big",
        )
        & 0x7FFFFFFF
    )


def trainer_unit() -> Any:
    tree = ast.parse(inspect.getsource(original.Trainer))
    assert isinstance(tree.body[0], ast.ClassDef)
    node = copy.deepcopy(
        next(n for n in tree.body[0].body if isinstance(n, ast.FunctionDef) and n.name == "_unit")
    )
    matches = []
    for item in ast.walk(node):
        if (
            isinstance(item, ast.Compare)
            and len(item.comparators) == 1
            and isinstance(item.comparators[0], ast.Tuple)
        ):
            values = item.comparators[0].elts
            if all(isinstance(x, ast.Constant) for x in values) and [
                x.value for x in values if isinstance(x, ast.Constant)
            ] == [
                1,
                32,
                64,
            ]:
                matches.append(item)
    if len(matches) != 1:
        raise ValueError("unexpected frozen logger selector")
    comparison = matches[0]
    assert isinstance(comparison.comparators[0], ast.Tuple)
    comparison.comparators[0].elts = [ast.Constant(96), ast.Constant(128)]

    # Force the same observer on the real qualification minibatch without changing update IDs.
    class Replace(ast.NodeTransformer):
        def visit_Compare(self, node: Any) -> Any:
            if node is comparison:
                return ast.BoolOp(
                    op=ast.Or(),
                    values=[
                        node,
                        ast.Attribute(
                            value=ast.Name(id="self", ctx=ast.Load()),
                            attr="qualification_logging",
                            ctx=ast.Load(),
                        ),
                    ],
                )
            return self.generic_visit(node)

    node = Replace().visit(node)
    namespace = dict(vars(original))
    exec(
        compile(
            ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])),
            "<followup-observer-selector>",
            "exec",
        ),
        namespace,
    )
    return namespace["_unit"]


class Trainer(original.Trainer):  # type: ignore[misc]  # Frozen base is Any under follow-imports=skip.
    qualification_logging = False
    _unit = trainer_unit()


def calculation_identity() -> Any:
    names = ["scripts/followup_work.py", "scripts/followup_ops.py"]
    return hashlib.sha256(
        json.dumps(
            dict(parent=parent.source_identity(), overlay={n: sha(ROOT / n) for n in names}),
            sort_keys=True,
        ).encode()
    ).hexdigest()


def source(group: Any, backup: Any = False) -> Any:
    row = manifest()["sources"].get(group) or parent.receipt(group, 64)
    state = parent.load(row, backup=backup)  # Original identity checks remain mandatory.
    if state["updates"] != 64 or state["group"] != group or state["partial"]:
        raise ValueError("source is not the complete original 64 endpoint")
    return state


def load(row: Any, backup: Any = False) -> Any:
    m = manifest()
    path = Path(m["backup" if backup else "primary"]) / row["checkpoint"]
    checked(path, row["checkpoint_sha256"])
    with gzip.open(io(path), "rb") as f:
        payload = torch.load(f, map_location="cpu", weights_only=False)
    if (
        payload["manifest_sha256"] != sha(CONTROL / "manifest.json")
        or payload["calculation_identity"] != calculation_identity()
    ):
        raise ValueError("followup checkpoint identity mismatch")
    if (
        payload["parent_checkpoint_sha256"]
        != m["sources"][payload["state"]["group"]]["checkpoint_sha256"]
    ):
        raise ValueError("parent mapping mismatch")
    return payload["state"]


def chain(run: Any) -> Any:
    root = io(Path(manifest()["primary"]) / f"runs/{run}/receipts")
    previous = None
    rows = []
    for index, path in enumerate(sorted(root.glob("*.json")), 64):
        row = get(f"runs/{run}/receipts/{path.name}")
        if (
            path.name != f"{index:04}.json"
            or row["updates"] != index
            or row["previous_sha256"] != previous
            or row["samples"] != index * 2048
        ):
            raise ValueError("followup committed chain gap")
        previous = sha(path)
        rows.append(row)
    return rows


def save(run: Any, state: Any, metrics: Any, progress: Any = False) -> Any:
    rows = chain(run)
    old = rows[-1] if rows else None
    u = state["updates"]
    if not progress and u != (64 if old is None else old["updates"] + 1):
        if old and u == old["updates"] and fingerprint(state) == old["state_fingerprint"]:
            return old
        raise ValueError("conflicting/nonconsecutive update")
    if progress and (not old or old["updates"] != u):
        raise ValueError("progress cursor mismatch")
    rel = f"runs/{run}/checkpoints/{u:04}_{uuid.uuid4().hex}.pt.gz"
    m = manifest()
    path = io(Path(m["primary"]) / rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".pending")
    with pending.open("xb") as f:
        with gzip.GzipFile(fileobj=f, mode="wb", mtime=0, compresslevel=1) as z:
            torch.save(
                dict(
                    manifest_sha256=sha(CONTROL / "manifest.json"),
                    calculation_identity=calculation_identity(),
                    parent_checkpoint_sha256=m["sources"][state["group"]]["checkpoint_sha256"],
                    state=state,
                ),
                z,
            )
        f.flush()
        os.fsync(f.fileno())
    os.link(pending, path)
    pending.unlink()
    copy_verified(path, Path(m["backup"]) / rel)
    row = dict(
        run=run,
        group=state["group"],
        updates=u,
        samples=u * 2048,
        new_samples=(u - 64) * 2048,
        checkpoint=rel,
        checkpoint_sha256=sha(path),
        state_fingerprint=fingerprint(state),
        previous_sha256=None
        if old is None
        else sha(Path(m["primary"]) / f"runs/{run}/receipts/{old['updates']:04}.json"),
        metrics=metrics,
        at=time.time(),
    )
    put(
        f"runs/{run}/"
        + (f"progress/{uuid.uuid4().hex}.json" if progress else f"receipts/{u:04}.json"),
        row,
    )
    return row


def train(group: Any, variant: Any = "production") -> Any:
    qualification = variant != "production"
    run = f"qualification/{group}/" + variant if qualification else group
    rows = chain(run)
    m = manifest()
    expected = None
    if variant in ("cold", "logger", "resume_collection", "resume_optimization"):
        expected = load(get(f"runs/qualification/{group}/base/receipts/0065.json"), backup=True)
    if variant.startswith("resume_"):
        original_run = f"qualification/{group}/stop_" + variant.split("_", 1)[1]
        paths = sorted(io(Path(m["backup"]) / f"runs/{original_run}/progress").glob("*.json"))
        if len(paths) != 1:
            raise ValueError("partial attempt ambiguous")
        state = load(read(paths[0]), backup=True)
    else:
        state = (
            load(rows[-1], backup=qualification) if rows else source(group, backup=qualification)
        )
    start = BOOT
    trainer = Trainer(
        "A",
        state["run_seed"],
        Path(m["expert_backup"] if qualification else m["experts"]),
        saved=state,
        group=group,
        diagnostics=variant != "base",
    )
    trainer.qualification_logging = variant == "logger"
    try:
        if not rows:
            if variant.startswith("resume_"):
                initial = source(group, backup=True)
                save(run, initial, dict(source=True))
                del initial
            else:
                equal(state, trainer.snapshot())
                save(
                    run,
                    state,
                    dict(
                        source=True,
                        parent_checkpoint_sha256=m["sources"][group]["checkpoint_sha256"],
                    ),
                )
        del state
        gc.collect()

        def progress(snapshot: Any, reason: Any) -> Any:
            if reason == "INTERRUPTED":
                save(run, snapshot, dict(reason=reason), True)

        def interrupt(phase: Any, index: Any) -> Any:
            location = variant.removeprefix("stop_")
            if (
                variant.startswith("stop_")
                and phase == location
                and index == (137 if phase == "collection" else 7)
            ):
                raise InterruptedError("intentional followup recovery fixture")

        target = 65 if qualification else 128
        while trainer.updates < target:
            if time.time() + 720 >= m["window"]["compute_end"]:
                raise TimeoutError("full update does not fit")
            unit = time.perf_counter() if trainer.updates > 64 else start
            metrics = trainer.unit(
                Deadline(m["window"]["compute_end"] - 120, 600),
                progress=progress,
                interrupt=interrupt,
            )
            snapshot = trainer.snapshot()
            if expected is not None:
                equal(expected, snapshot)
                base = get(f"runs/qualification/{group}/base/receipts/0065.json")
                if metrics["trace_sha256"] != base["metrics"]["trace_sha256"]:
                    raise ValueError("recovery trace differs")
            row = save(run, snapshot, metrics)
            del snapshot
            elapsed = time.perf_counter() - unit
            if elapsed > 600:
                raise TimeoutError("complete unit >600sec")
            put(
                f"timing/{run}/{trainer.updates:04}.json",
                dict(
                    seconds_with_save=elapsed,
                    checkpoint_sha256=row["checkpoint_sha256"],
                    startup_included=trainer.updates == 65,
                ),
            )
            print(f"COMMITTED {run} {trainer.updates} {elapsed:.3f}", flush=True)
        if qualification:
            put(
                f"qualification/train_{group}_{variant}.json",
                dict(
                    status="PASS",
                    variant=variant,
                    resources=trainer.resources.check(),
                    at=time.time(),
                ),
            )
    except InterruptedError:
        if not variant.startswith("stop_"):
            raise
        put(
            f"qualification/train_{group}_{variant}.json",
            dict(
                status="INJECTED", partial=len(trainer.partial), phase=trainer.phase, at=time.time()
            ),
        )
    finally:
        trainer.close()


def probabilities(logits: Any, mask: Any) -> Any:
    legal = logits[mask]
    dist = torch.distributions.Categorical(logits=legal)
    forced = len(legal) == 1
    ordered = legal.sort(descending=True).values
    gap = None if forced else float(ordered[0] - ordered[1])
    return dict(
        pmax=float(dist.probs.max()),
        top2_gap=gap,
        exact_tie=None if forced else gap == 0,
        near_tie=None if forced else gap is not None and gap <= 1e-5,
        entropy=float(dist.entropy()),
        normalized_entropy=None if forced else float(dist.entropy()) / np.log(len(legal)),
        forced=forced,
    )


def choose(logits: Any, mask: Any, mode: Any, decision: Any, generator: Any) -> Any:
    if mode not in ("argmax", "sample", "H_role", "H_other"):
        raise ValueError("unknown evaluation mode")
    masked = logits.masked_fill(~mask, -torch.inf)
    candidate = int(torch.multinomial(torch.softmax(masked, -1), 1, generator=generator))
    use = (
        mode == "sample"
        or (mode == "H_role" and decision == "choose_role")
        or (mode == "H_other" and decision != "choose_role")
    )
    return candidate if use else int(masked.argmax())


def episode(table: Any, index: Any, seat: Any, fresh: Any) -> Any:
    spec = evaluation_episode(table, index, seat)
    if fresh:
        spec.update(seed=seed("eval-game", table, index), stream="credit-followup/evaluation")
    return spec


def game(spec: Any, model: Any, mode: Any, lease: Any, resources: Any, recorded: Any = None) -> Any:
    lane = Lane(Path(manifest()["experts"]), spec)
    fresh = spec["stream"] == "credit-followup/evaluation"
    generator = torch.Generator(device="cuda").manual_seed(
        (seed if fresh else old_seed)("eval-focal", spec["table"], spec["episode"], spec["seat"])
    )
    records: list[dict[str, Any]] = []
    while not lane.env.done:
        lease.check()
        if len(records) % 32 == 0:
            resources.check()
        f = lane.frame()
        legal = np.flatnonzero(f["mask"])
        mask = torch.as_tensor(f["mask"], device="cuda")
        with torch.inference_mode():
            logits, value = model(
                torch.as_tensor(f["entities"][None], device="cuda"),
                torch.as_tensor(f["padding"][None], device="cuda"),
            )
            if not torch.isfinite(logits).all() or not torch.isfinite(value).all():
                raise FloatingPointError("nonfinite policy")
            diag = probabilities(logits[0], mask)
            a = choose(logits[0], mask, mode, f["decision"], generator)
        if recorded is not None:
            old = recorded["diagnostics"]["records"][len(records)]
            if (old["action"], old["decision"], old["micro"], old["legal"]) != (
                a,
                f["decision"],
                f["micro_index"],
                legal.tolist(),
            ):
                raise ValueError("old pure trajectory differs")
        reward, done = lane.transition(a)
        records.append(
            dict(
                decision=f["decision"],
                decision_uid=f["decision_uid"],
                micro=f["micro_index"],
                legal=legal.tolist(),
                action=a,
                greedy_action=int(logits[0].masked_fill(~mask, -torch.inf).argmax()),
                value=float(value[0]),
                reward=reward,
                semantic_commit=lane.last_semantic_commit,
                **diag,
            )
        )
    result = lane.result()
    result["diagnostics"] = dict(
        records=records,
        rng_end_sha256=hashlib.sha256(generator.get_state().cpu().numpy().tobytes()).hexdigest(),
    )
    if recorded is not None and (
        result["actions"] != recorded["actions"] or result["state_hash"] != recorded["state_hash"]
    ):
        raise ValueError("pure replay differs")
    return result


def evaluate(group: Any, update: Any, mode: Any, stage: Any, qualification: Any = False) -> Any:
    original.configure()
    m = manifest()
    begin = BOOT
    state = (
        source(group, backup=qualification)
        if update == 64
        else load(get(f"runs/{group}/receipts/{update:04}.json"), backup=qualification)
    )
    model = ActorCritic("A").to("cuda").eval()
    model.load_state_dict(state["model"], strict=True)
    del state
    gc.collect()
    resources = original.Resources("cuda")
    fresh = stage == "F3"
    condition = f"{group}_{update}_{mode}"
    for table in TABLES:
        if stage == "equivalence" and table not in TABLES[:6]:
            continue
        for index in range(4):
            unit = f"{stage}/{condition}/{table}/{index:02}"
            if get(f"eval/{unit}.json"):
                continue
            if qualification and stage != "equivalence" and index != 0:
                continue
            if time.time() + 420 >= m["window"]["compute_end"]:
                raise TimeoutError("eval cutoff reservation")
            lease = Deadline(m["window"]["compute_end"] - 120, 300)
            started = begin if table == "T1" and index == 0 else time.perf_counter()
            old = None
            if stage == "equivalence":
                row = parent.get(f"eval/{group}_{mode}/{table}/{index:02}.json")
                path = Path(parent.manifest()["primary"]) / row["payload"]
                checked(path, row["sha256"])
                old = read(path)
            games = [
                game(
                    episode(table, index, seat, fresh),
                    model,
                    mode,
                    lease,
                    resources,
                    None if old is None else old["games"][seat],
                )
                for seat in range(4)
            ]
            rel = f"attempts/{unit}/{uuid.uuid4().hex}.json"
            digest = put(
                rel,
                dict(
                    group=group,
                    update=update,
                    mode=mode,
                    stage=stage,
                    games=games,
                    resources=resources.check(),
                    source_sha256=m["sources"][group]["checkpoint_sha256"]
                    if update == 64
                    else get(f"runs/{group}/receipts/{update:04}.json")["checkpoint_sha256"],
                ),
            )
            seconds = time.perf_counter() - started
            if seconds > 300:
                raise TimeoutError("complete eval block >300sec")
            put(
                f"eval/{unit}.json",
                dict(payload=rel, sha256=digest, seconds_with_save=seconds, games=4),
            )
            print(f"EVAL {unit} {seconds:.3f}", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["train", "qual_train", "eval", "qual_eval"])
    p.add_argument("group", choices=["C0M", "C1M", "C0S", "C1S"])
    p.add_argument("--variant", default="base")
    p.add_argument("--update", type=int, choices=[64, 128], default=64)
    p.add_argument("--policy", choices=["argmax", "sample", "H_role", "H_other"], default="sample")
    p.add_argument("--stage", choices=["F1", "F3", "equivalence", "qualification"], default="F1")
    p.add_argument("--checkpoint")
    p.add_argument("--sha256")
    p.add_argument("--output")
    a = p.parse_args()
    if a.checkpoint or a.sha256 or a.output:
        if not all((a.checkpoint, a.sha256, a.output)):
            raise ValueError("explicit input tuple incomplete")
        expected = (
            (manifest()["sources"].get(a.group) or parent.receipt(a.group, 64))
            if a.update == 64
            else get(f"runs/{a.group}/receipts/{a.update:04}.json")
        )
        root = parent.manifest()["primary"] if a.update == 64 else manifest()["primary"]
        if (
            Path(a.checkpoint).resolve() != Path(root, expected["checkpoint"]).resolve()
            or a.sha256 != expected["checkpoint_sha256"]
            or Path(a.output).resolve() != Path(manifest()["primary"]).resolve()
        ):
            raise ValueError("explicit checkpoint/output identity mismatch")
    if a.mode in ("train", "eval"):
        check_freeze()
        admission = read(CONTROL / "production_admission.json")
        if admission["status"] != "PASS" or admission["execution_sha256"] != sha(
            CONTROL / "execution.json"
        ):
            raise ValueError("production not admitted")
        if not a.checkpoint:
            raise ValueError("production requires explicit checkpoint/SHA/output")
    if a.mode.endswith("train"):
        train(a.group, a.variant if a.mode == "qual_train" else "production")
    else:
        evaluate(a.group, a.update, a.policy, a.stage, a.mode == "qual_eval")
