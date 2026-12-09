"""Run the preregistered Builder experiment with restartable, mirrored case files."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import random
import shutil
import subprocess
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import numpy as np  # noqa: E402
import psutil  # noqa: E402
import torch  # noqa: E402
from experiment_ops.core import Deadline, checked, copy_verified, encoded, publish_bytes, sha  # noqa: E402
from experiment_ops.native import Job, controller_lock  # noqa: E402

from n08y_builder_heads import (  # noqa: E402
    PASS,
    SLOT_BY_ID,
    SLOTS,
    FrozenN08Y,
    ResidualHead,
    select,
)
from puerto_rico.core.actions import BuildBuilding  # noqa: E402
from puerto_rico.core.catalog import BUILDING_CATALOG  # noqa: E402
from puerto_rico.core.engine import apply_action  # noqa: E402
from puerto_rico.core.enums import BuildingKind, DecisionKind  # noqa: E402
from puerto_rico.core.events import BuildingBuilt, GoodsProduced  # noqa: E402
from puerto_rico.core.model import BuildingInstance  # noqa: E402
from puerto_rico.rl.expert_pool_storage_v2 import Lane  # noqa: E402

PROTOCOL = "pr-n08y-builder-20261209"
RUN = "N08Y_BUILDER_SCORING_20261209"
PRIMARY = Path("D:/PuertoRicoArtifacts")
BACKUP = ROOT / "PuertoRicoArtifactBackup"
ASSET_NAME = "EXPERT_POOL_P0P1_01"
N08_ORIGINAL = Path("FINAL_PROJECT_20261214_N08_POLICY_ENSEMBLE/evidence")
TABLES = {
    "T_S": ("Strategic",) * 3,
    "T_X": ("E1973", "s0M", "Strategic"),
    "T_E": ("E1973", "E1996", "E1910"),
    "T_E6": ("E6",) * 3,
}
MAIN_TABLES = ("T_S", "T_X")
ARMS = ("A", "B", "C")
REPLICAS = range(3)
UPDATES = 512
TRAIN_COUNT = 96
CONFIRM_COUNT = 128
ENGINEERING_COUNT = 8
TRAIN_DIRECT = "train"
N08_MANIFEST_SHA = "6b4d377060617301862fcbf7a1f6fcdb2709dbf43efe68494d5ed08a646fa6ec"
N08_SEED_SHA = "e44d4d7fd569eb98078651b1ef297333c36c1e39029bc772cd4fa95e973501a8"
EXPERT_MANIFEST_SHA = "41503c01ca56759ed3ee8bfb7209bde2afa88cc6e3a2a9b56b09373659d245fd"
EXPERT_ADMISSION_SHA = "803f3fba586db561b0fe645516288644917b0fd98e47e4c883c4eb199e122f4a"
RECEIPTS = {
    Path(ASSET_NAME) / "control/expert_manifest.json": EXPERT_MANIFEST_SHA,
    Path(ASSET_NAME) / "control/pool_admission.json": EXPERT_ADMISSION_SHA,
    N08_ORIGINAL / "execution-manifest.json": N08_MANIFEST_SHA,
    N08_ORIGINAL / "n08-seed-audit.json": N08_SEED_SHA,
}


def derive_seed(key: str) -> int:
    return int(hashlib.sha256(f"{PROTOCOL}/{key}".encode("ascii")).hexdigest()[:15], 16)


def spec_for(split: str, table: str, index: int, seat: int) -> dict[str, Any]:
    return dict(
        table=table,
        index=index,
        seat=seat,
        stream=f"{PROTOCOL}/{split}",
        seed=derive_seed(f"{split}/{index}"),
        episode=4 * index + seat,
        opponents=list(TABLES[table]),
    )


def sources() -> str:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    paths = (
        "scripts/n08y_builder_heads.py",
        "scripts/run_n08y_builder.py",
        "scripts/summarize_n08y_builder.py",
        "src",
        "experiment_ops",
        "reports/report284_N08_Y_BUILDER_SCORING_DESIGN.md",
    )
    if git("status", "--porcelain", "--untracked-files=all", "--", *paths):
        raise ValueError("execution source differs from local commit")
    commit = git("rev-parse", "HEAD")
    for path in paths:
        git("cat-file", "-t", f"{commit}:{path}")
    return commit


def pair_bytes(relative: Path, fresh: bytes | None = None) -> bytes | None:
    main, backup = (root / RUN / relative for root in (PRIMARY, BACKUP))
    if fresh is not None:
        publish_bytes(backup, fresh)
        copy_verified(backup, main)
    elif main.is_file():
        copy_verified(main, backup)
    elif backup.is_file():
        copy_verified(backup, main)
    else:
        return None
    raw = backup.read_bytes()
    receipt = hashlib.sha256(raw).hexdigest().encode() + b"\n"
    for path in (main, backup):
        publish_bytes(path.with_suffix(path.suffix + ".sha256"), receipt)
    return raw


def read_case(relative: Path) -> dict[str, Any] | None:
    data = pair_bytes(relative)
    return json.loads(gzip.decompress(data)) if data else None


def save_case(relative: Path, contents: dict[str, Any]) -> None:
    pair_bytes(relative, gzip.compress(encoded(contents), compresslevel=2, mtime=0))


def case_path(split: str, table: str, index: int, seat: int) -> Path:
    return Path(split) / table / f"{index:03d}-{seat}.json.gz"


def intake() -> tuple[Path, dict[str, str]]:
    cold = BACKUP / RUN / "restored"
    for relative, digest in RECEIPTS.items():
        checked(PRIMARY / relative, digest)
        checked(BACKUP / relative, digest)
        copy_verified(PRIMARY / relative, BACKUP / relative)
    manifest = json.loads(
        (BACKUP / (Path(ASSET_NAME) / "control/expert_manifest.json")).read_bytes()
    )
    admission = json.loads(
        (BACKUP / (Path(ASSET_NAME) / "control/pool_admission.json")).read_bytes()
    )
    experts = set().union(*map(set, TABLES.values())) - {"Strategic"}
    if admission["status"] != "TECHNICAL_PASS" or not experts <= set(
        admission["training_candidates"]
    ):
        raise ValueError("frozen tables include an unadmitted expert")
    hashes = {
        **RECEIPTS,
        **{Path(ASSET_NAME) / file: digest for file, digest in manifest["files"].items()},
    }
    for relative, digest in hashes.items():
        checked(PRIMARY / relative, digest)
        checked(BACKUP / relative, digest)
        copy_verified(PRIMARY / relative, BACKUP / relative)
        copy_verified(BACKUP / relative, cold / relative)
    return cold / ASSET_NAME, {p.as_posix(): h for p, h in hashes.items()}


def seed_audit() -> dict[str, Any]:
    proposed = {
        split: [derive_seed(f"{split}/{i}") for i in range(count)]
        for split, count in (
            ("eng", ENGINEERING_COUNT),
            ("train", TRAIN_COUNT),
            ("confirm", CONFIRM_COUNT),
        )
    }
    all_seeds = [seed for domain in proposed.values() for seed in domain]
    if len(all_seeds) != len(set(all_seeds)):
        raise ValueError("new seed domains collide")
    # Audit the archived registries and directly derivable N08/N09/N10 panel domains.
    audited = {}
    for path in sorted(PRIMARY.rglob("*seed*audit*.json")):
        if RUN in path.parts:
            continue
        raw = path.read_bytes()
        audited[path.relative_to(PRIMARY).as_posix()] = hashlib.sha256(raw).hexdigest()
        import re

        integers = {int(x) for x in re.findall(rb"(?<![\w.])\d+(?![\w.])", raw)}
        if integers.intersection(all_seeds):
            raise ValueError(f"seed collision in archived registry {path.name}")
    for prefix, count in (
        ("pr-final-20261202-policy-ensemble-n8", 48),
        ("pr-final-20261202-economic-confirm-n10", 96),
        ("pr-final-20261202-settler-capacity-n9", 48),
    ):
        previous = {
            int(hashlib.sha256(f"{prefix}/{i}".encode("ascii")).hexdigest()[:15], 16)
            for i in range(count)
        }
        if previous.intersection(all_seeds):
            raise ValueError("past confirmation seed overlap")
    if max(all_seeds) >= 2**60:
        raise ValueError("reserved formal seed domain overlap")
    return {"seeds": proposed, "audited_registries": audited, "reserved_domain_start": 2**60}


def resources() -> dict[str, int]:
    available = psutil.virtual_memory().available
    disk = {drive: shutil.disk_usage(f"{drive}:/").free for drive in "CDF"}
    if available < 6 * 2**30 or any(
        disk[d] < limit * 2**30 for d, limit in zip("CDF", (15, 30, 15), strict=True)
    ):
        raise RuntimeError("resource reserve reached")
    return {"available_ram": available, **{f"free_{key}": value for key, value in disk.items()}}


def action_scores(
    heads: list[ResidualHead], hidden: np.ndarray, rows: np.ndarray, logits: np.ndarray
) -> np.ndarray:
    if not heads:
        return logits
    with torch.inference_mode():
        inputs = torch.from_numpy(hidden).unsqueeze(0), torch.from_numpy(rows).unsqueeze(0)
        deltas = [head(*inputs)[0].numpy().astype(np.float64) for head in heads]
    return logits.astype(np.float64) + np.mean(deltas, axis=0)


class Driver:
    def __init__(self, assets: Path, absolute_end: float, commit: str) -> None:
        self.assets, self.absolute_end, self.commit = assets, absolute_end, commit
        torch.set_num_threads(1)
        self.policy = FrozenN08Y(assets)
        self.heads: dict[str, list[ResidualHead]] = {}

    def play(
        self,
        lane: Lane,
        deadline: Deadline,
        variant: str = "A",
        *,
        rng: random.Random | None = None,
        trace: list[int] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        opportunities = 0
        root = None
        decisions = []
        env = lane.env
        while not env.done:
            deadline.check()
            actor = lane.seat
            decision = env.state.pending_decision
            mask = env.action_mask(actor)
            if decision.kind == DecisionKind.CHOOSE_BUILDING_OR_PASS:
                hidden, rows, logits = self.policy.builder(env, mask)
                original, _ = select(logits, rows)
                legal_ids = np.flatnonzero(rows[:, 0])
                if rng is not None and len(legal_ids) > 1:
                    opportunities += 1
                    if rng.randrange(opportunities) == 0:
                        snap = lane.snapshot()
                        snap["actions"] = list(snap["actions"])
                        root = dict(
                            snapshot=snap,
                            hidden=hidden,
                            rows=rows,
                            logits=logits,
                            original=original,
                        )
                scores = action_scores(self.heads.get(variant, []), hidden, rows, logits)
                actual, scored = select(scores, rows)
                if variant == "A" and actual != self.policy.choose(
                    env.observe(actor), decision, mask
                ):
                    raise ValueError("zero residual differs from s0M")
                decisions.append(
                    dict(
                        semantic_index=len(lane.actions),
                        original=original,
                        actual=actual,
                        scores=scored,
                        round=decision.round_index,
                        public_end=bool(env.state.triggered_end_conditions),
                    )
                )
            else:
                actual = self.policy.choose(env.observe(actor), decision, mask)
            if trace is not None:
                trace.append(actual)
            lane.transition(actual)
        result = lane.result()
        events = env.state.events
        buildings = [
            (i, event)
            for i, event in enumerate(events)
            if isinstance(event, BuildingBuilt) and event.player == lane.seat
        ]
        result["purchases"] = []
        for index, event in buildings:
            good = BUILDING_CATALOG[event.building].production_good
            own_goods = [
                amount
                for future in events[index + 1 :]
                if isinstance(future, GoodsProduced) and future.player == lane.seat
                for kind, amount in future.goods
                if kind == good
            ]
            result["purchases"].append(
                {
                    "building": event.building.value,
                    "cost": event.cost_paid,
                    "good": None if good is None else good.value,
                    "produced_after_purchase": sum(own_goods),
                }
            )
        result["builder_decisions"] = decisions
        result["eligible_root_count"] = opportunities
        return result, root

    def run_case(self, split: str, table: str, index: int, seat: int) -> dict[str, Any]:
        deadline = Deadline(self.absolute_end, 280)
        path = case_path(split, table, index, seat)
        spec = spec_for(split, table, index, seat)
        previous = read_case(path)
        if previous:
            if previous["spec"] != spec or previous["commit"] != self.commit:
                raise ValueError(f"wrong case identity: {path}")
            return dict(status="resumed", games=0)
        before = resources()
        start = time.monotonic()
        result = dict(commit=self.commit, spec=spec)
        if split == TRAIN_DIRECT:
            rng = random.Random(derive_seed(f"root/{table}/{seat}/{index}"))
            baseline, root = self.play(Lane(self.assets, spec), deadline, rng=rng)
            result.update(baseline=baseline, root=None)
            fragments = []
            if root is not None:
                for slot in np.flatnonzero(root["rows"][:, 0]):
                    action = SLOTS[slot]
                    # The restore and transition mutate these containers.
                    snap = dict(root["snapshot"], actions=list(root["snapshot"]["actions"]))
                    fork = Lane.restore(self.assets, snap)
                    prefix = len(fork.actions)
                    fork.transition(action)
                    terminal, _ = self.play(fork, deadline)
                    if (
                        action == root["original"]
                        and terminal["state_hash"] != baseline["state_hash"]
                    ):
                        raise ValueError("restored original branch differs from unbranched A")
                    terminal["actions"] = terminal["actions"][prefix:]
                    fragments.append({"action": action, "terminal": terminal})
                result["root"] = {
                    "hidden": root["hidden"].tolist(),
                    "rows": root["rows"].tolist(),
                    "logits": root["logits"].tolist(),
                    "prefix": len(root["snapshot"]["actions"]),
                    "original": root["original"],
                    "fragments": fragments,
                }
            games = 1 + len(fragments)
        else:
            result["arms"] = {
                arm: self.play(Lane(self.assets, spec), deadline, variant=arm)[0] for arm in ARMS
            }
            games = len(ARMS)
        deadline.check()
        result["seconds"] = time.monotonic() - start
        result["resources"] = {
            "before": before,
            "after": resources(),
            "worker_rss": psutil.Process().memory_info().rss,
        }
        save_case(path, result)
        return dict(status="played", games=games)


def qualify(driver: Driver) -> dict[str, Any]:
    fixture = Path("engineering/T_X/seed00_seat0.json.gz")
    primary, backup = (root / N08_ORIGINAL / fixture for root in (PRIMARY, BACKUP))
    if sha(primary) != "903da0ef921beb1967e7ff7c524e2d4f646d7280ed3805faad5ee2a16d10e68d":
        raise ValueError("historical N08 qualification changed")
    copy_verified(primary, backup)
    record = json.loads(gzip.decompress(backup.read_bytes()))
    original = record["scene"]["Y"]
    actual: list[int] = []
    deadline = Deadline(driver.absolute_end, 280)
    baseline, _ = driver.play(Lane(driver.assets, record["spec"]), deadline, trace=actual)
    if (
        baseline["actions"] != original["actions"]
        or baseline["state_hash"] != original["state_hash"]
        or (actual != [c["actual_action_id"] for c in original["focal_choices"]])
    ):
        raise ValueError("reference N08_Y trajectory differs")
    covered: set[str] = set()
    latencies = {}
    for arm in ("B", "C"):
        torch.manual_seed(0)
        head = ResidualHead(arm, driver.policy.hidden_size)
        driver.heads[arm] = [head] * 3
        trace: list[int] = []
        zero, _ = driver.play(
            Lane(driver.assets, record["spec"]), deadline, variant=arm, trace=trace
        )
        if trace != actual or zero["builder_decisions"] != baseline["builder_decisions"]:
            raise ValueError(f"zero-residual {arm} alters frozen N08_Y")
    driver.heads.clear()
    # Exercise masked alternatives, ties, hidden-information invariance and phase routing.
    builder_checks = 0
    for index in range(ENGINEERING_COUNT):
        lane = Lane(driver.assets, spec_for("eng", "T_X", index, index % 4))
        while not lane.env.done:
            deadline.check()
            env = lane.env
            state = env.state
            mask = env.action_mask(lane.seat)
            decision = state.pending_decision
            action = driver.policy.choose(env.observe(lane.seat), decision, mask)
            if decision.kind == DecisionKind.UNIVERSITY_OPTION:
                covered.add("university")
            if decision.kind == DecisionKind.CHOOSE_BUILDING_OR_PASS:
                hidden, rows, logits = driver.policy.builder(env, mask)
                chosen, scores = select(logits, rows)
                if (
                    chosen != action
                    or [score[0] for score in scores] != np.flatnonzero(mask).tolist()
                ):
                    raise ValueError("Builder scoring or mask differs from the engine")
                if len(scores) == 1:
                    assert scores == [[PASS, scores[0][1], 1.0]]
                    covered.add("only_pass")
                else:
                    covered.add("multiple")
                    test = np.zeros(len(SLOTS), dtype=float)
                    assert select(test, rows)[0] == min(score[0] for score in scores)
                    test[SLOT_BY_ID[PASS]] = 1.0
                    assert select(test, rows)[0] == PASS
                    if not latencies:
                        for arm in ("B", "C"):
                            head = ResidualHead(arm, hidden.shape[0]).eval()
                            elapsed = []
                            for _ in range(101):
                                start = time.perf_counter()
                                select(action_scores([head] * 3, hidden, rows, logits), rows)
                                elapsed.append(time.perf_counter() - start)
                            latencies[arm] = float(np.median(elapsed[1:]) * 1e6)
                    if "only_pass" not in covered:
                        supply = state.building_supply.copy()
                        state.building_supply.update(dict.fromkeys(supply, 0))
                        try:
                            only = driver.policy.builder(env, env.action_mask(lane.seat))
                            expected = [[PASS, float(only[2][SLOT_BY_ID[PASS]]), 1.0]]
                            assert select(only[2], only[1]) == (PASS, expected)
                            covered.update(("only_pass", "supply_limit"))
                        finally:
                            state.building_supply.update(supply)
                    if "university" not in covered and state.colonist_supply:
                        from copy import deepcopy

                        example = deepcopy(env)
                        example.state.players[lane.seat].buildings.append(
                            BuildingInstance(BuildingKind.UNIVERSITY, colonists=1)
                        )
                        from n08y_builder_heads import CODEC

                        purchase = CODEC.decode(next(row[0] for row in scores if row[0] != PASS))
                        assert isinstance(purchase, BuildBuilding)
                        apply_action(example.state, purchase)
                        next_decision = example.state.pending_decision
                        assert next_decision.kind == DecisionKind.UNIVERSITY_OPTION
                        next_mask = example.action_mask(lane.seat)
                        assert sum(next_mask) == 2 and next_mask[PASS]
                        assert next_mask[
                            driver.policy.choose(
                                example.observe(lane.seat), next_decision, next_mask
                            )
                        ]
                        covered.add("university")
                if state.triggered_end_conditions:
                    covered.add("public_end")
                deck = list(state.plantation_deck)
                opponent = state.players[(lane.seat + 1) % 4]
                vp = opponent.secret_vp
                state.plantation_deck.reverse()
                opponent.secret_vp += 1
                try:
                    perturbed = driver.policy.builder(env, mask)
                    if not all(
                        np.array_equal(x, y)
                        for x, y in zip(perturbed, (hidden, rows, logits), strict=True)
                    ):
                        raise ValueError("hidden-state perturbation changed scoring input")
                finally:
                    state.plantation_deck[:] = deck
                    opponent.secret_vp = vp
                builder_checks += 1
            lane.transition(action)
        lane.result()
    if not {"multiple", "only_pass", "university", "public_end"} <= covered:
        raise ValueError(f"real engineering games lack legal Builder coverage: {covered}")
    return dict(
        historical_hash=baseline["state_hash"],
        actions=len(actual),
        builder_checks=builder_checks,
        coverage=sorted(covered),
        median_head_and_selection_us=latencies,
    )


def train(assets: Path, commit: str, absolute_end: float) -> dict[str, str]:
    roots = []
    for table in MAIN_TABLES:
        for index in range(TRAIN_COUNT):
            for seat in range(4):
                case = read_case(case_path("train", table, index, seat))
                if case is None or case["commit"] != commit:
                    raise ValueError("training case missing or from a different source")
                if case["root"] is not None:
                    roots.append(case["root"])
    tensors = [
        torch.tensor(np.asarray([root[key] for root in roots], np.float32))
        for key in ("hidden", "rows", "logits")
    ]
    hidden, rows, original = tensors
    legal = rows[..., 0].bool()
    targets = torch.full(original.shape, -torch.inf)
    for i, root in enumerate(roots):
        indices = [SLOT_BY_ID[part["action"]] for part in root["fragments"]]
        if indices != torch.nonzero(legal[i]).flatten().tolist():
            raise ValueError("training fork set differs from legal actions")
        targets[i, indices] = torch.tensor(
            [-2.0 * part["terminal"]["rank"] for part in root["fragments"]]
        )
    targets = targets.softmax(dim=1)
    dataset_hash = hashlib.sha256(encoded(roots)).hexdigest()
    identity = {}
    for arm in ("B", "C"):
        for replica in REPLICAS:
            result_path = Path("models") / f"{arm}{replica}.pt"
            prior = pair_bytes(result_path)
            if prior is not None:
                payload = torch.load(io.BytesIO(prior), map_location="cpu", weights_only=True)
                if (payload["commit"], payload["dataset_sha256"], payload["step"]) != (
                    commit,
                    dataset_hash,
                    UPDATES,
                ):
                    raise ValueError("trained checkpoint belongs to another dataset or source")
                identity[result_path.stem] = hashlib.sha256(prior).hexdigest()
                continue
            torch.manual_seed(replica)
            head = ResidualHead(arm, hidden.shape[1])
            optimizer = torch.optim.AdamW(head.parameters(), lr=0.001, weight_decay=0.0001)
            rng = torch.Generator().manual_seed(replica)
            loss_history = []
            for _ in range(UPDATES):
                if time.time() >= absolute_end:
                    raise TimeoutError("training window expired")
                indices = torch.randint(len(roots), (32,), generator=rng)
                live = legal[indices]
                logits = original[indices] + head(hidden[indices], rows[indices])
                log_p = (
                    logits.masked_fill(~live, -torch.inf).log_softmax(dim=1).masked_fill(~live, 0)
                )
                loss = -(targets[indices] * log_p).sum(dim=1).mean()
                if not loss.isfinite():
                    raise ValueError("nonfinite Builder loss")
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(head.parameters(), 1.0, error_if_nonfinite=True)
                optimizer.step()
                loss_history.append(loss.item())
            buffer = io.BytesIO()
            torch.save(
                dict(
                    arm=arm,
                    replica=replica,
                    step=UPDATES,
                    commit=commit,
                    dataset_sha256=dataset_hash,
                    state=head.state_dict(),
                    optimizer=optimizer.state_dict(),
                    rng=rng.get_state(),
                    loss=loss_history,
                    roots=len(roots),
                    labels=int(legal.sum()),
                    width=head.scorer[0].out_features,
                ),
                buffer,
            )
            pair_bytes(result_path, buffer.getvalue())
            identity[result_path.stem] = hashlib.sha256(buffer.getvalue()).hexdigest()
            print(
                f"trained {result_path.stem} on {len(roots)} roots and {int(legal.sum())} labels",
                flush=True,
            )
    return identity


_worker: Driver | None = None


def setup_worker(assets: Path, end: float, commit: str, frozen_heads: dict[str, str]) -> None:
    global _worker
    _worker = Driver(assets, end, commit)
    for name, digest in frozen_heads.items():
        path = BACKUP / RUN / "models" / f"{name}.pt"
        payload = torch.load(checked(path, digest), map_location="cpu", weights_only=True)
        head = ResidualHead(name[0], _worker.policy.hidden_size)
        head.load_state_dict(payload["state"])
        _worker.heads.setdefault(name[0], []).append(head.eval())


def worker_case(case: tuple[str, str, int, int]) -> dict[str, Any]:
    assert _worker is not None
    return _worker.run_case(*case)


def run_pool(
    split: str, assets: Path, end: float, commit: str, workers: int, frozen_heads: dict[str, str]
) -> None:
    cases = [
        (split, table, index, seat)
        for index in range(TRAIN_COUNT if split == "train" else CONFIRM_COUNT)
        for table in (MAIN_TABLES if split == "train" else TABLES)
        for seat in range(4)
    ]
    pending_cases = iter(cases)
    count = game_count = 0
    with ProcessPoolExecutor(
        max_workers=workers, initializer=setup_worker, initargs=(assets, end, commit, frozen_heads)
    ) as pool:
        active = {}
        try:
            while count < len(cases):
                if end - time.time() < 285:
                    raise TimeoutError("window no longer fits a bounded case and exit")
                resource = resources()
                tree_rss = sum(p.memory_info().rss for p in psutil.Process().children())
                while len(active) < workers and tree_rss < 6 * 2**30:
                    case = next(pending_cases, None)
                    if case is None:
                        break
                    active[pool.submit(worker_case, case)] = case
                if not active:
                    raise MemoryError("worker reserve does not admit another case")
                done, _ = wait(active, timeout=5, return_when=FIRST_COMPLETED)
                for future in done:
                    active.pop(future)
                    outcome = future.result()
                    count += 1
                    game_count += outcome["games"]
                    if count % 16 == 0 or count == len(cases):
                        print(
                            f"{split} {count}/{len(cases)} cases, {game_count} newly played games, "
                            f"available RAM {resource['available_ram'] / 2**30:.2f} GiB",
                            flush=True,
                        )
        finally:
            for future in active:
                future.cancel()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--until", required=True, help="absolute ISO 8601 end with offset")
    parser.add_argument("--workers", type=int, default=6, choices=range(1, 9))
    parser.add_argument("--qualify-only", action="store_true")
    parser.add_argument("--inside-job", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    end = datetime.fromisoformat(args.until)
    if end.utcoffset() is None:
        parser.error("--until requires the timezone offset")
    until = end.timestamp()
    torch.set_num_threads(1)
    if args.inside_job:
        run_experiment(until, args.workers, args.qualify_only)
    else:
        with controller_lock(BACKUP / RUN):
            supervise(until)


def supervise(until: float) -> None:
    start = time.time()
    monotonic_end = time.monotonic() + (until - start)
    job = Job()
    observed: set[int] = set()
    child = None
    failure = None
    try:
        child = subprocess.Popen(
            [sys.executable, __file__, *sys.argv[1:], "--inside-job"],
            cwd=ROOT,
            env={**os.environ, "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "PYTHONUTF8": "1"},
            creationflags=0x08000004,
        )
        job.resume(child)
        while child.poll() is None:
            observed.update(job.pids())
            if time.time() >= until or time.monotonic() >= monotonic_end:
                raise TimeoutError("native Builder experiment cutoff")
            time.sleep(0.5)
    except BaseException as exc:
        failure = repr(exc)
        raise
    finally:
        job.close()
        if child is not None:
            child.wait(timeout=5)
        save_case(
            Path("launches") / f"{int(start * 1000)}.json.gz",
            dict(
                start=start,
                end=time.time(),
                cutoff=until,
                observed_pids=sorted(observed),
                exit_code=None if child is None else child.returncode,
                failure=failure,
            ),
        )
    if child.returncode:
        raise SystemExit(child.returncode)


def run_experiment(until: float, workers: int, qualify_only: bool) -> None:
    resources()
    commit = sources()
    assets, hashes = intake()
    frozen = Driver(assets, until, commit)
    widths = {}
    for arm in ("B", "C"):
        head = ResidualHead(arm, frozen.policy.hidden_size)
        widths[arm] = {
            "width": head.scorer[0].out_features,
            "head_parameters": sum(p.numel() for p in head.scorer.parameters()),
        }
    save_case(
        Path("freeze.json.gz"),
        dict(
            commit=commit,
            torch=torch.__version__,
            inputs=hashes,
            widths=widths,
            seed_audit=seed_audit(),
            ruleset="basic-4p-v2",
            observation_schema=2,
            action_schema=3,
        ),
    )
    qualification_path = Path("qualification.json.gz")
    qualification = read_case(qualification_path)
    if qualification is None:
        qualification = qualify(frozen)
        save_case(qualification_path, qualification)
    print("qualification passed", qualification, flush=True)
    if qualify_only:
        return
    run_pool(TRAIN_DIRECT, assets, until, commit, workers, {})
    trained = train(assets, commit, until)
    save_case(Path("model-freeze.json.gz"), dict(commit=commit, trained=trained))
    run_pool("confirm", assets, until, commit, workers, trained)
    from summarize_n08y_builder import summarize

    summary = summarize(commit)
    save_case(Path("summary.json.gz"), summary)
    print(json.dumps(summary["decision"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
