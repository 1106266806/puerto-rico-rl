"""Read-only label/loss/gradient diagnosis of the fixed-budget private failure."""

# ruff: noqa: E402 -- standalone diagnostic bootstrap.
from __future__ import annotations

import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import numpy as np
import torch
from experiment_ops.native import register

from scripts import e6_student_rev02_ops as ops
from scripts.e6_student_data import parent_model
from scripts.e6_student_learning import Learner, backward_chunk, prepare_chunk, rows
from scripts.e6_student_qualification import dataset
from scripts.p2_transactions import fingerprint


def main() -> None:
    register(ops.CONTROL / "overfit_diagnosis")
    ops.freeze_check()
    torch.set_num_threads(1)
    data = dataset()
    planned = rows(data)
    model, parent_sha = parent_model(0)
    learner = Learner(model, (ops.TASK, "Q", "zero-update-diagnosis", parent_sha), "cpu")
    classes = {
        kind: learner.metrics([r for r in data if r["kind"] == kind])
        for kind in sorted({r["kind"] for r in data})
    }
    labels, weights, counts = defaultdict(Counter), Counter(), defaultdict(Counter)
    for row, weight in planned:
        key = fingerprint((row["entities"], row["padding"], row["mask"]))
        labels[key][row["action"]] += weight
        weights[key] += weight
        counts[key][row["action"]] += 1
    lower = sum(
        -mass * math.log(mass / weights[key])
        for key, targets in labels.items()
        for mass in targets.values()
    )
    upper = sum(max(targets.values()) for targets in counts.values()) / len(planned)
    ambiguous = sum(len(targets) > 1 for targets in labels.values())
    reference = 0.0
    for i in range(0, len(planned), 128):
        part = planned[i : i + 128]
        entities, padding, mask, actions, mass = prepare_chunk(part, "cpu")
        with torch.no_grad():
            logits, _ = model(entities, padding)
        values = logits.numpy().astype(np.float64)
        masks = mask.numpy()
        for j, (_, weight) in enumerate(part):
            valid = values[j][masks[j]]
            maximum = valid.max()
            logden = maximum + np.log(np.exp(valid - maximum).sum())
            reference += float((logden - values[j, int(actions[j])]) * weight)
    baseline = learner.metrics(data)
    if abs(reference - baseline["ce"]) > 1e-5:
        raise ValueError("independent float64 masked loss disagrees")
    # Backpropagation without optimizer.step verifies active parameter wiring;
    # snapshots are compared so this diagnostic cannot become extra learning.
    before = {k: t.clone() for k, t in model.state_dict().items()}
    learner.optimizer.zero_grad(set_to_none=True)
    for i in range(0, len(planned), 128):
        backward_chunk(model, planned[i : i + 128], "cpu")
    norms = {
        name: None if p.grad is None else float(p.grad.norm())
        for name, p in model.named_parameters()
    }
    if not all(torch.equal(t, model.state_dict()[k]) for k, t in before.items()):
        raise ValueError("zero-update diagnosis changed model weights")
    if (
        norms.get("value.weight") is not None
        or not any(
            value is not None and value > 0
            for name, value in norms.items()
            if name.startswith("encoder.")
        )
        or not any(
            value is not None and value > 0
            for name, value in norms.items()
            if name.startswith("policy.")
        )
    ):
        raise ValueError("private actor/value gradient wiring failed")
    ops.put(
        "qualification/overfit_diagnosis.json",
        dict(
            status="DIAGNOSED_WITHOUT_OPTIMIZER_UPDATES",
            baseline=baseline,
            final_fixed_budget=ops.get("qualification/overfit.json"),
            classes_at_parent=classes,
            independent_float64_ce=reference,
            identical_input_ce_lower_bound=lower,
            identical_input_top1_upper_bound=upper,
            ambiguous_micro_input_groups=ambiguous,
            gradient_norms=norms,
            dataset_sha256=fingerprint(data),
            semantics=len(data),
            nonforced_micro_rows=len(planned),
            optimizer_updates=0,
            ppo_updates=0,
            parent_sha256=parent_sha,
            weights_unchanged=True,
            note="The failed 300-update private endpoint was not persisted; it is not rerun.",
        ),
    )


if __name__ == "__main__":
    main()
