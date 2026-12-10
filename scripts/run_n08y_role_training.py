"""Collect shared N08_Y role labels and train the two preregistered stage-two arms."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from dataclasses import replace
from datetime import datetime
from itertools import islice
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import numpy as np  # noqa: E402
import torch  # noqa: E402
from experiment_ops.core import Deadline, checked, copy_verified, encoded, sha  # noqa: E402
from experiment_ops.native import Job, controller_lock  # noqa: E402

import run_n08y_role_screen as screen  # noqa: E402
from n08y_builder_heads import FrozenN08Y  # noqa: E402
from n08y_role_models import (  # noqa: E402
    ROLE_IDS,
    ROLE_SLOT,
    RoleScorer,
    StageTwoPolicy,
    architecture,
    baseline_role_scores,
    centered_scores,
    encode_rows,
    role_loss,
    select_role,
)
from puerto_rico.rl.observation import POLICY_OBSERVATION_SPEC  # noqa: E402
from resume_n08y_builder import live_identities  # noqa: E402
from scripts.training_process_safety import identity  # noqa: E402

STAGE = Path("stage2")
WORKERS = 8
REPLICAS = range(3)
UPDATES = 512
BATCH = 32
SAVE_EVERY = 128
ROOTS = 768
WORLDS = 4
OPTIMIZER = dict(lr=0.001, betas=(0.9, 0.999), eps=1e-8, weight_decay=0.0001, foreach=False)
STAGE_ONE_SHA = {
    "freeze-r2.json.gz": "7b11881c51c52d82af8381859c61f1520b0b4e4faa8e592d4a7e417e50e351ba",
    "summary.json.gz": "7502f50c551c57a8b3dec0c9d19854862ac24063cb4617fb3c988c0f86c1e6bd",
}
PATHS = (
    "scripts/run_n08y_role_training.py",
    "scripts/n08y_role_models.py",
    "scripts/run_n08y_role_screen.py",
    "scripts/n08y_builder_heads.py",
    "scripts/run_n08y_builder.py",
    "scripts/resume_n08y_builder.py",
    "scripts/training_process_safety.py",
    "src",
    "finite_search",
    "experiment_ops",
    screen.PROTOCOL_PATH,
    "prompts/prompt217_N08_Y_ROLE_TRAINING_EXECUTION.md",
)


def frozen_source() -> str:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    if git("status", "--porcelain", "--untracked-files=normal", "--", *PATHS):
        raise ValueError("stage two execution source differs from the local commit")
    commit = git("rev-parse", "HEAD")
    for path in PATHS:
        git("cat-file", "-t", f"{commit}:{path}")
    # Preserve the already qualified shared simulation implementation byte for byte.
    git(
        "diff",
        "--exit-code",
        "6998b00",
        commit,
        "--",
        "scripts/run_n08y_role_screen.py",
        "scripts/n08y_builder_heads.py",
        "scripts/run_n08y_builder.py",
        "src",
        "finite_search",
    )
    return commit


def register(end: float, workers: int, specs: list[dict[str, Any]]) -> dict[str, Any]:
    commit = frozen_source()
    for name, digest in STAGE_ONE_SHA.items():
        for root in (screen.PRIMARY, screen.BACKUP):
            checked(root / screen.RUN / name, digest)
    original = screen.load(Path("freeze-r2.json.gz"))
    summary = screen.load(Path("summary.json.gz"))
    if not summary["gate_met"] or summary["n"] != 192:
        raise ValueError("stage one qualification did not pass")
    assets = screen.verify_assets()
    if assets != original["asset_sha256"]:
        raise ValueError("N08_Y or the frozen opponents differ from stage one")
    if len(specs) != ROOTS or sorted({s["seed"] for s in specs}) != sorted(
        original["seeds"]["domains"]["train"]
    ):
        raise ValueError("stage two seed domain differs from the frozen protocol")
    manifest = dict(
        stage="role_training_only",
        commit=commit,
        cutoff=end,
        max_workers=workers,
        assets=assets,
        parent=STAGE_ONE_SHA,
        schedule_sha256=hashlib.sha256(encoded(specs)).hexdigest(),
        seeds=sorted({s["seed"] for s in specs}),
        roots=ROOTS,
        worlds_per_root=WORLDS,
        architecture=architecture(),
        replicas=list(REPLICAS),
        updates=UPDATES,
        batch=BATCH,
        optimizer=OPTIMIZER,
        grad_norm=1.0,
        device="cpu",
        thread_count=1,
    )
    screen.save(STAGE / "freeze.json.gz", manifest)
    return manifest


def model_for(arm: str, replica: int, arch: dict[str, Any]) -> RoleScorer:
    torch.manual_seed(replica)
    dimensions = arch.get("dimensions", {}).get(arm, {})
    model = RoleScorer(arm, arch["bottleneck"] if arm == "B" else None, **dimensions)
    if sum(p.numel() for p in model.parameters() if p.requires_grad) != arch["parameters"][arm]:
        raise ValueError("architecture parameter count differs from registration")
    return model


def tensor_row(
    root: dict[str, Any],
    seat: int,
    base: FrozenN08Y,
) -> tuple[np.ndarray, np.ndarray, int]:
    legal_ids = {action for action, _ in root["legal"]}
    legal = np.asarray([action in legal_ids for action in ROLE_IDS], dtype=np.bool_)
    original = ROLE_SLOT[root["original"]]
    observation = {
        name: np.asarray(value, dtype=POLICY_OBSERVATION_SPEC.dtypes[name])
        for name, value in root["observation"].items()
    }
    # The source observation's mask is an explicit boolean vector in schema v2.
    logits = baseline_role_scores(base, observation)
    if int(np.argmax(np.where(legal, logits, -np.inf))) != original:
        raise ValueError("frozen base role logit argmax disagrees with the recorded action")
    return encode_rows(root["context"]["visible"], seat, legal, logits, original), legal, original


def engineering_env(case: dict[str, Any]) -> screen.ReplayEnv:
    root = case["root"]
    seat = case["spec"]["seat"]
    context = screen.context_from(root["context"])
    sample = screen.world(context, case["worlds"][0]["world_seed"])
    env = screen.ReplayEnv(sample.config)
    env.state = sample.state
    env.state.pending_decision = replace(
        env.state.pending_decision,
        context={
            "available_roles": tuple(
                r for r in screen.FOUR_PLAYER_ROLES if r in env.state.available_roles
            )
        },
    )
    visible = screen.PublicMemory._public_copy(env.observe_structured(seat))
    if (
        env.agent_selection != seat
        or encoded(visible) != encoded(context.visible)
        or encoded(list(screen.candidates(env).items())) != encoded(root["legal"])
        or screen.observation(env, seat) != root["observation"]
    ):
        raise ValueError("archived engineering observation did not cold reconstruct")
    return env


def engineering(manifest: dict[str, Any], base: FrozenN08Y) -> dict[str, Any]:
    arch = manifest["architecture"]
    tested = []
    models = {arm: [model_for(arm, replica, arch).eval() for replica in REPLICAS] for arm in "BC"}
    wrappers = {arm: StageTwoPolicy(base, group) for arm, group in models.items()}
    roles_checked = 0
    nonroles_checked = 0
    for table, index, seat in screen.QUALIFICATION_CASES:
        spec = screen.specification("eng", table, index, seat)
        record = screen.load(screen.case_path(spec))
        root = record["root"]
        feature, legal, original = tensor_row(root, seat, base)
        tensor = torch.as_tensor(feature).unsqueeze(0)
        for group in models.values():
            for model in group:
                if not torch.equal(model(tensor), torch.zeros((1, len(ROLE_IDS)))):
                    raise ValueError("nonzero initial role correction")
        env = engineering_env(record)
        for wrapper in wrappers.values():
            if wrapper.choose(env) != root["original"]:
                raise ValueError("zero correction modified N08_Y")
        roles_checked += len(root["legal"])
        state = env.state
        deck = state.plantation_deck[:]
        rival = state.players[(seat + 1) % 4]
        state.plantation_deck.reverse()
        rival.secret_vp += 7
        try:
            if any(wrapper.choose(env) != root["original"] for wrapper in wrappers.values()):
                raise ValueError("role policy depends on hidden state")
            changed = encode_rows(
                env.observe_structured(seat),
                seat,
                legal,
                baseline_role_scores(base, env.observe(seat)),
                original,
            )
            if not np.array_equal(feature, changed):
                raise ValueError("role features depend on hidden state")
        finally:
            state.plantation_deck[:] = deck
            rival.secret_vp -= 7
        for role, _ in root["legal"]:
            env = engineering_env(record)
            env.step(role)
            if (
                env.state.pending_decision is None
                or env.state.pending_decision.kind.value == "choose_role"
            ):
                continue
            actor = env.agent_selection
            expected = base.choose(
                env.observe(actor), env.state.pending_decision, env.action_mask()
            )
            if any(wrapper.choose(env) != expected for wrapper in wrappers.values()):
                raise ValueError("role wrapper modified a non-role decision")
            nonroles_checked += 1
        tested.append(screen.case_path(spec).as_posix())

    legal = np.array([True, True, True, True, False, False, False])
    if select_role(np.array([0.0, 0.10, 0.10, 0.0, 2.0, 0.0, 0.0]), legal, 0) != 0:
        raise ValueError("strict override threshold failed")
    if select_role(np.array([0.0, 0.11, 0.11, 0.0, 2.0, 0.0, 0.0]), legal, 0) != 1:
        raise ValueError("stable role tie or illegal role exclusion failed")
    if not nonroles_checked:
        raise ValueError("qualification did not cover any downstream role actions")
    for replica in REPLICAS:
        left, right = models["B"][replica], models["C"][replica]
        for lmod, rmod in ((left.project, right.project), (left.readout, right.readout)):
            if any(
                not torch.equal(x, y)
                for x, y in zip(lmod.parameters(), rmod.parameters(), strict=True)
            ):
                raise ValueError("paired common layer initialization differs")
    return dict(
        commit=manifest["commit"],
        samples=tested,
        legal_roles_checked=roles_checked,
        nonrole_actions_checked=nonroles_checked,
        no_updates=True,
        parameters=arch["parameters"],
    )


def worker_init(until: float, commit: str) -> None:
    global worker_until, worker_commit, worker_base
    worker_until, worker_commit = until, commit
    worker_base = FrozenN08Y(screen.BACKUP / screen.ASSET_NAME)


def collect_root(spec: dict[str, Any]) -> tuple[int, float]:
    start = time.monotonic()
    screen.resources()
    lease = Deadline(worker_until - 20, screen.MAX_CASE_SECONDS)
    base_path = screen.BACKUP / screen.ASSET_NAME
    source, root = screen.source_game(base_path, spec, worker_base, lease, qualify=False)
    branches = [
        screen.fork_batch(base_path, spec, root, rep, worker_base, lease)
        for rep in range(1, WORLDS + 1)
    ]
    case = dict(commit=worker_commit, spec=spec, source=source, root=root, worlds=branches)
    targets(case)
    lease.check()
    screen.save(screen.case_path(spec), case)
    return sum(len(row["forks"]) for row in branches), time.monotonic() - start


def targets(case: dict[str, Any]) -> np.ndarray:
    root = case["root"]
    legal = [action for action, _ in root["legal"]]
    original = root["original"]
    if [w["rep"] for w in case["worlds"]] != list(range(1, WORLDS + 1)):
        raise ValueError("missing worlds for the training root")
    if len({w["world_seed"] for w in case["worlds"]}) != WORLDS or original not in legal:
        raise ValueError("invalid complete-world set")
    labels = np.zeros(len(ROLE_IDS), dtype=np.float32)
    for world in case["worlds"]:
        if [f["action"] for f in world["forks"]] != legal:
            raise ValueError("training world omitted or duplicated a legal role")
        ranks = {}
        for fork in world["forks"]:
            seat = case["spec"]["seat"]
            index = next(i for i, group in enumerate(fork["groups"]) if seat in group)
            rank = 1 + sum(map(len, fork["groups"][:index]))
            if rank != fork["rank"] or fork["actions"][0]["role"] != fork["role"]:
                raise ValueError("stored training label disagrees with action or terminal rank")
            ranks[fork["action"]] = rank
        for action, rank in ranks.items():
            labels[ROLE_SLOT[action]] += (ranks[original] - rank) / WORLDS
    return labels


def registered_case(spec: dict[str, Any], commit: str) -> dict[str, Any] | None:
    record = screen.load(screen.case_path(spec))
    if record is not None and (record["spec"] != spec or record["commit"] != commit):
        raise ValueError("stage two case does not match the frozen identity")
    return record


def collect(specs: list[dict[str, Any]], end: float, workers: int, commit: str) -> None:
    done = fork_count = 0
    pending = []
    for spec in specs:
        if case := registered_case(spec, commit):
            targets(case)
            done += 1
            fork_count += WORLDS * len(case["root"]["legal"])
        else:
            pending.append(spec)
    print(
        f"train label collection resumed {done}/{ROOTS} roots; {fork_count} continuations",
        flush=True,
    )
    remaining = iter(pending)
    while batch := list(islice(remaining, 6 * workers)):
        with ProcessPoolExecutor(
            max_workers=workers,
            initializer=worker_init,
            initargs=(end, commit),
        ) as pool:
            queued = deque(batch)
            live = {}
            while queued or live:
                while queued and len(live) < workers:
                    screen.resources()
                    if time.time() + screen.MAX_CASE_SECONDS + 40 >= end:
                        raise TimeoutError("cutoff cannot accommodate the next bounded root")
                    spec = queued.popleft()
                    live[pool.submit(collect_root, spec)] = spec
                completed, _ = wait(live, return_when=FIRST_COMPLETED)
                for task in completed:
                    spec = live.pop(task)
                    count, elapsed = task.result()
                    done += 1
                    fork_count += count
                    print(
                        f"{done}/{ROOTS} train roots; {fork_count} continuations; "
                        f"{spec['table']} {spec['index']}:{spec['seat']} {elapsed:.1f}s",
                        flush=True,
                    )


def materialize(
    specs: list[dict[str, Any]],
    base: FrozenN08Y,
    commit: str,
    end: float,
) -> tuple[list[torch.Tensor], str, dict[str, Any]]:
    rows, legal, original, labels = [], [], [], []
    case_shas = {}
    stats: dict[str, Any] = {}
    for spec in specs:
        if time.time() >= end - 20:
            raise TimeoutError("cutoff during frozen dataset materialization")
        record = registered_case(spec, commit)
        if not record:
            raise ValueError("stage two root absent")
        feature, mask, action = tensor_row(record["root"], spec["seat"], base)
        target = targets(record)
        if target[action] != 0 or any(target[~mask] != 0):
            raise ValueError("original or masked role has a nonzero target")
        rows.append(feature)
        legal.append(mask)
        original.append(action)
        labels.append(target)
        relative = screen.case_path(spec)
        case_shas[relative.as_posix()] = sha(screen.BACKUP / screen.RUN / relative)
        counters = stats.setdefault(spec["table"], dict(roots=0, forks=0, all_zero=0, positive=0))
        counters["roots"] += 1
        counters["forks"] += WORLDS * int(mask.sum())
        counters["all_zero"] += int(np.all(target == 0))
        counters["positive"] += int(np.any(target[mask] > 0))
    data = dict(
        commit=commit,
        cases=case_shas,
        rows=np.stack(rows).tolist(),
        legal=np.stack(legal).tolist(),
        original=original,
        target=np.stack(labels).tolist(),
        n=len(rows),
        table_counts=stats,
    )
    relative = STAGE / "shared-dataset.json.gz"
    screen.save(relative, data)
    dataset_sha = sha(screen.BACKUP / screen.RUN / relative)
    tensors = [
        torch.as_tensor(np.stack(rows)),
        torch.as_tensor(np.stack(legal)),
        torch.as_tensor(original),
        torch.as_tensor(np.stack(labels)),
    ]
    return tensors, dataset_sha, stats


def checkpoint_path(arm: str, replica: int, step: int) -> Path:
    return STAGE / "checkpoints" / f"{arm}{replica}" / f"{step:04d}.pt"


def restore(
    model: RoleScorer,
    optimizer: torch.optim.AdamW,
    raw: bytes,
    identity: dict[str, Any],
    step: int,
) -> dict[str, Any]:
    loaded = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)
    if loaded["identity"] != identity or loaded["step"] != step or len(loaded["losses"]) != step:
        raise ValueError("cold restore identity or update count differs")
    model.load_state_dict(loaded["model"], strict=True)
    optimizer.load_state_dict(loaded["optimizer"])
    if not optimizer.state or any(int(state["step"]) != step for state in optimizer.state.values()):
        raise ValueError("AdamW counters differ from the stage update")
    if not all(torch.isfinite(param).all() for param in model.parameters()):
        raise ValueError("checkpoint contains nonfinite weights")
    return loaded


def fit(
    arm: str,
    replica: int,
    arch: dict[str, Any],
    data: list[torch.Tensor],
    dataset_sha: str,
    end: float,
    commit: str,
) -> dict[str, Any]:
    rows, legal, original, labels = data
    model = model_for(arm, replica, arch)
    optimizer = torch.optim.AdamW(model.parameters(), **OPTIMIZER)
    order = np.random.default_rng(replica).integers(0, ROOTS, size=(UPDATES, BATCH), dtype=np.int64)
    identity = dict(
        dataset_sha256=dataset_sha,
        sampling_sha256=hashlib.sha256(order.tobytes()).hexdigest(),
        arm=arm,
        replica=replica,
        commit=commit,
    )
    losses: list[float] = []
    processed = 0
    elapsed = 0.0
    for step in range(SAVE_EVERY, UPDATES + 1, SAVE_EVERY):
        if raw := screen.mirror(checkpoint_path(arm, replica, step)):
            saved = restore(model, optimizer, raw, identity, step)
            processed = step
            losses, elapsed = saved["losses"], saved["fit_sec"]
    lease = Deadline(end - 20, 900)
    for i in range(processed, UPDATES):
        start = time.monotonic()
        lease.check()
        selected = order[i]
        optimizer.zero_grad(set_to_none=True)
        loss = role_loss(
            model, rows[selected], original[selected], legal[selected], labels[selected]
        )
        if not torch.isfinite(loss):
            raise ValueError("nonfinite role training loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
        optimizer.step()
        losses.append(float(loss.detach()))
        elapsed += time.monotonic() - start
        step = i + 1
        if step % SAVE_EVERY == 0:
            buffer = io.BytesIO()
            torch.save(
                dict(
                    identity=identity,
                    model=model.state_dict(),
                    optimizer=optimizer.state_dict(),
                    step=step,
                    losses=losses,
                    fit_sec=elapsed,
                ),
                buffer,
            )
            path = checkpoint_path(arm, replica, step)
            screen.mirror(path, buffer.getvalue())
            # Restore the real optimizer and model from cold bytes. Continue with that state.
            with torch.inference_mode():
                expected = model(rows[:BATCH]).clone()
            model = model_for(arm, replica, arch)
            optimizer = torch.optim.AdamW(model.parameters(), **OPTIMIZER)
            restore(model, optimizer, screen.mirror(path), identity, step)
            with torch.inference_mode():
                if not torch.equal(model(rows[:BATCH]), expected):
                    raise ValueError("cold restored policy outputs differ")
            print(f"{arm}{replica} update {step}/{UPDATES}", flush=True)
    relative = checkpoint_path(arm, replica, UPDATES)
    return dict(
        **identity,
        path=relative.as_posix(),
        sha256=sha(screen.BACKUP / screen.RUN / relative),
        updates=UPDATES,
        sampled_roots=UPDATES * BATCH,
        fit_sec=elapsed,
        first_32_loss=float(np.mean(losses[:32])),
        final_32_loss=float(np.mean(losses[-32:])),
    )


def check_policy(
    base: FrozenN08Y,
    arch: dict[str, Any],
    finals: list[dict[str, Any]],
    data: list[torch.Tensor],
) -> dict[str, Any]:
    rows, legal, original, labels = data
    adjusted = {}
    for arm in "BC":
        models = []
        for item in (item for item in finals if item["arm"] == arm):
            path = Path(item["path"])
            model = model_for(arm, item["replica"], arch)
            optimizer = torch.optim.AdamW(model.parameters(), **OPTIMIZER)
            identity = {
                key: item[key]
                for key in ("dataset_sha256", "sampling_sha256", "arm", "replica", "commit")
            }
            restore(model, optimizer, screen.mirror(path), identity, UPDATES)
            models.append(model.eval())
        adapter = StageTwoPolicy(base, models)
        durations = []
        with torch.inference_mode():
            predictions = (
                torch.stack(
                    [
                        torch.cat(
                            [
                                centered_scores(model, rows[i : i + BATCH], original[i : i + BATCH])
                                for i in range(0, ROOTS, BATCH)
                            ]
                        )
                        for model in models
                    ]
                )
                .numpy()
                .mean(axis=0, dtype=np.float64)
            )
        selected = [
            select_role(p, row, int(a))
            for p, row, a in zip(predictions, legal.numpy(), original, strict=True)
        ]
        for table, index, seat in screen.QUALIFICATION_CASES:
            spec = screen.specification("eng", table, index, seat)
            case = screen.load(screen.case_path(spec))
            env = engineering_env(case)
            adapter.choose(env)
            for _ in range(24):
                start = time.perf_counter()
                action = adapter.choose(env)
                durations.append(time.perf_counter() - start)
                if not env.action_mask()[action]:
                    raise ValueError("cold restored stage-two wrapper produced an illegal role")
        adjusted[arm] = dict(
            changed=sum(int(i) != k for i, k in zip(original, selected, strict=True)),
            train_label_gain=float(labels[torch.arange(ROOTS), selected].mean()),
            median_role_call_ms=float(np.median(durations) * 1000),
        )
    return adjusted


def execute(end: float, workers: int) -> None:
    started = time.time()
    screen.resources()
    specs = [
        screen.specification("train", table, index, seat)
        for index in range(96)
        for table in screen.MAIN_TABLES
        for seat in range(4)
    ]
    manifest = register(end, workers, specs)
    commit, arch = manifest["commit"], manifest["architecture"]
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    base = FrozenN08Y(screen.BACKUP / screen.ASSET_NAME)
    test = engineering(manifest, base)
    screen.save(STAGE / "qualification.json.gz", test)
    print(json.dumps(test), flush=True)
    collect(specs, end, workers, commit)
    dataset, dataset_sha, stats = materialize(specs, base, commit, end)
    print(json.dumps(dict(dataset_sha256=dataset_sha, train_coverage=stats)), flush=True)
    finals = [
        fit(arm, replica, arch, dataset, dataset_sha, end, commit)
        for replica in REPLICAS
        for arm in "BC"
    ]
    paired = all(
        finals[i]["sampling_sha256"] == finals[i + 1]["sampling_sha256"]
        for i in range(0, len(finals), 2)
    )
    if not paired or sum(item["updates"] for item in finals) != 3072:
        raise ValueError("stage two did not consume the paired fixed update budgets")
    diagnostics = check_policy(base, arch, finals, dataset)
    result = dict(
        commit=commit,
        dataset_sha256=dataset_sha,
        parameters=arch["parameters"],
        bottleneck=arch["bottleneck"],
        table_counts=stats,
        paired_sampling=paired,
        models=finals,
        diagnostics=diagnostics,
        elapsed=time.time() - started,
        confirmation_games=0,
    )
    screen.save(STAGE / "summary.json.gz", result)
    print(json.dumps(result), flush=True)


def supervise(
    end: float,
    *,
    entrypoint: str = __file__,
    stage: Path = STAGE,
    label: str = "role_training_only",
) -> None:
    started = time.time()
    cutoff = time.monotonic() + end - started
    relative = stage / "launches" / str(int(started * 1000))
    directory = screen.BACKUP / screen.RUN / relative
    directory.mkdir(parents=True, exist_ok=False)
    child = None
    job = Job()
    process_ids: set[tuple[int, int]] = set()
    error = None
    try:
        with (directory / "output.log").open("xb") as output:
            command = [sys.executable, "-u", entrypoint, *sys.argv[1:], "--inside-job"]
            environment = {
                **os.environ,
                "PYTHONUTF8": "1",
                "OMP_NUM_THREADS": "1",
                "MKL_NUM_THREADS": "1",
            }
            child = subprocess.Popen(
                command,
                cwd=ROOT,
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                creationflags=0x08000004,
            )
            job.resume(child)
            while child.poll() is None:
                for pid in job.pids():
                    if proc := identity(pid):
                        process_ids.add((pid, proc.created_ticks))
                if time.time() >= end or time.monotonic() >= cutoff:
                    raise TimeoutError("native stage two cutoff")
                time.sleep(0.5)
    except BaseException as exc:
        error = repr(exc)
        raise
    finally:
        job.close()
        if child is not None:
            child.wait(timeout=5)
        victims = live_identities(process_ids)
        settle = min(time.monotonic() + 5, cutoff)
        while victims and time.monotonic() < settle:
            time.sleep(0.1)
            victims = live_identities(process_ids)
        receipt = dict(
            stage=label,
            started=started,
            finished=time.time(),
            cutoff=end,
            exit_code=None if child is None else child.returncode,
            error=error,
            processes=sorted(process_ids),
            survivors=victims,
            output_sha256=sha(directory / "output.log"),
        )
        screen.mirror(relative / "exit.json", encoded(receipt))
        copy_verified(
            directory / "output.log", screen.PRIMARY / screen.RUN / relative / "output.log"
        )
        print(json.dumps({k: v for k, v in receipt.items() if k != "processes"}), flush=True)
        if victims:
            raise RuntimeError(f"stage two Job survivors: {victims}")
    if child.returncode:
        raise SystemExit(child.returncode)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--until", required=True)
    parser.add_argument("--workers", type=int, choices=range(1, WORKERS + 1), default=WORKERS)
    parser.add_argument("--inside-job", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    stop = datetime.fromisoformat(args.until)
    if stop.utcoffset() is None:
        parser.error("--until requires a time zone")
    if args.inside_job:
        execute(stop.timestamp(), args.workers)
    else:
        with controller_lock(screen.BACKUP / screen.RUN):
            supervise(stop.timestamp())


if __name__ == "__main__":
    main()
