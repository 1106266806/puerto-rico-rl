"""Execute the frozen N08_Y depth/width comparison and its staged decision."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import random
import re
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import numpy as np  # noqa: E402
import torch  # noqa: E402
from experiment_ops.core import Deadline, checked  # noqa: E402
from experiment_ops.native import controller_lock  # noqa: E402

import run_n08y_role_confirm as confirm  # noqa: E402
import run_n08y_role_screen as screen  # noqa: E402
import run_n08y_role_training as training  # noqa: E402
from n08y_role_models import (  # noqa: E402
    ROLE_IDS,
    ROLE_SLOT,
    StageTwoPolicy,
    architecture,
    baseline_role_scores,
    centered_scores,
    encode_rows,
    role_loss,
    select_role,
)

RUN = "N08Y_ROLE_DEPTH_WIDTH_01"
DOMAIN = "pr-n08y-role-depth-width-v1"
PRIOR = screen.RUN
CONTROL = Path("control")
DATA_PATH = Path("stage2/shared-dataset.json.gz")
DATA_SHA = "42e2528a6dbbd210e441159deb8afe0925b04f129b31fa2e703af3b9045a8ad1"
SIZES = {"probe": 48, "confirm": 128}
MODELS = ("S", "D", "W")
ARMS = ("A", *MODELS)
PAIRS = (("D", "S"), ("W", "S"), ("D", "W"))
CONFIRM_PAIRS = (("D", "A"), ("W", "A"), *PAIRS)
ARCH = {
    "dimensions": {
        "S": {"width": 64, "layers": 2},
        "D": {"width": 64, "layers": 4},
        "W": {"width": 88, "layers": 2},
    },
    "parameters": {"S": 85_505, "D": 152_449, "W": 155_585},
}
PROTOCOL = "reports/report292_N08_Y_ROLE_DEPTH_WIDTH_DESIGN.md"
AUTHORIZATION = "prompts/prompt221_N08_Y_ROLE_DEPTH_WIDTH_EXECUTION.md"
ASSETS = screen.BACKUP / screen.ASSET_NAME


def frozen_source() -> str:
    commit = training.frozen_source()
    paths = (
        str(Path(__file__).relative_to(ROOT)),
        "scripts/run_n08y_role_confirm.py",
        PROTOCOL,
        AUTHORIZATION,
    )
    status = subprocess.check_output(["git", "status", "--porcelain", "--", *paths], cwd=ROOT)
    if status:
        raise ValueError("depth/width source changed after local backup")
    for path in paths:
        subprocess.check_output(
            ["git", "cat-file", "-t", f"{commit}:{Path(path).as_posix()}"], cwd=ROOT
        )
    return commit


def configured() -> None:
    screen.RUN = RUN
    screen.DOMAIN = DOMAIN
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)


def prior_copy(path: Path, expected: str | None = None) -> bytes:
    main, backup = (folder / PRIOR / path for folder in (screen.PRIMARY, screen.BACKUP))
    digest = expected or backup.with_suffix(backup.suffix + ".sha256").read_text().strip()
    raw = checked(backup, digest).read_bytes()
    checked(main, digest)
    if os.path.samestat(main.stat(), backup.stat()):
        raise ValueError(f"archived copies alias: {path}")
    return raw


def dataset() -> list[torch.Tensor]:
    value = json.loads(gzip.decompress(prior_copy(DATA_PATH, DATA_SHA)))
    rows = torch.tensor(value["rows"], dtype=torch.float32)
    legal = torch.tensor(value["legal"], dtype=torch.bool)
    original = torch.tensor(value["original"], dtype=torch.long)
    target = torch.tensor(value["target"], dtype=torch.float32)
    if (
        rows.shape != (training.ROOTS, 15, 159)
        or legal.shape != target.shape
        or legal.shape != (training.ROOTS, 7)
        or int(legal.sum()) != 4189
        or not legal.gather(1, original[:, None]).all()
        or target.gather(1, original[:, None]).count_nonzero()
        or target.masked_select(~legal).count_nonzero()
        or not torch.isfinite(rows).all()
        or not torch.isfinite(target).all()
    ):
        raise ValueError("archived training array fails its frozen contract")
    return [rows, legal, original, target]


def register(commit: str, end: float, workers: int) -> dict[str, Any]:
    if screen.RUN != PRIOR:
        raise ValueError("must audit old seed domains before opening the new experiment")
    audit = screen.verify_seeds()
    builder = screen.builder_seed_audit()
    occupied = {
        s for domain in (*audit["domains"].values(), *builder["seeds"].values()) for s in domain
    }
    for relative, digest in audit["registry_sha256"].items():
        raw = checked(screen.PRIMARY / relative, digest).read_bytes()
        occupied.update(int(x) for x in re.findall(rb"(?<![\w.])\d+(?![\w.])", raw))
    for prefix, count in (
        ("policy-ensemble-n8", 48),
        ("economic-confirm-n10", 96),
        ("settler-capacity-n9", 48),
        ("role-economy-n5", 48),
        ("role-router-n6", 48),
    ):
        occupied.update(
            int(hashlib.sha256(f"pr-final-20261202-{prefix}/{i}".encode()).hexdigest()[:15], 16)
            for i in range(count)
        )
    assets = screen.verify_assets()
    configured()
    specs = {}
    skipped = {}
    for split, count in SIZES.items():
        index = 0
        panel = []
        skipped[split] = []
        tables = screen.MAIN_TABLES if split == "probe" else tuple(screen.TABLES)
        for ordinal in range(count):
            while screen.seed(f"{split}/{index}") in occupied:
                skipped[split].append(index)
                index += 1
            for table in tables:
                for seat in range(4):
                    spec = screen.specification(split, table, ordinal, seat)
                    spec.update(seed=screen.seed(f"{split}/{index}"), seed_index=index)
                    panel.append(spec)
            occupied.add(screen.seed(f"{split}/{index}"))
            index += 1
        specs[split] = panel
    manifest = dict(
        commit=commit,
        cutoff=end,
        workers=workers,
        protocol=PROTOCOL,
        authorization=AUTHORIZATION,
        architecture=ARCH,
        dataset_sha256=DATA_SHA,
        specs=specs,
        skipped=skipped,
        assets=assets,
        audited_registries=audit["registry_sha256"],
        prior_seeds=audit["domains"],
        torch=str(torch.__version__),
        numpy=np.__version__,
    )
    screen.save(CONTROL / "freeze.json.gz", manifest)
    return manifest


@torch.inference_mode()
def scores(models: list, rows: torch.Tensor, original: torch.Tensor) -> np.ndarray:
    return np.mean(
        [centered_scores(model, rows, original).numpy() for model in models],
        axis=0,
        dtype=np.float64,
    )


def engineering(data: list[torch.Tensor], commit: str) -> dict[str, Any]:
    rows, legal, original, target = data
    base = screen.FrozenN08Y(ASSETS)
    models = {arm: [training.model_for(arm, i, ARCH).eval() for i in range(3)] for arm in MODELS}
    old_arm = training.model_for("C", 0, architecture())
    if any(
        not torch.equal(p, q)
        for p, q in zip(old_arm.parameters(), models["S"][0].parameters(), strict=True)
    ):
        raise ValueError("2x64 initialization differs")
    for left, right in zip(models["S"], models["D"], strict=True):
        for left_param, right_param in zip(left.parameters(), right.parameters(), strict=False):
            if not torch.equal(left_param, right_param):
                raise ValueError("shared 64-wide initial layers differ")
    for arm in MODELS:
        loss = role_loss(models[arm][0], rows[:32], original[:32], legal[:32], target[:32])
        loss.backward()
        if not torch.isfinite(loss) or not all(
            p.grad is not None and torch.isfinite(p.grad).all() for p in models[arm][0].parameters()
        ):
            raise ValueError("invalid masked loss or gradient")

    wrappers = {arm: StageTwoPolicy(base, group) for arm, group in models.items()}
    legal_checked = nonrole_checked = 0
    for table, index, seat in screen.QUALIFICATION_CASES:
        relative = Path("eng", table, f"{index:03d}-{seat}.json.gz")
        case = json.loads(gzip.decompress(prior_copy(relative)))
        env = training.engineering_env(case)
        root = case["root"]
        feature, mask, action = training.tensor_row(root, seat, base)
        env.state.plantation_deck.reverse()
        env.state.players[(seat + 1) % 4].secret_vp += 7
        changed = encode_rows(
            env.observe_structured(seat),
            seat,
            mask,
            baseline_role_scores(base, env.observe(seat)),
            action,
        )
        if not np.array_equal(feature, changed) or any(
            policy.choose(env) != root["original"] for policy in wrappers.values()
        ):
            raise ValueError("hidden state or zero output affected selection")
        legal_checked += len(root["legal"])
        for action_id, _ in root["legal"]:
            env = training.engineering_env(case)
            env.step(action_id)
            decision = env.state.pending_decision
            if decision is None or decision.kind.value == "choose_role":
                continue
            actor = env.agent_selection
            expected = base.choose(env.observe(actor), decision, env.action_mask())
            if any(policy.choose(env) != expected for policy in wrappers.values()):
                raise ValueError("non-role routing differs")
            nonrole_checked += 1
    mask = np.array([True, True, True, True, False, False, False])
    if not nonrole_checked or select_role(np.array([0, 0.10, 0.10, 0, 99, 0, 0]), mask, 0) != 0:
        raise ValueError("insufficient routing coverage or threshold mismatch")
    predicted = np.array([0, 0.11, 0.11, 0, 99, 0, 0])
    by_id = min((1, 2), key=lambda i: ROLE_IDS[i])
    if select_role(predicted, mask, 0) != by_id:
        raise ValueError("stable role tie failed")
    return dict(
        commit=commit,
        status="PASS",
        parameters=ARCH["parameters"],
        legal_checked=legal_checked,
        nonrole_checked=nonrole_checked,
        resource_snapshot=screen.resources(),
    )


def train_all(data: list[torch.Tensor], manifest: dict[str, Any], end: float) -> dict[str, Any]:
    finals = []
    for arm in MODELS:
        for replica in training.REPLICAS:
            screen.resources()
            finals.append(training.fit(arm, replica, ARCH, data, DATA_SHA, end, manifest["commit"]))
    for replica in training.REPLICAS:
        if len({r["sampling_sha256"] for r in finals if r["replica"] == replica}) != 1:
            raise ValueError("same-replica batches differ")

    rows, legal, original, labels = data
    driver = confirm.Driver({**manifest, "ends": finals}, end)
    errors = []
    old_arch = architecture()
    old_models = []
    with torch.inference_mode():
        for replica, current in enumerate(driver.policies["S"].models):
            raw = prior_copy(training.checkpoint_path("C", replica, training.UPDATES))
            saved = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)
            if saved["identity"]["dataset_sha256"] != DATA_SHA or saved["step"] != training.UPDATES:
                raise ValueError("previous model has a different training origin")
            old = training.model_for("C", replica, old_arch).eval()
            old.load_state_dict(saved["model"], strict=True)
            old_models.append(old)
            errors.append(
                float(
                    (
                        centered_scores(old, rows, original)
                        - centered_scores(current, rows, original)
                    )
                    .abs()
                    .max()
                )
            )
        old_chosen = [
            select_role(p, mask, int(origin))
            for p, mask, origin in zip(
                scores(old_models, rows, original), legal.numpy(), original, strict=True
            )
        ]
        train_metrics = {}
        for arm, policy in driver.policies.items():
            predicted = scores(policy.models, rows, original)
            selected = [
                select_role(p, mask, int(origin))
                for p, mask, origin in zip(predicted, legal.numpy(), original, strict=True)
            ]
            if arm == "S" and (max(errors) > 1e-6 or selected != old_chosen):
                raise ValueError(f"2x64 previous checkpoint did not reproduce: {errors}")
            train_metrics[arm] = dict(
                huber=float(
                    torch.nn.functional.huber_loss(
                        torch.tensor(predicted), labels, reduction="none"
                    )
                    .masked_fill(~legal, 0)
                    .sum(dim=1)
                    .div(legal.sum(dim=1))
                    .mean()
                ),
                changed=int(np.count_nonzero(np.asarray(selected) != original.numpy())),
                gain=float(labels[torch.arange(training.ROOTS), selected].mean()),
            )
    for arm, policy in driver.policies.items():
        timings = []
        for table, index, seat in screen.QUALIFICATION_CASES:
            relative = Path("eng", table, f"{index:03d}-{seat}.json.gz")
            case = json.loads(gzip.decompress(prior_copy(relative)))
            env = training.engineering_env(case)
            policy.choose(env)
            for _ in range(24):
                start = time.perf_counter()
                action = policy.choose(env)
                timings.append(1000 * (time.perf_counter() - start))
                if not env.action_mask()[action]:
                    raise ValueError("loaded model produced an illegal role")
        train_metrics[arm]["role_call_ms_p50_p95"] = np.quantile(timings, [0.5, 0.95]).tolist()
    return dict(
        commit=manifest["commit"],
        ends=finals,
        old_score_max_errors=errors,
        training_metrics=train_metrics,
        updates=sum(r["updates"] for r in finals),
    )


def worker_init(manifest: dict, end: float) -> None:
    global driver
    configured()
    driver = confirm.Driver(manifest, end)


def probe_case(spec: dict, deadline: Deadline) -> dict:
    source, root = screen.source_game(ASSETS, spec, driver.base, deadline, qualify=False)
    feature, legal, original = training.tensor_row(root, spec["seat"], driver.base)
    inputs = torch.as_tensor(feature)[None, ...]
    predictions = {
        arm: scores(policy.models, inputs, torch.tensor([original]))[0].tolist()
        for arm, policy in driver.policies.items()
    }
    for p in predictions.values():
        select_role(np.asarray(p), legal, original)
    screen.save(
        CONTROL / "predictions" / screen.case_path(spec),
        dict(
            commit=driver.commit,
            spec=spec,
            original=root["original"],
            legal=root["legal"],
            predictions=predictions,
        ),
    )
    worlds = [
        screen.fork_batch(ASSETS, spec, root, rep, driver.base, deadline) for rep in range(1, 9)
    ]
    return dict(source=source, root=root, worlds=worlds, predictions=predictions)


def work(spec: dict) -> int:
    screen.resources()
    deadline = Deadline(driver.end - 30, screen.MAX_CASE_SECONDS)
    if spec["split"] == "probe":
        row = probe_case(spec, deadline)
        count = len(row["root"]["legal"]) * 8 + 1
    else:
        arms = {arm: driver.play(spec, arm, deadline, shadow=arm == "A") for arm in ARMS}
        first = {a + b: confirm.divergence(arms[b], arms[a], a, b) for a, b in CONFIRM_PAIRS}
        row = dict(arms=arms, first=first)
        count = len(arms)
    deadline.check()
    screen.save(screen.case_path(spec), dict(spec=spec, commit=driver.commit, **row))
    return count


def collect(split: str, manifest: dict, end: float, workers: int) -> None:
    specs = manifest["specs"][split]
    pending = []
    done = 0
    terminals = 0
    for spec in specs:
        saved = confirm.load_case(spec, manifest["commit"])
        if saved is None:
            pending.append(spec)
        else:
            done += 1
            terminals += (
                len(saved["root"]["legal"]) * 8 + 1 if split == "probe" else len(saved["arms"])
            )
    queued = iter(pending)
    live = set()
    with ProcessPoolExecutor(
        max_workers=workers, initializer=worker_init, initargs=(manifest, end)
    ) as pool:
        while done < len(specs):
            while len(live) < workers and (spec := next(queued, None)) is not None:
                screen.resources()
                if time.time() + screen.MAX_CASE_SECONDS + 55 >= end:
                    raise TimeoutError("remaining window cannot admit a bounded scene")
                live.add(pool.submit(work, spec))
            finished, live = wait(live, return_when=FIRST_COMPLETED)
            for task in finished:
                terminals += task.result()
                done += 1
                if done == 1 or done % 8 == 0 or done == len(specs):
                    print(
                        f"{split} {done}/{len(specs)} scenes; {terminals} natural terminals",
                        flush=True,
                    )


def bootstrap(n: int) -> np.ndarray:
    generator = random.Random(20261211)
    return np.asarray([[generator.randrange(n) for _ in range(n)] for _ in range(10_000)])


def effect(delta: np.ndarray, draws: np.ndarray, alpha: float) -> dict:
    means = delta[draws].mean(axis=1)
    ci = np.quantile(means, [alpha / 2, 1 - alpha / 2], method="linear")
    return dict(mean=float(delta.mean()), ci=ci.tolist())


def exceeds(result: dict, minimum: float) -> bool:
    return result["mean"] >= minimum and result["ci"][0] > 0


def probe_result(manifest: dict) -> dict:
    n = SIZES["probe"]
    # The last axis stores forced ranking and actual gated action, respectively.
    values = np.empty((n, 2, 4, len(MODELS), 2))
    behavior = {t: {a: Counter() for a in MODELS} for t in screen.MAIN_TABLES}
    opportunities = Counter()
    forks = 0
    for spec in manifest["specs"]["probe"]:
        row = confirm.load_case(spec, manifest["commit"])
        source = row["source"]
        if not source["replay_verified"]:
            raise ValueError("source replay failed")
        rank = screen.rank_rows(row)
        root = row["root"]
        orig = root["original"]
        table, seat, index = (spec[k] for k in ("table", "seat", "index"))
        candidates = set(rank[0])
        eligible = screen.pick(rank[:4], orig) != orig
        opportunities[table] += eligible
        forks += len(candidates) * len(rank)
        masked = np.asarray([a in candidates for a in ROLE_IDS])
        gain = {a: np.mean([r[orig] - r[a] for r in rank[4:]]) for a in candidates}
        receipt = screen.load(CONTROL / "predictions" / screen.case_path(spec))
        if receipt != dict(
            commit=manifest["commit"],
            spec=spec,
            original=orig,
            legal=root["legal"],
            predictions=row["predictions"],
        ):
            raise ValueError("blind scores differ from the pre-fork receipt")
        for i, arm in enumerate(MODELS):
            p = np.asarray(row["predictions"][arm])
            actual = ROLE_IDS[select_role(p, masked, ROLE_SLOT[orig])]
            forced = max(candidates - {orig}, key=lambda a: (p[ROLE_SLOT[a]], -a))
            values[index, screen.MAIN_TABLES.index(table), seat, i] = (
                gain[forced] if eligible else 0,
                gain[actual],
            )
            tally = behavior[table][arm]
            tally["changed"] += actual != orig
            tally["missed_eligible"] += eligible and actual == orig
            if actual != orig:
                tally["gain" if gain[actual] > 0 else "loss" if gain[actual] < 0 else "tied"] += 1
    draws = bootstrap(n)
    averages = values.mean(axis=(1, 2))
    pairs = {
        a + b: effect(
            averages[:, MODELS.index(a), 0] - averages[:, MODELS.index(b), 0], draws, 0.05 / 3
        )
        for a, b in PAIRS
    }
    means = {
        a: dict(
            forced=effect(averages[:, i, 0], draws, 0.05),
            deployed=effect(averages[:, i, 1], draws, 0.05),
            conditional_forced=float(values[..., i, 0].sum() / sum(opportunities.values()))
            if sum(opportunities.values())
            else None,
            table_means={
                t: values[:, j, :, i].mean(axis=(0, 1)).tolist()
                for j, t in enumerate(screen.MAIN_TABLES)
            },
        )
        for i, a in enumerate(MODELS)
    }
    eligible = [
        a for a in ("D", "W") if exceeds(pairs[a + "S"], 0.05) and means[a]["deployed"]["mean"] > 0
    ]
    return dict(
        roots=len(manifest["specs"]["probe"]),
        forks=forks,
        available=opportunities,
        behavior=behavior,
        arms=means,
        primary=pairs,
        passes=eligible,
    )


def confirm_result(manifest: dict) -> dict:
    n = SIZES["confirm"]
    tables = tuple(screen.TABLES)
    values = np.empty((n, len(tables), 4, len(ARMS), 3))
    divergence = {t: {a + b: Counter() for a, b in CONFIRM_PAIRS} for t in tables}
    role_ms = {t: {a: [] for a in ARMS} for t in tables}
    for spec in manifest["specs"]["confirm"]:
        row = confirm.load_case(spec, manifest["commit"])
        i, table, seat = (spec[k] for k in ("index", "table", "seat"))
        for j, arm in enumerate(ARMS):
            game = row["arms"][arm]
            groups = game["ranking_groups"]
            group = next(g for g, members in enumerate(groups) if seat in members)
            rank, first = 1 + sum(map(len, groups[:group])), 1 / len(groups[0]) if group == 0 else 0
            if not game["replay_verified"] or (rank, first) != (game["rank"], game["win"]):
                raise ValueError("terminal replay or ranking mismatch")
            values[i, tables.index(table), seat, j] = (rank, first, game["scores"][str(seat)])
            role_ms[table][arm].append(sum(role["policy_ms"] for role in game["roles"]))
        for a, b in CONFIRM_PAIRS:
            expected = confirm.divergence(row["arms"][b], row["arms"][a], a, b)
            if expected != row["first"][a + b]:
                raise ValueError("first divergence differs from saved actions")
            tally = divergence[table][a + b]
            if expected is not None:
                change = expected["ranks"][b] - expected["ranks"][a]
                tally["different"] += 1
                tally["gain" if change > 0 else "loss" if change < 0 else "tied"] += 1
                tally["rank_gain_sum"] += change
    draws = bootstrap(n)
    by_table = {t: values[:, i].mean(axis=1) for i, t in enumerate(tables)}
    by_table["main"] = np.mean([by_table[t] for t in screen.MAIN_TABLES], axis=0)
    estimates, primary = {}, {}
    keys = ("rank", "first", "vp")
    for table, batch in by_table.items():
        estimates[table] = dict(
            arms={
                arm: dict(zip(keys, batch[:, j].mean(axis=0), strict=True))
                for j, arm in enumerate(ARMS)
            },
            paired={},
        )
        for a, b in CONFIRM_PAIRS:
            delta = (batch[:, ARMS.index(a)] - batch[:, ARMS.index(b)]) * [-1, 1, 1]
            estimates[table]["paired"][a + b] = {
                k: effect(delta[:, j], draws, 0.05) for j, k in enumerate(keys)
            }
            if table == "main":
                primary[a + b] = effect(delta[:, 0], draws, 0.01)
    retention = {}
    eligible = []
    for a in ("D", "W"):
        pair = a + "A"
        retention[a] = {
            t: dict(
                rank=estimates[t]["paired"][pair]["rank"]["ci"][0] >= -0.10,
                first=estimates[t]["paired"][pair]["first"]["ci"][0] >= -0.03,
            )
            for t in screen.MAIN_TABLES
        }
        if (
            exceeds(primary[pair], 0.10)
            and estimates["main"]["arms"][a]["rank"] <= 2
            and all(all(r.values()) for r in retention[a].values())
        ):
            eligible.append(a)
    dw = primary["DW"]
    strong = [a for a in eligible if exceeds(primary[a + "S"], 0.05)]
    if "D" in strong and exceeds(dw, 0.05):
        decision = "DEPTH"
    elif "W" in strong and dw["mean"] <= -0.05 and dw["ci"][1] < 0:
        decision = "WIDTH"
    elif len(strong) == 2:
        decision = "SIMILAR" if dw["ci"][0] >= -0.05 and dw["ci"][1] <= 0.05 else "BOTH_UNRESOLVED"
    else:
        decision = "NO_ATTRIBUTION" if eligible else "KEEP_N08_Y"
    return dict(
        games=len(manifest["specs"]["confirm"]) * len(ARMS),
        estimates=estimates,
        primary=primary,
        retention=retention,
        eligible=eligible,
        decision=decision,
        divergence=divergence,
        role_ms_per_game={
            t: {a: float(np.mean(durations)) for a, durations in arms.items()}
            for t, arms in role_ms.items()
        },
    )


def execute(end: float, workers: int, qualification_only: bool) -> None:
    commit = frozen_source()
    data = dataset()
    screen.resources()
    manifest = register(commit, end, workers)
    result = screen.load(CONTROL / "qualification.json.gz")
    if result is None:
        result = engineering(data, commit)
        screen.save(CONTROL / "qualification.json.gz", result)
    if result["status"] != "PASS" or result["commit"] != commit:
        raise ValueError("engineering receipt does not qualify this frozen source")
    print(f"engineering PASS; validated {result['legal_checked']} legal roles", flush=True)
    if qualification_only:
        return
    trained = screen.load(CONTROL / "trained.json.gz")
    if trained is None:
        trained = train_all(data, manifest, end)
        screen.save(CONTROL / "trained.json.gz", trained)
    print(
        f"training PASS; {trained['updates']} updates; "
        f"2x64 replay errors {trained['old_score_max_errors']}",
        flush=True,
    )
    manifest["ends"] = trained["ends"]
    probe = screen.load(CONTROL / "probe.json.gz")
    if probe is None:
        collect("probe", manifest, end, workers)
        probe = probe_result(manifest)
        screen.save(CONTROL / "probe.json.gz", probe)
    print(f"probe gate: {probe['passes']}; {json.dumps(probe['primary'])}", flush=True)
    if probe["passes"]:
        collect("confirm", manifest, end, workers)
        result = confirm_result(manifest)
        screen.save(CONTROL / "confirm.json.gz", result)
        print(f"confirmation: {result['decision']}", flush=True)
    else:
        print("confirmation not dispatched: preregistered probe gate did not pass", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--until", required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    parser.add_argument("--qualification-only", action="store_true")
    parser.add_argument("--inside-job", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    until = datetime.fromisoformat(args.until)
    if until.utcoffset() is None or until.timestamp() <= time.time():
        parser.error("require a future absolute cutoff with time zone")
    if args.inside_job:
        execute(until.timestamp(), args.workers, args.qualification_only)
    else:
        screen.RUN = RUN
        with controller_lock(screen.BACKUP / RUN):
            training.supervise(until.timestamp(), entrypoint=__file__, stage=CONTROL, label=RUN)


if __name__ == "__main__":
    main()
