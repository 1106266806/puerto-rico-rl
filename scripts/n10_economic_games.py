"""Run the frozen N07 economic policy on new, matched N10 DEV games."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "src")]

from experiment_ops.core import (
    copy_verified,
    encoded,
    io,
    publish,
    publish_bytes,
    read,
    sha,
    within,
)

import n07_policy_games as n07
import n07_policy_summary as n07_summary

n03, n06, dev = n07.n03, n07.n06, n07.dev
PROTOCOL = "pr-final-20261202-economic-confirm-n10"
RUN_NAME = "FINAL_PROJECT_20261214_N10_ECONOMIC_CONFIRM"
ROOTS = (dev.PRIMARY / RUN_NAME, dev.BACKUP / RUN_NAME)
TABLES = {table: n07.DEV_TABLES[table] for table in ("T_S", "T_X")}
ARMS = ("A", "M")
THETA = ("-13/20", "13/5", "39/20", "0", "-143/40", "39/20", "-91/20", "-39/20")
CONDITIONS = {"A": n07.Condition("raw", n07.ZERO), "M": n07.Condition("theta", THETA)}
SEEDS = tuple(
    int(hashlib.sha256(f"{PROTOCOL}/{i}".encode("ascii")).hexdigest()[:15], 16) for i in range(96)
)
N07_COMMIT = "ec70553a3f3a746646c56559da172e2e54659662"
CENTERS_SHA = "4fe716f486bec886f4ecb88c9aa31bad18778bc0b57d5c0da9613449df771320"
MANIFEST = Path("evidence/execution-manifest.json")
QUALIFICATION = Path("evidence/qualification.json")
ADMISSION = Path("evidence/production-admission.json")
SEED_AUDIT = Path("evidence/n10-seed-audit.json")
NATIVE_EXIT = Path("evidence/native-exit.json")
EXPECTED_PHASES = set(n07.PHASES.values())
Pair = tuple[Path, Path]
Document = dict[str, Any]


def paths(relative: Path) -> Pair:
    return ROOTS[0] / relative, ROOTS[1] / relative


def dual(roots: Pair, relative: Path, expected: str | None = None) -> tuple[Document, str]:
    return n07.n05.dual_read((roots[0] / relative, roots[1] / relative), expected)


def schedule(table: str, index: int, seat: int) -> Document:
    if table not in TABLES or index not in range(len(SEEDS)) or seat not in range(4):
        raise ValueError("N10 unregistered table, seed index or focal seat")
    return {
        "table": table,
        "index": index,
        "episode": index * 4 + seat,
        "seat": seat,
        "opponents": list(TABLES[table]),
        "seed": SEEDS[index],
        "stream": PROTOCOL,
        "domain": "dev",
        "replica": None,
        "generation": None,
    }


def block_paths(table: str, index: int) -> Pair:
    schedule(table, index, 0)
    return paths(Path("dev") / table / f"seed{index:02d}.json.gz")


def block_receipt_paths(table: str, index: int) -> Pair:
    schedule(table, index, 0)
    return paths(Path("evidence/blocks/dev") / table / f"seed{index:02d}.json")


def runner_sha() -> str:
    return n03.lf_sha(Path(__file__))


def plan() -> Document:
    blocks = len(TABLES) * len(SEEDS)
    return {
        "protocol": PROTOCOL,
        "roots": list(map(str, ROOTS)),
        "arms": list(ARMS),
        "tables": {table: list(opponents) for table, opponents in TABLES.items()},
        "seeds": list(SEEDS),
        "focal_seats": list(range(4)),
        "planned_blocks": blocks,
        "planned_pairs": blocks * 4,
        "planned_games": blocks * 8,
        "n07_source_commit": N07_COMMIT,
        "centers_sha256": CENTERS_SHA,
        "frozen_theta": list(THETA),
        "compute_cutoff": n03.COMPUTE_CUTOFF,
        "runner_sha256_lf": runner_sha(),
    }


@dataclass(frozen=True)
class Context:
    execution: Document
    execution_manifest_sha256: str
    n07_context: n07.Context
    n07_summary: Document
    qualification_sha256: str | None = None
    production_admission_sha256: str | None = None

    @property
    def conditions(self) -> dict[str, n07.Condition]:
        return CONDITIONS

    @property
    def centers(self) -> dict[str, tuple[str, ...]]:
        return {"A": n07.ZERO, "M": THETA}

    @property
    def engine_context(self) -> n07.Context:
        return replace(self.n07_context, execution=self.execution)

    def binding(self, *, production: bool = True) -> Document:
        n07_frozen = self.execution["n07"]
        value = {
            "protocol": PROTOCOL,
            "source_commit": self.execution["source_commit"],
            "execution_manifest_sha256": self.execution_manifest_sha256,
            "n07_source_commit": N07_COMMIT,
            "n07_summary_sha256": n07_frozen["summary_sha256"],
            "n07_native_exit_sha256": n07_frozen["native_exit_sha256"],
            "centers_sha256": CENTERS_SHA,
            "s0m_checkpoint_sha256": n03.n02.M_SHA,
            "runner_sha256_lf": runner_sha(),
        }
        if production:
            if self.qualification_sha256 is None or self.production_admission_sha256 is None:
                raise ValueError("N10 production lacks exact qualification and admission")
            value.update(
                qualification_sha256=self.qualification_sha256,
                production_admission_sha256=self.production_admission_sha256,
            )
        return value


def source_n07(frozen: Document) -> tuple[n07.Context, Document]:
    summary, _ = dual(n07.ROOTS, n07_summary.SUMMARY_PATH, frozen["summary_sha256"])
    exit_row, _ = dual(n07.ROOTS, NATIVE_EXIT, frozen["native_exit_sha256"])
    totals = exit_row["domain_totals"]
    engine = n07.load_context(require_dev=True)
    expected_inventory = {
        (table, i): seed for table in n07.DEV_TABLES for i, seed in enumerate(n07.DEV_SEEDS)
    }
    summary_arms = tuple(summary["arms"])
    games = len(expected_inventory) * 4 * len(summary_arms)
    if (
        frozen["source_commit"] != N07_COMMIT
        or frozen["centers_sha256"] != CENTERS_SHA
        or len(expected_inventory) != 128
        or summary["protocol"] != n07.PROTOCOL
        or summary["source_commit"] != N07_COMMIT
        or summary["games"] != games
        or summary["table_seed_blocks"] != 128
        or summary["paired_scenes"] != 512
        or summary_arms != engine.dev_arms
        or len(summary["inventory"]) != 128
        or {(r["table"], r["seed_index"]): r["seed"] for r in summary["inventory"]}
        != expected_inventory
        or summary["selection"]
        != n07_summary.decide_candidate(
            summary["by_table"], summary["product_macro"], "H" in summary_arms
        )
        or summary["execution_manifest_sha256"] != frozen["execution_manifest_sha256"]
        or summary["dev_plan_sha256"] != frozen["dev_plan_sha256"]
        or summary["centers_sha256"] != CENTERS_SHA
        or exit_row["status"] != "PASS"
        or exit_row["source_commit"] != N07_COMMIT
        or exit_row["phase"] != "all"
        or exit_row["survivors"] != []
        or exit_row["unknown"] != []
        or exit_row["generations"] != 24
        or totals["train"]["complete_double_blocks"] != 144
        or totals["train"]["actual_complete_games"] != 2880
        or totals["dev"]["complete_double_blocks"] != 128
        or totals["dev"]["actual_complete_games"] != games
        or engine.execution["source_commit"] != N07_COMMIT
        or engine.execution_manifest_sha256 != frozen["execution_manifest_sha256"]
        or engine.dev_plan_sha256 != frozen["dev_plan_sha256"]
        or engine.centers_sha256 != CENTERS_SHA
        or engine.centers is None
        or engine.centers["M"] != THETA
        or {arm: list(theta) for arm, theta in engine.centers.items()} != summary["frozen_centers"]
        or n07.qualification_digest(engine) != summary["qualification_sha256"]
    ):
        raise ValueError("N10 cannot bind the complete frozen N07 source and exact policy")
    return engine, summary


def load_context(*, production: bool = True) -> Context:
    manifest, manifest_sha = dual(ROOTS, MANIFEST)
    source_file = Path(__file__).relative_to(ROOT).as_posix()
    inputs = n03.input_inventory()
    if (
        manifest["status"] != "PASS"
        or manifest["protocol"] != PROTOCOL
        or manifest["study"] != RUN_NAME
        or tuple(Path(name) for name in manifest["roots"]) != ROOTS
        or source_file not in manifest["sources"]
        or manifest["checkpoint_sha256"] != n03.n02.M_SHA
        or manifest["config_sha256"] != inputs[f"{dev.EXPERT_NAME}/inputs/ppo_config.json"]
        or tuple(manifest["frozen_theta"]) != THETA
    ):
        raise ValueError("N10 frozen source, inference or policy identity differs")
    for name, expected in manifest["sources"].items():
        file = within(ROOT, name)
        expected = expected["sha256"] if isinstance(expected, dict) else expected
        if expected not in {sha(file), n03.lf_sha(file)}:
            raise ValueError(f"N10 frozen executable source differs: {name}")
    audit, _ = dual(ROOTS, SEED_AUDIT, manifest["seed_audit_sha256"])
    if audit["status"] != "PASS":
        raise ValueError("N10 registered seed audit has not passed")
    engine, summary = source_n07(manifest["n07"])
    context = Context(manifest, manifest_sha, engine, summary)
    if not production:
        return context
    qualification, qual_sha = dual(ROOTS, QUALIFICATION)
    verify_qualification(qualification, context)
    admission, admission_sha = dual(ROOTS, ADMISSION)
    if (
        admission["status"] != "PASS"
        or admission["protocol"] != PROTOCOL
        or admission["source_commit"] != manifest["source_commit"]
        or admission["execution_manifest_sha256"] != manifest_sha
        or admission["qualification_sha256"] != qual_sha
    ):
        raise ValueError("N10 production admission differs from qualified immutable code")
    return replace(
        context, qualification_sha256=qual_sha, production_admission_sha256=admission_sha
    )


def first_difference(scene: Document) -> Document | None:
    row_a, row_m = scene["A"], scene["M"]
    codec = n03.ActionCodec()
    stem = row_a["actions"]
    for i, (action_a, action_m) in enumerate(zip(stem, row_m["actions"], strict=False)):
        if action_a == action_m:
            continue
        proof_a, proof_m = (
            next((p for p in row["adjustments"] if p["semantic_index"] == i), None)
            for row in (row_a, row_m)
        )
        prefix = n03.digest(stem[:i])
        shared = (
            "public_hash",
            "prefix_sha256",
            "phase",
            "original_action_id",
            "original_legal_logits",
        )
        if (
            proof_a is None
            or proof_m is None
            or any(proof_a[key] != proof_m[key] for key in shared)
            or proof_a["prefix_sha256"] != prefix
            or proof_a["changed"] is not False
            or proof_m["changed"] is not True
            or proof_m["eligible"] is not True
            or proof_a["actual_action_id"] != codec.encode(n03.action_from_dict(action_a))
            or proof_m["actual_action_id"] != codec.encode(n03.action_from_dict(action_m))
        ):
            raise ValueError("N10 first difference is outside the frozen matched economic kernel")
        return {
            "semantic_index": i,
            "prefix_sha256": prefix,
            "public_hash": proof_a["public_hash"],
            "phase": proof_a["phase"],
            "original_action": action_a,
            "alternative_action": action_m,
        }
    if stem != row_m["actions"] or row_a["state_hash"] != row_m["state_hash"]:
        raise ValueError(
            "N10 identical action prefix cannot end in differing complete trajectories"
        )
    return None


def witness(data: Document, raw: bytes, packed: bytes) -> Document:
    return {
        "protocol": PROTOCOL,
        "source_commit": data["source_commit"],
        "execution_manifest_sha256": data["execution_manifest_sha256"],
        "compressed_sha256": n06.data_hash(packed),
        "decompressed_sha256": n06.data_hash(raw),
        "compressed_bytes": len(packed),
        "decompressed_bytes": len(raw),
    }


def read_mirrored(files: Pair, receipts: Pair) -> tuple[Document, Document]:
    evidence, _ = n07.n05.dual_read(receipts)
    backup = dev.paired_file(*files, evidence["compressed_sha256"])
    packed = io(backup).read_bytes()
    data, raw = n06.unpack(packed)
    if data["protocol"] != PROTOCOL or witness(data, raw, packed) != evidence:
        raise ValueError("N10 mirrored block receipt differs from canonical payload")
    return data, evidence


def recover(files: Pair, receipts: Pair) -> bytes | None:
    file = next((p for p in reversed(files) if io(p).is_file()), None)
    if file is None and any(io(p).is_file() for p in receipts):
        raise ValueError("N10 has an existing receipt without its compressed payload")
    return io(file).read_bytes() if file is not None else None


def write_mirrored(files: Pair, receipts: Pair, data: Document, packed: bytes | None) -> Document:
    raw = encoded(data)
    if packed is None:
        packed = gzip.compress(raw, compresslevel=2, mtime=0)
    elif n06.unpack(packed)[1] != raw:
        raise ValueError("N10 restart bytes differ from the validated canonical payload")
    receipt = witness(data, raw, packed)
    if any(io(p).is_file() and sha(p) != receipt["compressed_sha256"] for p in files) or any(
        io(p).is_file() and read(p) != receipt for p in receipts
    ):
        raise ValueError("N10 existing footprint conflicts with the validated bytes")
    publish_bytes(files[1], packed)
    copy_verified(files[1], files[0])
    publish(receipts[1], receipt)
    copy_verified(receipts[1], receipts[0])
    return receipt


def verify_block(data: Document, table: str, index: int, ctx: Context, *, replay: bool) -> None:
    if (
        any(data[key] != value for key, value in ctx.binding().items())
        or (data["table"], data["seed_index"], data["seed"]) != (table, index, SEEDS[index])
        or tuple(data["arms"]) != ARMS
        or len(data["scenes"]) != 4
    ):
        raise ValueError("N10 block is outside the registered four matched seats or source")
    for seat, scene in enumerate(data["scenes"]):
        if scene["first_difference"] != first_difference(scene):
            raise ValueError("N10 stored first difference does not replay")
        n07.verify_scene(
            scene, schedule(table, index, seat), CONDITIONS, ctx.engine_context, replay=replay
        )


def read_block(
    table: str, index: int, *, replay: bool = True, context: Context | None = None
) -> Document:
    ctx = context if context is not None else load_context()
    data, _ = read_mirrored(block_paths(table, index), block_receipt_paths(table, index))
    verify_block(data, table, index, ctx, replay=replay)
    return data


class Worker(n07.Worker):
    """Use N07's actual scalar scorer and setup with the local N10 commit."""

    def __init__(self, seconds: float, ctx: Context, *, engineering: bool = False) -> None:
        self.core = n03.Worker(seconds)
        if self.core.commit != ctx.execution["source_commit"]:
            raise ValueError("N10 checked-out source differs from manifest")
        self.inputs = self.core.inputs
        self.context = ctx.n07_context if engineering else ctx.engine_context
        self.commit = N07_COMMIT if engineering else self.core.commit
        self.core.guard()


def evidence_cases(ctx: Context) -> list[Document]:
    """Choose archived cases by technical adjustment coverage only."""
    inventory = {(r["table"], r["seed_index"]): r for r in ctx.n07_summary["inventory"]}
    found: set[str] = set()
    tables: set[str] = set()
    cases: list[Document] = []
    for index in range(len(n07.DEV_SEEDS)):
        for table in ("T_X", "T_S"):
            files = n07.block_paths(table, index)
            receipts = n07.block_receipt_paths(table, index)
            original = inventory[table, index]
            dev.paired_file(*files, original["compressed_sha256"])
            dev.paired_file(*receipts, original["receipt_sha256"])
            old = n07.read_block(table, index, replay=False, context=ctx.n07_context)
            for seat, scene in enumerate(old["scenes"]):
                phases = {
                    adjustment["phase"]
                    for adjustment in scene["M"]["adjustments"]
                    if adjustment["changed"]
                }
                if not phases or (table in tables and phases <= found):
                    continue
                cases.append(
                    {
                        "table": table,
                        "seed_index": index,
                        "seat": seat,
                        "n07_compressed_sha256": original["compressed_sha256"],
                        "n07_receipt_sha256": original["receipt_sha256"],
                        "changed_phases": sorted(phases),
                        "game_sha256": {arm: n03.digest(scene[arm]) for arm in ARMS},
                    }
                )
                tables.add(table)
                found.update(phases)
                if tables == set(TABLES) and found == EXPECTED_PHASES:
                    return cases
    raise ValueError(
        "N10 qualification could not locate both tables and all three adjustment phases"
    )


def verify_qualification(result: Document, ctx: Context) -> None:
    if (
        result["status"] != "PASS"
        or any(result[key] != value for key, value in ctx.binding(production=False).items())
        or result["real_games"] != 2 * len(result["cases"])
        or result["case_source"] != "archived N07 DEV, native rerun of frozen A/M"
        or result["cases"] != evidence_cases(ctx)
    ):
        raise ValueError("N10 qualification changed archived identity, action coverage or source")


def qualify(seconds: float) -> None:
    ctx = load_context(production=False)
    worker = Worker(seconds, ctx, engineering=True)
    replays = evidence_cases(ctx)
    for case in replays:
        table, index, seat = case["table"], case["seed_index"], case["seat"]
        spec = n07.schedule(table, index, seat)
        result = worker.play_scene(spec, CONDITIONS)
        if {arm: n03.digest(result[arm]) for arm in ARMS} != case[
            "game_sha256"
        ] or first_difference(result) is None:
            raise ValueError(
                f"N10 native qualification differs from archived N07: {table}/{index}/{seat}"
            )
        worker.core.guard()
        print(
            f"N10 native equality {table}/{index}/{seat} phases={case['changed_phases']}",
            flush=True,
        )
    qualification = {
        **ctx.binding(production=False),
        "schema": 1,
        "status": "PASS",
        "case_source": "archived N07 DEV, native rerun of frozen A/M",
        "real_games": len(replays) * 2,
        "real_pairs": len(replays),
        "cases": replays,
    }
    verify_qualification(qualification, ctx)
    worker.core.guard()
    primary, backup = paths(QUALIFICATION)
    publish(backup, qualification)
    fingerprint = copy_verified(backup, primary)
    print(f"{primary} SHA256={fingerprint} real_games={qualification['real_games']}", flush=True)


def play_range(table: str, first: int, last: int, seconds: float) -> None:
    ctx = load_context()
    worker = Worker(seconds, ctx)
    for index in range(first, last + 1):
        worker.core.guard()
        files, receipts = block_paths(table, index), block_receipt_paths(table, index)
        packed = recover(files, receipts)
        if packed is None:
            scenes = []
            for seat in range(4):
                scene = worker.play_scene(schedule(table, index, seat), CONDITIONS)
                scene["first_difference"] = first_difference(scene)
                scenes.append(scene)
            data = {
                **ctx.binding(),
                "table": table,
                "seed_index": index,
                "seed": SEEDS[index],
                "arms": list(ARMS),
                "scenes": scenes,
                "resources": worker.core.resources.check(),
            }
        else:
            data, _ = n06.unpack(packed)
        verify_block(data, table, index, ctx, replay=packed is not None)
        worker.core.guard()
        receipt = write_mirrored(files, receipts, data, packed)
        print(f"{files[0]} SHA256={receipt['compressed_sha256']} pairs=4 games=8", flush=True)


def status() -> Document:
    counts: Counter[str] = Counter()
    for table in TABLES:
        for index in range(len(SEEDS)):
            files, receipts = block_paths(table, index), block_receipt_paths(table, index)
            count = sum(io(path).is_file() for path in (*files, *receipts))
            if count < 4:
                counts["one_sided" if count else "missing"] += 1
                continue
            try:
                read_mirrored(files, receipts)
            except (KeyError, OSError, RuntimeError, ValueError):
                counts["invalid"] += 1
            else:
                counts["paired"] += 1
    return {"dev": {name: counts[name] for name in ("paired", "missing", "one_sided", "invalid")}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "preflight", "qualify", "status", "play-block"))
    parser.add_argument("--production", action="store_true")
    parser.add_argument("--table", choices=tuple(TABLES), default="T_X")
    parser.add_argument("--seed-index", "--first", type=int, default=0)
    parser.add_argument("--last-index", type=int)
    parser.add_argument("--unit-seconds", "--seconds", type=float, default=220)
    args = parser.parse_args()
    first = args.seed_index
    last = first if args.last_index is None else args.last_index
    if not (0 <= first <= last < len(SEEDS) and 0 < args.unit_seconds <= 900):
        parser.error("invalid bounded N10 seed range or unit duration")
    if args.command == "plan":
        print(json.dumps(plan(), indent=2))
    elif args.command == "status":
        print(json.dumps(status(), indent=2))
    elif args.command == "qualify":
        qualify(args.unit_seconds)
    elif args.command == "preflight":
        ctx = load_context(production=args.production)
        commit, _ = n03.preflight()
        if commit != ctx.execution["source_commit"]:
            raise ValueError("N10 local source commit differs from execution manifest")
        print(json.dumps(ctx.binding(production=args.production), indent=2))
    else:
        play_range(args.table, first, last, args.unit_seconds)


if __name__ == "__main__":
    main()
