"""Confirm the two frozen role scorers in the preregistered full-game panel."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import random
import subprocess
import sys
import time
from collections import Counter, deque
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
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
import run_n08y_role_training as training  # noqa: E402
from n08y_builder_heads import FrozenN08Y  # noqa: E402
from n08y_role_models import StageTwoPolicy  # noqa: E402
from puerto_rico.core.enums import DecisionKind  # noqa: E402
from resume_n08y_builder import live_identities  # noqa: E402
from scripts.training_process_safety import identity  # noqa: E402

STAGE = Path("stage3")
ARMS = ("A", "B", "C")
TABLES = tuple(screen.TABLES)
COMPARISONS = (("B", "A"), ("C", "A"), ("C", "B"))
KEYS = ("rank", "first", "vp")
SEEDS = 128
SCENE_COUNT = SEEDS * len(TABLES) * 4
STAGE_TWO_SHA = {
    "stage2/summary.json.gz": "ec7a73ae85069fb6730d2deb1d28b37cc499aae11eb4e7df1e14cc79f5bc778b",
    "stage2/freeze.json.gz": "ac0cff2a8b78d89eb8cc1da40c140a7990609fecbc4ac0aad38c85a6b91505c5",
    "stage2/shared-dataset.json.gz": "42e2528a6dbbd210e441159deb8afe0925"
    "b04f129b31fa2e703af3b9045a8ad1",
    "stage2/qualification.json.gz": "8db31ad5e3067c2bc263fc9b0a1b9f3a2"
    "72b90bf087ac5267181a3eea85be199",
}
AUTHORIZATION = "prompts/prompt218_N08_Y_ROLE_CONFIRM_EXECUTION.md"


def frozen_source() -> str:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    paths = tuple(
        dict.fromkeys((*training.PATHS, "scripts/run_n08y_role_confirm.py", AUTHORIZATION))
    )
    if git("status", "--porcelain", "--untracked-files=normal", "--", *paths):
        raise ValueError("stage three execution source differs from the local commit")
    commit = git("rev-parse", "HEAD")
    for path in paths:
        git("cat-file", "-t", f"{commit}:{path}")
    git("diff", "--exit-code", "f2a65cc", commit, "--", *training.PATHS)
    return commit


def verified_models() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    for name, digest in STAGE_TWO_SHA.items():
        for asset_root in (screen.PRIMARY, screen.BACKUP):
            checked(asset_root / screen.RUN / name, digest)
    report = screen.load(Path("stage2/summary.json.gz"))
    plan = screen.load(Path("stage2/freeze.json.gz"))
    models = report["models"]
    if (
        {(r["arm"], r["replica"]) for r in models} != {(a, s) for a in "BC" for s in range(3)}
        or len(models) != 6
        or not report["paired_sampling"]
        or report["confirmation_games"] != 0
        or report["dataset_sha256"] != STAGE_TWO_SHA["stage2/shared-dataset.json.gz"]
    ):
        raise ValueError("invalid stage two freeze")
    for endpoint in models:
        expected_path = training.checkpoint_path(
            endpoint["arm"], endpoint["replica"], training.UPDATES
        )
        if (
            endpoint["path"] != expected_path.as_posix()
            or endpoint["dataset_sha256"] != report["dataset_sha256"]
            or endpoint["updates"] != 512
            or endpoint["commit"] != plan["commit"]
        ):
            raise ValueError("stage two endpoint identity differs")
        for asset_root in (screen.PRIMARY, screen.BACKUP):
            checked(asset_root / screen.RUN / expected_path, endpoint["sha256"])
    return models, plan


def register(specs: list[dict[str, Any]], end: float, workers: int) -> dict[str, Any]:
    commit = frozen_source()
    checked(
        screen.PRIMARY / screen.RUN / "freeze-r2.json.gz",
        training.STAGE_ONE_SHA["freeze-r2.json.gz"],
    )
    checked(
        screen.BACKUP / screen.RUN / "freeze-r2.json.gz",
        training.STAGE_ONE_SHA["freeze-r2.json.gz"],
    )
    end_states, plan = verified_models()
    assets = screen.verify_assets()
    if assets != plan["assets"]:
        raise ValueError("confirmation changed the expert asset manifest")
    admission = json.loads(
        (screen.BACKUP / screen.ASSET_NAME / "control/pool_admission.json").read_bytes()
    )
    opponents = set().union(*screen.TABLES.values()) - {"Strategic"}
    if not opponents <= set(admission["training_candidates"]):
        raise ValueError("at least one confirmation opponent is unqualified")
    domains = screen.load(Path("freeze-r2.json.gz"))["seeds"]["domains"]
    seeds = {s["seed"] for s in specs}
    used = set(domains["eng"] + domains["screen"] + domains["train"])
    if len(seeds) != SEEDS or seeds != set(domains["confirm"]) or seeds & used:
        raise ValueError("confirmation seeds differ from the preregistered new domain")
    manifest = dict(
        commit=commit,
        cutoff=end,
        max_workers=workers,
        assets=assets,
        parents=STAGE_TWO_SHA,
        ends=end_states,
        architecture=plan["architecture"],
        seeds=domains["confirm"],
        tables=screen.TABLES,
        schedule_sha256=hashlib.sha256(encoded(specs)).hexdigest(),
        cases=SCENE_COUNT,
        games=SCENE_COUNT * len(ARMS),
        optimizer_updates=0,
        comparisons=COMPARISONS,
        bootstrap=dict(seed=20261210, n=10_000, alpha=0.05 / 3),
    )
    screen.save(STAGE / "freeze.json.gz", manifest)
    return manifest


class Driver:
    """Play frozen policies using the same focal lane and expert routing as stage two."""

    def __init__(self, manifest: dict[str, Any], end: float) -> None:
        self.end = end
        self.commit = manifest["commit"]
        self.assets = screen.BACKUP / screen.ASSET_NAME
        torch.set_num_threads(1)
        torch.use_deterministic_algorithms(True)
        self.base = FrozenN08Y(self.assets)
        self.policies = {}
        for arm in manifest["architecture"]["parameters"]:
            models = []
            for row in sorted(manifest["ends"], key=lambda item: item["replica"]):
                if row["arm"] != arm:
                    continue
                file = checked(screen.BACKUP / screen.RUN / row["path"], row["sha256"])
                saved = torch.load(
                    io.BytesIO(file.read_bytes()), map_location="cpu", weights_only=True
                )
                expected = {
                    k: row[k]
                    for k in ("arm", "replica", "commit", "sampling_sha256", "dataset_sha256")
                }
                if saved["identity"] != expected or saved["step"] != 512:
                    raise ValueError("checkpoint cold load identity mismatch")
                model = training.model_for(arm, row["replica"], manifest["architecture"])
                model.load_state_dict(saved["model"], strict=True)
                model.requires_grad_(False)
                models.append(model.eval())
            self.policies[arm] = StageTwoPolicy(self.base, models)
        self.arch = manifest["architecture"]

    def play(
        self,
        spec: dict[str, Any],
        arm: str,
        lease: Deadline,
        *,
        shadow: bool = False,
        zero: StageTwoPolicy | None = None,
    ) -> dict[str, Any]:
        lane = screen.RoleLane(self.assets, spec, lease)
        role_rows = []
        all_focal = []
        while not lane.env.done:
            env = lane.env
            state = env.state
            is_role = state.pending_decision.kind == DecisionKind.CHOOSE_ROLE
            start = time.perf_counter()
            if zero is not None:
                action = zero.choose(env)
            elif arm == "A" or not is_role:
                action = screen.focal_choice(self.base, lane)
            else:
                action = self.policies[arm].choose(env)
            elapsed = time.perf_counter() - start
            if zero is not None or spec["split"] == "eng":
                all_focal.append(action)
            if is_role:
                legal = screen.candidates(env)
                original = action if arm == "A" else screen.focal_choice(self.base, lane)
                predictions = {"A": original, arm: action}
                if shadow:
                    predictions.update(
                        {k: policy.choose(env) for k, policy in self.policies.items()}
                    )
                if any(candidate not in legal for candidate in predictions.values()):
                    raise ValueError("role decision emitted an illegal role")
                role_rows.append(
                    dict(
                        prefix=len(lane.actions),
                        round=state.round_index,
                        order=state.role_selection_position + 1,
                        legal=list(legal.items()),
                        chose=action,
                        orig=original,
                        predictions=predictions,
                        policy_ms=elapsed * 1000,
                    )
                )
            lane.transition(action)
        result = lane.result()
        result.update(roles=role_rows)
        if all_focal:
            result["focal_actions"] = all_focal
        return result

    def case(self, spec: dict[str, Any]) -> int:
        screen.resources()
        deadline = Deadline(self.end - 30, screen.MAX_CASE_SECONDS)
        arms = {arm: self.play(spec, arm, deadline, shadow=arm == "A") for arm in ARMS}
        first = {a + b: divergence(arms[b], arms[a], a, b) for a, b in COMPARISONS}
        screen.save(
            screen.case_path(spec), dict(spec=spec, commit=self.commit, arms=arms, first=first)
        )
        return 3


def divergence(
    before: dict[str, Any],
    after: dict[str, Any],
    newer: str,
    older: str,
) -> dict[str, Any] | None:
    for i, (x, y) in enumerate(zip(before["actions"], after["actions"], strict=False)):
        if x == y:
            continue
        rows = [next(row for row in g["roles"] if row["prefix"] == i) for g in (before, after)]
        if rows[0]["legal"] != rows[1]["legal"] or rows[0]["orig"] != rows[1]["orig"]:
            raise ValueError("first differing role actions have inconsistent before-states")
        if x["action_type"] != "choose_role" or y["action_type"] != "choose_role":
            raise ValueError("first policy difference outside focal role choice")
        if (
            dict(rows[0]["legal"])[rows[0]["chose"]] != x["role"]
            or dict(rows[1]["legal"])[rows[1]["chose"]] != y["role"]
        ):
            raise ValueError("role decision trace does not match first differing action")
        return dict(
            prefix=i,
            round=rows[0]["round"],
            order=rows[0]["order"],
            roles={older: x["role"], newer: y["role"]},
            ranks={older: before["rank"], newer: after["rank"]},
        )
    if before["actions"] != after["actions"] or before["state_hash"] != after["state_hash"]:
        raise ValueError("unmatched replay without a prior role difference")
    return None


def qualify(manifest: dict[str, Any], end: float) -> dict[str, Any]:
    driver = Driver(manifest, end)
    zero = {
        arm: StageTwoPolicy(
            driver.base, [training.model_for(arm, s, driver.arch).eval() for s in range(3)]
        )
        for arm in "BC"
    }
    zero_scope = (("T_X", 1, 0), ("T_E", 0, 1), ("T_E6", 1, 2))
    covered = set()
    root_counts = 0
    digests = {}
    for table, index, seat in zero_scope:
        spec = screen.specification("eng", table, index, seat)
        lease = Deadline(end, screen.MAX_CASE_SECONDS)
        a = driver.play(spec, "A", lease)
        for arm in "BC":
            result = driver.play(spec, arm, lease, zero=zero[arm])
            if any(result[key] != a[key] for key in ("actions", "state_hash", "focal_actions")):
                raise ValueError("zero override changed a complete N08_Y game")
        covered.update(len(row["legal"]) for row in a["roles"])
        root_counts += len(a["roles"])
        digests[table] = a["state_hash"]
    if covered != {4, 5, 6, 7}:
        raise ValueError("missing complete role-mask coverage")
    return dict(
        commit=manifest["commit"],
        status="PASS",
        zero_games=3 * len(zero_scope),
        zero_source_terminal_sha256=digests,
        legal_counts=sorted(covered),
        role_opportunities=root_counts,
        cold_loaded_ends=6,
    )


def worker_init(manifest: dict[str, Any], end: float) -> None:
    global worker_driver
    worker_driver = Driver(manifest, end)


def play_case(spec: dict[str, Any]) -> int:
    return worker_driver.case(spec)


def load_case(spec: dict[str, Any], commit: str) -> dict[str, Any] | None:
    case = screen.load(screen.case_path(spec))
    if case is not None and (case["spec"] != spec or case["commit"] != commit):
        raise ValueError("confirmation scene is from a different run")
    return case


def collect(
    specs: list[dict[str, Any]], manifest: dict[str, Any], end: float, workers: int
) -> None:
    pending = [s for s in specs if load_case(s, manifest["commit"]) is None]
    done = len(specs) - len(pending)
    print(f"confirm resumed {done}/{SCENE_COUNT} scenes", flush=True)
    remaining = iter(pending)
    while batch := list(islice(remaining, workers * 10)):
        with ProcessPoolExecutor(
            max_workers=workers,
            initializer=worker_init,
            initargs=(manifest, end),
        ) as pool:
            queued = deque(batch)
            live = {}
            while queued or live:
                while queued and len(live) < workers:
                    screen.resources()
                    if time.time() + screen.MAX_CASE_SECONDS + 55 >= end:
                        raise TimeoutError("cutoff cannot fit one bounded three-arm scene")
                    spec = queued.popleft()
                    live[pool.submit(play_case, spec)] = spec
                completed, _ = wait(live, return_when=FIRST_COMPLETED)
                for task in completed:
                    spec = live.pop(task)
                    if task.result() != len(ARMS):
                        raise ValueError("partial three-arm scene")
                    done += 1
                    if done % 12 == 0 or done == SCENE_COUNT:
                        print(
                            f"confirm {done}/{SCENE_COUNT} scenes; "
                            f"{done * 3} games; {spec['table']}",
                            flush=True,
                        )


def effect(values: np.ndarray, draws: np.ndarray, newer: str, older: str, alpha: float) -> dict:
    delta = (values[:, ARMS.index(newer)] - values[:, ARMS.index(older)]) * np.asarray([-1, 1, 1])
    samples = delta[draws].mean(axis=1)
    ci = np.quantile(samples, [alpha / 2, 1 - alpha / 2], axis=0, method="linear")
    return {
        key: dict(mean=float(delta[:, i].mean()), ci=ci[:, i].tolist())
        for i, key in enumerate(KEYS)
    }


def summarize(specs: list[dict[str, Any]], manifest: dict[str, Any]) -> dict[str, Any]:
    values = np.empty((SEEDS, len(TABLES), 4, len(ARMS), len(KEYS)), dtype=np.float64)
    cases = {t: Counter() for t in TABLES}
    overrides = {t: {a: Counter() for a in ARMS} for t in TABLES}
    actual_choices = {t: {a: Counter() for a in ARMS} for t in TABLES}
    opportunity = {t: {a: Counter() for a in ARMS} for t in TABLES}
    phase_order = {t: {a: Counter() for a in ARMS} for t in TABLES}
    disagreements = {t: Counter() for t in TABLES}
    role_time = {t: {a: [] for a in ARMS} for t in TABLES}
    selected_examples = {t: {} for t in TABLES}
    for spec in specs:
        i, table, seat = spec["index"], spec["table"], spec["seat"]
        row = load_case(spec, manifest["commit"])
        if row is None or set(row["arms"]) != set(ARMS):
            raise ValueError("confirmation panel incomplete")
        for arm in ARMS:
            game = row["arms"][arm]
            if not game["replay_verified"]:
                raise ValueError("incomplete semantic replay")
            groups = game["ranking_groups"]
            group = next(g for g, members in enumerate(groups) if seat in members)
            rank = 1 + sum(map(len, groups[:group]))
            first = 1 / len(groups[0]) if group == 0 else 0.0
            if rank != game["rank"] or first != game["win"]:
                raise ValueError("inconsistent terminal ranking")
            values[i, TABLES.index(table), seat, ARMS.index(arm)] = (
                rank,
                first,
                game["scores"][str(seat)],
            )
            timing = 0.0
            for j, role in enumerate(game["roles"]):
                legal = dict(role["legal"])
                chosen, orig = legal[role["chose"]], legal[role["orig"]]
                timing += role["policy_ms"]
                actual_choices[table][arm][chosen] += 1
                opportunity[table][arm][orig] += 1
                phase = ("early", "middle", "late")[3 * j // len(game["roles"])]
                phase_order[table][arm][f"{phase}/{role['order']}/{chosen}"] += 1
                if chosen != orig:
                    overrides[table][arm][f"{orig}->{chosen}"] += 1
                if arm == "A":
                    for newer, older in COMPARISONS:
                        predictions = role["predictions"]
                        disagreements[table][newer + older] += int(
                            predictions[newer] != predictions[older]
                        )
                    disagreements[table]["n"] += 1
            role_time[table][arm].append(timing)
        for newer, older in COMPARISONS:
            key = newer + older
            first = row["first"][key]
            if first != divergence(row["arms"][older], row["arms"][newer], newer, older):
                raise ValueError("recorded first divergence differs from semantic actions")
            cases[table][key] += int(first is not None)
            if first is not None:
                delta = first["ranks"][older] - first["ranks"][newer]
                for side, value in (("gain", delta), ("loss", -delta)):
                    id_ = f"{key}/{side}"
                    if value > selected_examples[table].get(id_, {}).get("value", 0):
                        selected_examples[table][id_] = dict(
                            value=value,
                            case=screen.case_path(spec).as_posix(),
                            **first,
                        )
    r = random.Random(20261210)
    draws = np.asarray([[r.randrange(SEEDS) for _ in range(SEEDS)] for _ in range(10_000)])
    seed_cases = values.mean(axis=2)
    by_group = {table: seed_cases[:, i] for i, table in enumerate(TABLES)}
    by_group["main"] = np.stack([by_group[t] for t in screen.MAIN_TABLES]).mean(axis=0)
    by_group["four_tables"] = seed_cases.mean(axis=1)
    estimates = {
        group: dict(
            arms={
                arm: dict(zip(KEYS, batch[:, i].mean(axis=0).tolist(), strict=True))
                for i, arm in enumerate(ARMS)
            },
            paired={
                newer + older: effect(batch, draws, newer, older, 0.05)
                for newer, older in COMPARISONS
            },
        )
        for group, batch in by_group.items()
    }
    primary = {}
    for newer, older in COMPARISONS:
        result = effect(by_group["main"], draws, newer, older, 0.05 / 3)["rank"]
        minimum = 0.05 if older == "B" else 0.10
        primary[newer + older] = dict(
            **result,
            minimum=minimum,
            passed=result["mean"] >= minimum and result["ci"][0] > 0,
        )
    retention = {}
    for arm in "BC":
        checks = {}
        for table in screen.MAIN_TABLES:
            paired = estimates[table]["paired"][arm + "A"]
            checks[table] = dict(
                rank=paired["rank"]["ci"][0] >= -0.10,
                first=paired["first"]["ci"][0] >= -0.03,
            )
        top_two = estimates["main"]["arms"][arm]["rank"] <= 2.0
        retention[arm] = dict(
            tables=checks,
            top_two=top_two,
            passed=top_two and all(all(x.values()) for x in checks.values()),
        )
    latency = {
        table: {arm: float(np.mean(role_time[table][arm])) for arm in ARMS} for table in TABLES
    }
    eligible = [arm for arm in "BC" if primary[arm + "A"]["passed"] and retention[arm]["passed"]]
    recommendation = (
        "C"
        if "C" in eligible and primary["CB"]["passed"]
        else min(eligible, key=lambda arm: np.mean([latency[t][arm] for t in TABLES]))
        if eligible
        else "A"
    )
    return dict(
        commit=manifest["commit"],
        confirm_games=len(specs) * len(ARMS),
        estimates=estimates,
        primary=primary,
        retention=retention,
        eligible=eligible,
        recommendation=recommendation,
        transformer_gain_supported="C" in eligible and primary["CB"]["passed"],
        role_ms_per_game=latency,
        first_divergence=cases,
        matched_baseline_observation=disagreements,
        actual_choices=actual_choices,
        override=overrides,
        opportunity=opportunity,
        phase_order=phase_order,
        examples=selected_examples,
    )


def execute(end: float, workers: int) -> None:
    screen.resources()
    specs = [
        screen.specification("confirm", table, i, seat)
        for i in range(SEEDS)
        for table in TABLES
        for seat in range(4)
    ]
    manifest = register(specs, end, workers)
    qualified = screen.load(STAGE / "qualification.json.gz")
    if qualified is None:
        qualified = qualify(manifest, end)
        screen.save(STAGE / "qualification.json.gz", qualified)
    if qualified["commit"] != manifest["commit"] or qualified["status"] != "PASS":
        raise ValueError("confirmation qualification identity mismatch")
    print(json.dumps(qualified), flush=True)
    collect(specs, manifest, end, workers)
    result = summarize(specs, manifest)
    screen.save(STAGE / "summary.json.gz", result)
    print(
        json.dumps(
            {k: result[k] for k in ("confirm_games", "primary", "retention", "recommendation")}
        ),
        flush=True,
    )


def supervise(end: float) -> None:
    started = time.time()
    cutoff = time.monotonic() + end - started
    relative = STAGE / "launches" / str(int(started * 1000))
    directory = screen.BACKUP / screen.RUN / relative
    directory.mkdir(parents=True, exist_ok=False)
    child = None
    job = Job()
    population: set[tuple[int, int]] = set()
    error = None
    try:
        with (directory / "output.log").open("xb") as output:
            environment = {
                **os.environ,
                "PYTHONUTF8": "1",
                "OMP_NUM_THREADS": "1",
                "MKL_NUM_THREADS": "1",
            }
            child = subprocess.Popen(
                [sys.executable, "-u", __file__, *sys.argv[1:], "--inside-job"],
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
                        population.add((pid, proc.created_ticks))
                if time.time() >= end or time.monotonic() >= cutoff:
                    raise TimeoutError("native confirmation cutoff")
                time.sleep(0.5)
    except BaseException as exc:
        error = repr(exc)
        raise
    finally:
        job.close()
        if child is not None:
            child.wait(timeout=5)
        remaining = live_identities(population)
        settle = min(time.monotonic() + 5, cutoff)
        while remaining and time.monotonic() < settle:
            time.sleep(0.1)
            remaining = live_identities(population)
        receipt = dict(
            scope="role_confirmation",
            started=started,
            finished=time.time(),
            cutoff=end,
            exit_code=None if child is None else child.returncode,
            error=error,
            processes=sorted(population),
            survivors=remaining,
            output_sha256=sha(directory / "output.log"),
        )
        screen.mirror(relative / "exit.json", encoded(receipt))
        copy_verified(
            directory / "output.log", screen.PRIMARY / screen.RUN / relative / "output.log"
        )
        print(json.dumps({k: v for k, v in receipt.items() if k != "processes"}), flush=True)
        if remaining:
            raise RuntimeError(f"confirmation Job survivors: {remaining}")
    if child.returncode:
        raise SystemExit(child.returncode)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--until", required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=6)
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
