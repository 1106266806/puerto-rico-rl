"""Complete A/B/C games for the frozen N04 learned Builder gate."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "src")]

from experiment_ops.core import copy_verified, publish, read, sha

import n03_builder_gate as builder
import n03_builder_once as n03
from puerto_rico.core.actions import ChooseRole, PassOptionalAction
from puerto_rico.core.enums import DecisionKind, Role

dev = n03.dev
PROTOCOL = "pr-final-20261202-builder-gate-n4"
ENGINEERING_PROTOCOL = f"{PROTOCOL}/engineering"
RUN_NAME = "FINAL_PROJECT_20261214_N04_BUILDER_GATE"
PRIMARY, BACKUP = dev.PRIMARY / RUN_NAME, dev.BACKUP / RUN_NAME
ROOTS = (PRIMARY, BACKUP)
WORK_CUTOFF = n03.WORK_CUTOFF
TABLES = dict(n03.TABLES)
ARMS = ("A", "B", "C")
MODES = ("NO_TRIGGER", "HOLD", "SWITCH")
QUALIFICATION_ORDER = ("T_X", "T_S", "T_E6", "T_E")
THRESHOLD = 0.10
MODEL_BASENAME = "n04-builder-ridge-model.json"
FIT_BASENAME = "n04-builder-fit-receipt.json"
OOF_BASENAME = "n04-builder-oof.json"
MODEL_SOURCE = ROOT / "scripts/n04_builder_model.py"
SEEDS = tuple(
    int(hashlib.sha256(f"{PROTOCOL}/{i}".encode("ascii")).hexdigest()[:15], 16) for i in range(32)
)


def sources() -> dict[str, str]:
    return {
        "runner_sha256_lf": n03.lf_sha(Path(__file__)),
        "model_source_sha256_lf": n03.lf_sha(MODEL_SOURCE),
        "n03_runner_sha256_lf": n03.sources()["runner_sha256_lf"],
        "n03_gate_sha256_lf": n03.sources()["gate_sha256_lf"],
    }


def plan() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "run_name": RUN_NAME,
        "roots": [str(root) for root in ROOTS],
        "tables": {t: list(o) for t, o in TABLES.items()},
        "seeds": list(SEEDS),
        "seats": list(range(4)),
        "arms": list(ARMS),
        "qualification_order": list(QUALIFICATION_ORDER),
        "planned_blocks": len(TABLES) * len(SEEDS),
        "planned_triplets": len(TABLES) * len(SEEDS) * 4,
        "planned_games": len(TABLES) * len(SEEDS) * 4 * len(ARMS),
        "policy": n03.n02.identity(n03.POLICY),
        "switch_strictly_above": THRESHOLD,
        "compute_cutoff": n03.COMPUTE_CUTOFF,
        "input_sha256": n03.input_inventory(),
        **sources(),
    }


def schedule(table: str, index: int, seat: int, *, engineering: bool = False) -> dict[str, Any]:
    if table not in TABLES or index not in range(len(SEEDS)) or seat not in range(4):
        raise ValueError("unregistered N04 table, seed index or seat")
    seed = SEEDS[index]
    if engineering:
        raw = f"{ENGINEERING_PROTOCOL}/{table}/{index}".encode("ascii")
        seed = int(hashlib.sha256(raw).hexdigest()[:15], 16)
        if seed in {*SEEDS, *n03.SEEDS, *n03.n02.SEEDS, *dev.SEEDS}:
            raise ValueError("N04 engineering seed collides with registered DEV")
    return {
        "table": table,
        "index": index,
        "episode": index * 4 + seat,
        "seat": seat,
        "opponents": list(TABLES[table]),
        "seed": seed,
        "stream": ENGINEERING_PROTOCOL if engineering else PROTOCOL,
    }


def paths(relative: Path) -> tuple[Path, Path]:
    return PRIMARY / relative, BACKUP / relative


def block_paths(table: str, index: int) -> tuple[Path, Path]:
    schedule(table, index, 0)
    return paths(Path("dev") / table / f"seed{index:02d}.json")


def qualification_paths() -> tuple[Path, Path]:
    return paths(Path("evidence/qualification.json"))


def engineering_paths(table: str, index: int, seat: int) -> tuple[Path, Path]:
    schedule(table, index, seat, engineering=True)
    return paths(Path("evidence/engineering") / table / f"seed{index:02d}_seat{seat}.json")


@dataclass(frozen=True)
class ModelBundle:
    model: Any
    model_sha256: str
    fit_receipt_sha256: str
    training_score_support: dict[str, Any]
    training_provenance: dict[str, str]


def load_bundle() -> ModelBundle:
    from n03_builder_summary import LABELS_PATH, SUMMARY_PATH
    from n04_builder_model import load_model

    primary, backup = paths(Path("evidence") / FIT_BASENAME)
    fit_sha = sha(primary)
    fit = read(dev.paired_file(primary, backup, fit_sha))
    if (fit["status"], fit["protocol"], fit["schema"]) != ("PASS", PROTOCOL, 1):
        raise ValueError("invalid N04 fit receipt")
    provenance = {
        key: fit["provenance"][key]
        for key in ("source_commit", "n03_summary_sha256", "n03_labels_sha256")
    }
    for name, relative in (
        ("n03_summary_sha256", SUMMARY_PATH),
        ("n03_labels_sha256", LABELS_PATH),
    ):
        dev.paired_file(n03.PRIMARY / relative, n03.BACKUP / relative, provenance[name])
    support = fit["full_fit_scores"]
    if (
        min(support["hold_count"], support["switch_count"]) < 0
        or support["total"] != support["hold_count"] + support["switch_count"]
        or support["total"] <= 0
        or not math.isfinite(support["min"])
        or not math.isfinite(support["max"])
        or support["min"] > support["max"]
        or bool(support["hold_count"]) != (support["min"] <= THRESHOLD)
        or bool(support["switch_count"]) != (support["max"] > THRESHOLD)
    ):
        raise ValueError(
            "frozen must-hold and must-switch support counts disagree with score range"
        )
    for name in (MODEL_BASENAME, OOF_BASENAME):
        dev.paired_file(*paths(Path("evidence") / name), fit["artifacts"][name])
    model_sha = fit["artifacts"][MODEL_BASENAME]
    model = load_model(BACKUP / "evidence" / MODEL_BASENAME, model_sha)
    return ModelBundle(model, model_sha, fit_sha, support, provenance)


def preflight() -> tuple[str, dict[str, str], ModelBundle]:
    commit, inputs = n03.preflight()
    files = [file.relative_to(ROOT).as_posix() for file in (Path(__file__), MODEL_SOURCE)]
    for relative in files:
        subprocess.run(
            ["git", "cat-file", "-e", f"{commit}:{relative}"], cwd=ROOT, check=True, timeout=30
        )
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--", *files], cwd=ROOT, text=True, timeout=30
    )
    if dirty.strip():
        raise ValueError("N04 games or learned model source differs from the local commit")
    bundle = load_bundle()
    if bundle.training_provenance["source_commit"] != commit:
        raise ValueError("N04 fitted model was not produced by the current committed source")
    return commit, inputs, bundle


class LiveGate:
    """Predict once on the actual C Builder root, without access to either reference game."""

    def __init__(self, model: Any) -> None:
        self.model = model
        self.selector = builder.select_builder_action
        self.choice: dict[str, Any] | None = None
        self.opportunity = 0

    def select(
        self,
        observation: dict[str, Any],
        decision: Any,
        mask: Any,
        logits: Any,
        *,
        original_action_id: int,
        intervention_applied: bool = False,
    ) -> builder.BuilderGateResult:
        if self.choice is not None or intervention_applied:
            return builder.BuilderGateResult(original_action_id, original_action_id)
        self.opportunity += int(decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS)
        offer = self.selector(
            observation, decision, mask, logits, original_action_id=original_action_id
        )
        if not offer.triggered:
            return offer
        alternative = offer.chosen_action_id
        features = builder.root_features(
            observation, decision, mask, original_action_id, alternative
        )
        score = float(self.model.predict(features))
        if not math.isfinite(score):
            raise ValueError("nonfinite learned Builder gate score")
        switch = score > THRESHOLD
        self.choice = {
            "decision": "SWITCH" if switch else "HOLD",
            "selected_reference": "B" if switch else "A",
            "predicted_gain": score,
            "threshold": THRESHOLD,
            "opportunity_consumed": True,
            "public_hash": builder.public_root_sha256(observation, mask),
            "features": features,
            "builder_opportunity": self.opportunity,
            "original_action_id": original_action_id,
            "alternative_action_id": alternative,
            "chosen_action_id": alternative if switch else original_action_id,
        }
        return (
            offer if switch else builder.BuilderGateResult(original_action_id, original_action_id)
        )

    def evidence(self) -> dict[str, Any]:
        if self.choice is not None:
            return self.choice
        return {
            "decision": "NO_TRIGGER",
            "selected_reference": "A",
            "predicted_gain": None,
            "threshold": THRESHOLD,
            "opportunity_consumed": False,
            "public_hash": None,
            "features": None,
            "builder_opportunity": None,
            "original_action_id": None,
            "alternative_action_id": None,
            "chosen_action_id": None,
        }


def labels(triplet: dict[str, Any]) -> dict[str, Any]:
    seat = str(triplet["seat"])
    ranks = {arm: triplet[arm]["terminal"]["rank"] for arm in ARMS}
    wins = {arm: triplet[arm]["terminal"]["win_credit"] for arm in ARMS}
    scores = {arm: triplet[arm]["scores"][seat] for arm in ARMS}
    return {
        "ranks": ranks,
        "split_wins": wins,
        "vp": scores,
        "rank_A_minus_C": ranks["A"] - ranks["C"],
        "rank_B_minus_C": ranks["B"] - ranks["C"],
        "triggered": triplet["intervention"]["triggered"],
        "switched": triplet["learned_gate"]["decision"] == "SWITCH",
    }


def verify_triplet(
    triplet: dict[str, Any], spec: dict[str, Any], bundle: ModelBundle, *, replay: bool
) -> None:
    # N03 consumes the A/B compact labels. N04 preserves them separately from A/B/C labels.
    pair = {**triplet, "labels": triplet["ab_labels"]}
    n03.verify_pair(pair, spec, replay=replay)
    choice = triplet["learned_gate"]
    root = triplet["intervention"]["root"]
    if root is None:
        if choice != LiveGate(bundle.model).evidence():
            raise ValueError("no-trigger C game contains a learned decision")
        reference = "A"
    else:
        for field in (
            "public_hash",
            "features",
            "builder_opportunity",
            "original_action_id",
            "alternative_action_id",
        ):
            if choice[field] != root[field]:
                raise ValueError(f"C's independently observed live Builder root differs at {field}")
        score = float(bundle.model.predict(choice["features"]))
        switch = score > THRESHOLD
        reference = "B" if switch else "A"
        if (
            not math.isfinite(score)
            or choice["predicted_gain"] != score
            or choice["threshold"] != THRESHOLD
            or choice["decision"] != ("SWITCH" if switch else "HOLD")
            or choice["opportunity_consumed"] is not True
            or choice["chosen_action_id"]
            != root["alternative_action_id" if switch else "original_action_id"]
        ):
            raise ValueError(
                "C did not consume its first qualifying root using the frozen threshold"
            )
    c, ref = triplet["C"], triplet[reference]
    if (
        choice["selected_reference"] != reference
        or c["arm"] != "C"
        or c["source_commit"] != ref["source_commit"]
        or triplet["labels"] != labels(triplet)
    ):
        raise ValueError("N04 C reference, source or labels differ")
    fields = (
        "actions",
        "state_hash",
        "terminal",
        "scores",
        "ranking_groups",
        "builder_opportunities",
        "micro_actions",
        "expert_actions",
        "interventions_applied",
    )
    if any(c[key] != ref[key] for key in fields):
        raise ValueError("C's entire observed game differs from its selected reference")
    # Rebuild C independently, including the same public root on HOLD or SWITCH.
    n03.verify_game({**c, "arm": reference}, spec, reference, root, replay=replay)


def verify_block(
    block: dict[str, Any],
    table: str,
    index: int,
    bundle: ModelBundle,
    *,
    replay: bool,
    qualification_sha256: str | None = None,
) -> None:
    if qualification_sha256 is None:
        qualification_sha256 = qualification_digest(bundle)
    if (
        (block["protocol"], block["table"], block["seed_index"], block["seed"])
        != (PROTOCOL, table, index, SEEDS[index])
        or block["model_sha256"] != bundle.model_sha256
        or block["fit_receipt_sha256"] != bundle.fit_receipt_sha256
        or block["training_provenance"] != bundle.training_provenance
        or block["source_commit"] != bundle.training_provenance["source_commit"]
        or block["qualification_sha256"] != qualification_sha256
        or any(block[k] != value for k, value in sources().items())
        or block["input_sha256"] != n03.input_inventory()
        or len(block["triplets"]) != 4
    ):
        raise ValueError("N04 block identity/model differs or the four seats are incomplete")
    for seat, triplet in enumerate(block["triplets"]):
        if triplet["A"]["source_commit"] != block["source_commit"]:
            raise ValueError("N04 triplet source differs from its block")
        verify_triplet(triplet, schedule(table, index, seat), bundle, replay=replay)


def read_block(
    table: str, index: int, *, replay: bool = True, bundle: ModelBundle | None = None
) -> dict[str, Any]:
    primary, backup = block_paths(table, index)
    block = read(dev.paired_file(primary, backup, sha(primary)))
    verify_block(
        block, table, index, bundle if bundle is not None else load_bundle(), replay=replay
    )
    return block


def status() -> dict[str, Any]:
    result, bundle = {}, None
    for table in TABLES:
        slots: dict[str, list[int]] = {
            key: [] for key in ("paired", "one_sided", "missing", "invalid")
        }
        for index in range(len(SEEDS)):
            copies = sum(file.is_file() for file in block_paths(table, index))
            if copies < 2:
                slots["missing" if copies == 0 else "one_sided"].append(index)
                continue
            try:
                if bundle is None:
                    bundle = load_bundle()
                read_block(table, index, replay=False, bundle=bundle)
            except (KeyError, OSError, RuntimeError, ValueError):
                slots["invalid"].append(index)
            else:
                slots["paired"].append(index)
        result[table] = {
            "counts": {key: len(value) for key, value in slots.items()},
            "indices": slots,
        }
    return result


class Worker:
    def __init__(self, seconds: float) -> None:
        self.core = n03.Worker(seconds)
        self.commit, self.inputs, self.bundle = preflight()
        if self.commit != self.core.commit or self.inputs != self.core.inputs:
            raise ValueError("N03 base worker and N04 boot evidence disagree")
        self.core.guard()

    def play_triplet(self, spec: dict[str, Any]) -> dict[str, Any]:
        gate = LiveGate(self.bundle.model)
        # The single-process C gate observes only the live focal view. Reference games run later.
        with patch.object(builder, "select_builder_action", gate.select):
            c, c_root = self.core.play_arm(spec, "B")
        c["arm"] = "C"
        pair = self.core.play_pair(spec)
        choice = gate.evidence()
        expected_root = pair["intervention"]["root"] if choice["decision"] == "SWITCH" else None
        if c_root != expected_root:
            raise ValueError("C's materialized Builder override does not match its live gate")
        triplet = {**pair, "C": c, "learned_gate": choice, "ab_labels": pair["labels"]}
        triplet["labels"] = labels(triplet)
        self.core.guard()
        verify_triplet(triplet, spec, self.bundle, replay=True)
        return triplet


def synthetic_controls() -> dict[str, Any]:
    """Exercise actual gate plumbing at a Builder prefix without completing a game."""
    state = n03.new_game(seed=schedule("T_S", 0, 0, engineering=True)["seed"])
    n03.apply_action(state, ChooseRole(Role.BUILDER))
    codec = n03.ActionCodec()
    pass_id = codec.encode(PassOptionalAction())
    for _ in range(4):
        decision = state.pending_decision
        assert decision is not None and decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS
        obs = n03.observe(state, decision.actor)
        mask = codec.legal_action_mask(state, decision)
        logits = [0.0] * len(mask)
        offers = [
            builder.select_builder_action(obs, decision, mask, logits, original_action_id=i)
            for i, legal in enumerate(mask)
            if legal and i != pass_id
        ]
        offer = next((item for item in offers if item.triggered), None)
        if offer is not None:
            break
        n03.apply_action(state, PassOptionalAction())
    else:
        raise ValueError("no synthetic Builder prefix admits a gate offer")

    class FixedPredictor:
        def __init__(self, score: float) -> None:
            self.score, self.calls = score, 0

        def predict(self, features: dict[str, Any]) -> float:
            if not features:
                raise ValueError("missing public synthetic features")
            self.calls += 1
            return self.score

    evidence = {}
    for mode, score in (("HOLD", THRESHOLD), ("SWITCH", math.nextafter(THRESHOLD, math.inf))):
        predictor = FixedPredictor(score)
        gate = LiveGate(predictor)
        initial = gate.select(obs, decision, mask, logits, original_action_id=pass_id)
        if initial.triggered or gate.evidence()["decision"] != "NO_TRIGGER" or predictor.calls:
            raise ValueError("unqualified synthetic Pass invoked or consumed the model")
        first = gate.select(
            obs, decision, mask, logits, original_action_id=offer.original_action_id
        )
        predictor.score = math.nextafter(THRESHOLD, math.inf) if mode == "HOLD" else THRESHOLD
        later = gate.select(
            obs, decision, mask, logits, original_action_id=offer.original_action_id
        )
        value = gate.evidence()
        if (
            value["decision"] != mode
            or value["opportunity_consumed"] is not True
            or value["builder_opportunity"] != 2
            or predictor.calls != 1
            or first.triggered != (mode == "SWITCH")
            or later.triggered
        ):
            raise ValueError("synthetic exact-threshold decision or one-use consumption differs")
        evidence[mode] = {"score": score, "predictor_calls": 1, "later_gate_applied": False}
    evidence["NO_TRIGGER"] = {"synthetic_original": pass_id, "predictor_calls": 0}
    return {"status": "PASS", "complete_games": 0, "branches": evidence}


def qualification_required(bundle: ModelBundle) -> set[str]:
    support = bundle.training_score_support
    return {"NO_TRIGGER"} | {
        mode for key, mode in (("hold_count", "HOLD"), ("switch_count", "SWITCH")) if support[key]
    }


def engineering_rows(bundle: ModelBundle, *, replay: bool) -> list[dict[str, Any]]:
    inventory = []
    for table in TABLES:
        for index in range(len(SEEDS)):
            for seat in range(4):
                primary, backup = engineering_paths(table, index, seat)
                if not (primary.is_file() and backup.is_file()):
                    continue
                fingerprint = sha(primary)
                value = read(dev.paired_file(primary, backup, fingerprint))
                triplet = value["triplet"]
                spec = schedule(table, index, seat, engineering=True)
                verify_engineering(value, spec, bundle, replay=replay)
                inventory.append(
                    {
                        "spec": spec,
                        "mode": triplet["learned_gate"]["decision"],
                        "score": triplet["learned_gate"]["predicted_gain"],
                        "sha256": fingerprint,
                    }
                )
    return inventory


def verify_engineering(
    value: dict[str, Any], spec: dict[str, Any], bundle: ModelBundle, *, replay: bool
) -> None:
    if (
        value["model_sha256"] != bundle.model_sha256
        or value["fit_receipt_sha256"] != bundle.fit_receipt_sha256
        or value["training_provenance"] != bundle.training_provenance
        or value["source_commit"] != bundle.training_provenance["source_commit"]
        or any(value[key] != expected for key, expected in sources().items())
        or value["source_commit"] != value["triplet"]["A"]["source_commit"]
    ):
        raise ValueError("engineering N04 triplet source or frozen model differs")
    verify_triplet(value["triplet"], spec, bundle, replay=replay)


def verify_qualification(
    qualification: dict[str, Any], bundle: ModelBundle, *, replay: bool
) -> None:
    required = qualification_required(bundle)
    received = set(qualification["observed_real_modes"])
    inventory = qualification["engineering_inventory"]
    if (
        (qualification["status"], qualification["protocol"], qualification["model_sha256"])
        != ("PASS", PROTOCOL, bundle.model_sha256)
        or qualification["engineering_protocol"] != ENGINEERING_PROTOCOL
        or qualification["fit_receipt_sha256"] != bundle.fit_receipt_sha256
        or qualification["training_provenance"] != bundle.training_provenance
        or qualification["source_commit"] != bundle.training_provenance["source_commit"]
        or any(qualification[key] != value for key, value in sources().items())
        or qualification["synthetic"]["status"] != "PASS"
        or qualification["frozen_training_score_support"] != bundle.training_score_support
        or set(qualification["required_real_modes"]) != required
        or set(qualification["unobserved_real_modes"]) != set(MODES) - received
        or received != {row["mode"] for row in inventory}
        or qualification["engineering_games"] != len(inventory) * len(ARMS)
        or qualification["production_games"] != 0
        or not required <= received
    ):
        raise ValueError("missing N04 branch qualification for the frozen model")
    if replay and inventory != engineering_rows(bundle, replay=True):
        raise ValueError(
            "N04 qualification engineering triplets differ from their frozen inventory"
        )


def read_qualification(bundle: ModelBundle, *, replay: bool = False) -> dict[str, Any]:
    primary, backup = qualification_paths()
    qualification = read(dev.paired_file(primary, backup, sha(primary)))
    verify_qualification(qualification, bundle, replay=replay)
    return qualification


def qualification_digest(bundle: ModelBundle) -> str:
    primary, backup = qualification_paths()
    fingerprint = sha(primary)
    qualification = read(dev.paired_file(primary, backup, fingerprint))
    verify_qualification(qualification, bundle, replay=False)
    return fingerprint


def qualify(table: str | None, first: int, seat: int, max_cases: int, seconds: float) -> None:
    primary, backup = qualification_paths()
    if primary.is_file() or backup.is_file():
        source, target = (backup, primary) if backup.is_file() else (primary, backup)
        verify_qualification(read(source), load_bundle(), replay=True)
        print(f"resumed {backup} SHA256={copy_verified(source, target)}", flush=True)
        return
    worker = Worker(seconds)
    controls = synthetic_controls()
    needed = qualification_required(worker.bundle)
    inventory = engineering_rows(worker.bundle, replay=False)
    seen = {(row["spec"]["table"], row["spec"]["index"], row["spec"]["seat"]) for row in inventory}
    observed = {row["mode"] for row in inventory}
    order = QUALIFICATION_ORDER if table is None else (table,)
    cursor = (first * 4 + seat) * len(order)
    completed = 0
    while not needed <= observed and cursor < len(SEEDS) * 4 * len(order) and completed < max_cases:
        worker.core.guard()
        seat_index, table_index = divmod(cursor, len(order))
        index, focal = divmod(seat_index, 4)
        table_id = order[table_index]
        cursor += 1
        if (table_id, index, focal) in seen:
            continue
        left, right = engineering_paths(table_id, index, focal)
        spec = schedule(table_id, index, focal, engineering=True)
        if left.is_file() or right.is_file():
            source, target = (right, left) if right.is_file() else (left, right)
            old = read(source)
            verify_engineering(old, spec, worker.bundle, replay=True)
            triplet = old["triplet"]
            copy_verified(source, target)
        else:
            triplet = worker.play_triplet(spec)
            worker.core.guard()
            publish(
                right,
                {
                    "model_sha256": worker.bundle.model_sha256,
                    "triplet": triplet,
                    "fit_receipt_sha256": worker.bundle.fit_receipt_sha256,
                    "training_provenance": worker.bundle.training_provenance,
                    "source_commit": worker.commit,
                    **sources(),
                },
            )
            copy_verified(right, left)
        mode = triplet["learned_gate"]["decision"]
        score = triplet["learned_gate"]["predicted_gain"]
        observed.add(mode)
        completed += 1
        print(f"engineering {table_id}/{index}/{focal} {mode} score={score}", flush=True)

    if not needed <= observed:
        print(
            json.dumps(
                {
                    "status": "PENDING",
                    "required_real_modes": sorted(needed),
                    "observed_real_modes": sorted(observed),
                    "synthetic": controls,
                    "frozen_training_score_support": worker.bundle.training_score_support,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        raise ValueError(
            "N04 real branch qualification remains incomplete in the bounded engineering range"
        )
    worker.core.guard()
    inventory = engineering_rows(worker.bundle, replay=True)
    worker.core.guard()
    receipt = {
        "status": "PASS",
        "protocol": PROTOCOL,
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "source_commit": worker.commit,
        "model_sha256": worker.bundle.model_sha256,
        "fit_receipt_sha256": worker.bundle.fit_receipt_sha256,
        "training_provenance": worker.bundle.training_provenance,
        "frozen_training_score_support": worker.bundle.training_score_support,
        "required_real_modes": sorted(needed),
        "observed_real_modes": sorted(observed),
        "unobserved_real_modes": sorted(set(MODES) - observed),
        "synthetic": controls,
        "engineering_inventory": inventory,
        "engineering_games": len(inventory) * len(ARMS),
        "production_games": 0,
        "resources": worker.core.resources.check(),
        **sources(),
    }
    verify_qualification(receipt, worker.bundle, replay=False)
    publish(backup, receipt)
    copy_verified(backup, primary)
    print(f"{backup} SHA256={sha(backup)}", flush=True)


def play_range(table: str, first: int, last: int, seconds: float) -> None:
    worker = Worker(seconds)
    qualification_sha = qualification_digest(worker.bundle)
    for index in range(first, last + 1):
        worker.core.guard()
        primary, backup = block_paths(table, index)
        if primary.is_file() or backup.is_file():
            source, target = (backup, primary) if backup.is_file() else (primary, backup)
            verify_block(
                read(source),
                table,
                index,
                worker.bundle,
                replay=True,
                qualification_sha256=qualification_sha,
            )
            print(f"resumed {primary} SHA256={copy_verified(source, target)}", flush=True)
            continue
        triplets = [worker.play_triplet(schedule(table, index, seat)) for seat in range(4)]
        block = {
            "protocol": PROTOCOL,
            "table": table,
            "seed_index": index,
            "seed": SEEDS[index],
            "source_commit": worker.commit,
            "input_sha256": worker.inputs,
            "model_sha256": worker.bundle.model_sha256,
            "fit_receipt_sha256": worker.bundle.fit_receipt_sha256,
            "training_provenance": worker.bundle.training_provenance,
            "qualification_sha256": qualification_sha,
            "triplets": triplets,
            "resources": worker.core.resources.check(),
            **sources(),
        }
        verify_block(
            block, table, index, worker.bundle, replay=False, qualification_sha256=qualification_sha
        )
        worker.core.guard()
        publish(backup, block)
        digest = copy_verified(backup, primary)
        print(
            f"{primary} SHA256={digest} triplets={len(triplets)} games={len(triplets) * len(ARMS)}",
            flush=True,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "status", "preflight", "qualify", "play-block"))
    parser.add_argument("--table", choices=tuple(TABLES))
    parser.add_argument("--seed-index", type=int, choices=range(len(SEEDS)), default=0)
    parser.add_argument("--last-index", type=int, choices=range(len(SEEDS)))
    parser.add_argument("--seat", type=int, choices=range(4), default=0)
    parser.add_argument("--max-cases", type=int, choices=range(1, len(SEEDS) * 4 + 1), default=32)
    parser.add_argument("--unit-seconds", type=float, default=420)
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps(plan(), indent=2))
    elif args.command == "status":
        print(json.dumps(status(), indent=2))
    elif args.command == "preflight":
        commit, inputs, bundle = preflight()
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "source_commit": commit,
                    "protocol": PROTOCOL,
                    "input_sha256": inputs,
                    "model_sha256": bundle.model_sha256,
                    "fit_receipt_sha256": bundle.fit_receipt_sha256,
                    **sources(),
                },
                indent=2,
            )
        )
    else:
        if time.time() + args.unit_seconds + 10 >= WORK_CUTOFF:
            raise TimeoutError("the next N04 unit and exit allowance exceed the compute cutoff")
        if args.command == "qualify":
            qualify(args.table, args.seed_index, args.seat, args.max_cases, args.unit_seconds)
        else:
            if args.table is None:
                parser.error("--table is required to play a block")
            last = args.seed_index if args.last_index is None else args.last_index
            if last < args.seed_index:
                parser.error("--last-index must not precede --seed-index")
            play_range(args.table, args.seed_index, last, args.unit_seconds)


if __name__ == "__main__":
    main()
