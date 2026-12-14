"""Report294 nested labels, matched optimization budgets, replayable replicas."""

from __future__ import annotations

import hashlib
import io
import random
import re
import subprocess
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from datetime import datetime
from pathlib import Path

import numpy as np
import torch

# isort: off
import run_n08y_role_depth_width as depth
import run_n08y_role_training as tr

from experiment_ops.core import Deadline, checked, sha
from experiment_ops.native import controller_lock
# isort: on

s = tr.screen
RUN = "N08Y_ROLE_DATA_SCALE_01"
DOMAIN = "pr-n08y-role-data-scale-v1"
END = datetime.fromisoformat("2026-12-14T11:55:00+08:00").timestamp()
CONTROL = Path("control")
SIZES = {"train_add": 288, "probe": 96, "confirm": 128}
ARMS = ("S", "D")
BUDGET = 2048
ASSETS = depth.ASSETS


def setup():
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    s.RUN, s.DOMAIN = RUN, DOMAIN


def register():
    tr.PATHS += (
        "scripts/final_noon_scale.py",
        "reports/report294_N08_Y_ROLE_DATA_SCALE_DESIGN.md",
        "prompts/prompt224_FINAL_NOON_EXECUTION.md",
        "scripts/run_n08y_role_depth_width.py",
        "scripts/run_n08y_role_confirm.py",
    )
    head = depth.frozen_source()
    audit = s.verify_seeds()
    occupied = {
        i
        for values in (*audit["domains"].values(), *s.builder_seed_audit()["seeds"].values())
        for i in values
    }
    for path, digest in audit["registry_sha256"].items():
        raw = checked(s.PRIMARY / path, digest).read_bytes()
        occupied.update(map(int, re.findall(rb"(?<![\w.])\d+(?![\w.])", raw)))
    for prefix, n in (
        ("policy-ensemble-n8", 48),
        ("economic-confirm-n10", 96),
        ("settler-capacity-n9", 48),
        ("role-economy-n5", 48),
        ("role-router-n6", 48),
    ):
        occupied.update(
            int(hashlib.sha256(f"pr-final-20261202-{prefix}/{i}".encode()).hexdigest()[:15], 16)
            for i in range(n)
        )
    assets = s.verify_assets()
    s.RUN = depth.RUN
    old = s.load(CONTROL / "freeze.json.gz")
    occupied.update(x["seed"] for panel in old["specs"].values() for x in panel)
    setup()
    panels, skipped = {}, {}
    for split, n in SIZES.items():
        i = 0
        skipped[split] = []
        panel = []
        for ordinal in range(n):
            while (value := s.seed(f"{split}/{i}")) in occupied:
                skipped[split].append(i)
                i += 1
            if not 0 <= value < 2**60:
                raise ValueError("protected domain")
            occupied.add(value)
            for table in tuple(s.TABLES) if split == "confirm" else s.MAIN_TABLES:
                for seat in range(4):
                    spec = s.specification(split, table, ordinal, seat)
                    spec.update(seed_index=i, seed=value)
                    panel.append(spec)
            i += 1
        panels[split] = panel
    path = CONTROL / "freeze.json.gz"
    prior = s.load(path)
    commit = prior["commit"] if prior else head
    subprocess.run(["git", "diff", "--exit-code", commit, head, "--", *tr.PATHS], check=True)
    manifest = dict(
        commit=commit,
        cutoff=END,
        domain=DOMAIN,
        assets=assets,
        specs=panels,
        skipped=skipped,
        registries=audit["registry_sha256"],
        steps=BUDGET,
        batch=tr.BATCH,
        arms=ARMS,
        replicas=list(tr.REPLICAS),
        dataset=depth.DATA_SHA,
        dimensions={a: depth.ARCH["dimensions"][a] for a in ARMS},
        torch=str(torch.__version__),
    )
    s.save(path, manifest)
    return manifest


def training_data(data, level, manifest):
    tr.ROOTS = 768 * level
    tr.STAGE = Path(f"level{level}")
    tr.UPDATES = BUDGET
    if level == 1:
        return data, depth.DATA_SHA
    specs = manifest["specs"]["train_add"][: 768 * (level - 1)]
    extra, digest, stats = tr.materialize(specs, s.FrozenN08Y(ASSETS), manifest["commit"], END)
    combined = [torch.cat([left, right]) for left, right in zip(data, extra, strict=True)]
    path = tr.STAGE / "nested.json.gz"
    s.save(path, dict(original=depth.DATA_SHA, appended=digest, counts=stats, n=tr.ROOTS))
    return combined, sha(s.BACKUP / RUN / path)


def model_at(arm, rep, step, level):
    raw = s.mirror(Path(f"level{level}/checkpoints/{arm}{rep}/{step:04d}.pt"))
    model = tr.model_for(arm, rep, depth.ARCH)
    loaded = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)
    if (
        loaded["step"] != step
        or loaded["identity"]["arm"] != arm
        or loaded["identity"]["replica"] != rep
    ):
        raise ValueError("checkpoint mismatch")
    model.load_state_dict(loaded["model"])
    return model.eval()


def reproduce(arm, rep, data):
    rows, legal, orig, _ = data
    current = model_at(arm, rep, 512, 1)
    s.RUN = depth.RUN
    try:
        raw = s.mirror(Path(f"stage2/checkpoints/{arm}{rep}/0512.pt"))
    finally:
        s.RUN = RUN
    historical = tr.model_for(arm, rep, depth.ARCH)
    historical.load_state_dict(
        torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)["model"]
    )
    left, right = [depth.scores([m], rows, orig) for m in (current, historical.eval())]
    error = float(np.max(np.abs(left - right)))
    if not error <= 1e-6 or any(
        depth.select_role(a, b.numpy(), int(c)) != depth.select_role(d, b.numpy(), int(c))
        for a, b, c, d in zip(left, legal, orig, right, strict=True)
    ):
        raise ValueError("512-step replication")
    return error


def fit(data, level, manifest):
    data, digest = training_data(data, level, manifest)
    results = []
    for rep in tr.REPLICAS:
        for arm in ARMS:
            s.resources()
            if time.time() + 120 >= END:
                return False
            entry = tr.fit(arm, rep, depth.ARCH, data, digest, END, manifest["commit"])
            if level == 1:
                entry["reproduction_error"] = reproduce(arm, rep, data)
            results.append(entry)
        if results[-1]["sampling_sha256"] != results[-2]["sampling_sha256"]:
            raise ValueError("unmatched draws")
    s.save(tr.STAGE / "trained.json.gz", dict(ends=results))
    print("trained", level, flush=True)
    return True


def init(commit, probe):
    setup()
    tr.worker_init(END, commit)
    if probe:
        global models
        models = {
            (level, a, k): [model_at(a, r, k, level) for r in tr.REPLICAS]
            for level in (1, 2, 4)
            for a in ARMS
            for k in sorted({512, level * 512, 2048})
        }


def probe_root(spec):
    s.resources()
    lease = Deadline(END - 20, s.MAX_CASE_SECONDS)
    source, root = s.source_game(ASSETS, spec, tr.worker_base, lease, qualify=False)
    features, legal, orig = tr.tensor_row(root, spec["seat"], tr.worker_base)
    rows = torch.as_tensor(features)[None, ...]
    preds = {}
    for (level, a, k), group in models.items():
        for r, m in enumerate(group):
            p = depth.scores([m], rows, torch.tensor([orig]))[0]
            depth.select_role(p, legal, orig)
            preds[f"{a}{level}_{k}_{r}"] = p.tolist()
    receipt = dict(
        commit=tr.worker_commit,
        spec=spec,
        predictions=preds,
        original=root["original"],
        legal=root["legal"],
    )
    s.save(CONTROL / "predictions" / s.case_path(spec), receipt)
    worlds = [s.fork_batch(ASSETS, spec, root, r, tr.worker_base, lease) for r in range(1, 9)]
    lease.check()
    s.save(s.case_path(spec), dict(**receipt, source=source, root=root, worlds=worlds))
    return 8 * len(root["legal"]), 0


def collect(manifest, limit, probe=False):
    specs = manifest["specs"]["probe" if probe else "train_add"][:limit]
    commit = manifest["commit"]
    pending = []
    forks = 0
    for spec in specs:
        case = tr.registered_case(spec, commit)
        if case is None:
            pending.append(spec)
        else:
            if not probe:
                tr.targets(case)
            forks += len(case["worlds"]) * len(case["root"]["legal"])
    done = limit - len(pending)
    print("restored", done, "of", limit, "forks", forks, flush=True)
    if not pending:
        return True
    free = s.resources()["available_ram"] / 2**30
    workers = max(1, min(7, int((free - 6.9) / 0.71)))
    print("workers", workers, flush=True)
    queue = iter(pending)
    live = set()
    with ProcessPoolExecutor(workers, initializer=init, initargs=(commit, probe)) as pool:
        while True:
            while len(live) < workers and time.time() + s.MAX_CASE_SECONDS + 30 < END:
                if s.resources()["available_ram"] < 6.35 * 2**30 and live:
                    break
                spec = next(queue, None)
                if spec is None:
                    break
                live.add(pool.submit(probe_root if probe else tr.collect_root, spec))
            if not live:
                break
            ready, live = wait(live, return_when=FIRST_COMPLETED)
            for task in ready:
                forks += task.result()[0]
                done += 1
                if done % 8 == 0 or done == limit:
                    print(time.strftime("%H:%M:%S"), done, "/", limit, "forks", forks, flush=True)
    return done == limit


def evaluate(manifest):
    rng = random.Random(20261211)
    draws = np.asarray([[rng.randrange(96) for _ in range(96)] for _ in range(10000)])
    series = {}
    opportunities = 0
    for spec in manifest["specs"]["probe"]:
        row = tr.registered_case(spec, manifest["commit"])
        receipt = s.load(CONTROL / "predictions" / s.case_path(spec))
        if not row["source"]["replay_verified"] or receipt != {
            key: row[key] for key in ("spec", "commit", "predictions", "original", "legal")
        }:
            raise ValueError("pre-fork or replay audit")
        ranks = s.rank_rows(row)
        orig = row["root"]["original"]
        eligible = s.pick(ranks[:4], orig) != orig
        opportunities += eligible
        legal = set(ranks[0])
        mask = np.array([i in legal for i in tr.ROLE_IDS])
        gain = {a: np.mean([r[orig] - r[a] for r in ranks[4:]]) for a in legal}
        predictions = {k: np.asarray(p) for k, p in row["predictions"].items()}
        for key in {k.rsplit("_", 1)[0] for k in predictions}:
            predictions[key] = np.mean([predictions[f"{key}_{r}"] for r in tr.REPLICAS], axis=0)
        for key, p in predictions.items():
            forced = max(legal - {orig}, key=lambda a: (p[tr.ROLE_SLOT[a]], -a))
            actual = tr.ROLE_IDS[depth.select_role(p, mask, tr.ROLE_SLOT[orig])]
            series.setdefault(key, []).append(
                (gain[forced] if eligible else 0, gain[actual], actual != orig)
            )
    means = {}
    stats = {}
    for key, values in series.items():
        x = np.array(values).reshape(96, 8, 3)
        means[key] = x[:, :, 0].mean(axis=1)
        changed = x[:, :, 2].astype(bool)
        effects = x[:, :, 1][changed]
        stats[key] = dict(
            ranking=depth.effect(means[key], draws, 0.0125),
            within=float(x[:, :, 0].sum() / opportunities) if opportunities else None,
            actual=depth.effect(x[:, :, 1].mean(axis=1), draws, 0.0125),
            changed=int(changed.sum()),
            retained=int((~changed).sum()),
            outcomes=[int((np.sign(effects) == n).sum()) for n in (1, 0, -1)],
        )
    g2 = means["S4_2048"] - means["S1_2048"]
    g4 = means["D4_2048"] - means["D1_2048"]
    contrasts = {
        k: depth.effect(v, draws, 0.0125)
        for k, v in dict(
            G2=g2, G4=g4, extra=g4 - g2, depth4=means["D4_2048"] - means["S4_2048"]
        ).items()
    }
    passed = (
        all(
            depth.exceeds(contrasts[k], v)
            for k, v in dict(G4=0.05, extra=0.03, depth4=0.05).items()
        )
        and stats["D4_2048"]["actual"]["mean"] > 0
    )
    s.save(
        CONTROL / "probe.json.gz",
        dict(stats=stats, opportunities=opportunities, contrasts=contrasts, passed=passed),
    )
    print("probe gate", passed, contrasts, flush=True)


FINAL_ARMS = ("A", "S1", "D1", "S4", "D4")


class FinalDriver(depth.confirm.Driver):
    def __init__(self):
        self.assets = ASSETS
        self.base = s.FrozenN08Y(ASSETS)
        self.policies = {
            name: depth.StageTwoPolicy(
                self.base, [model_at(name[0], r, BUDGET, int(name[1])) for r in tr.REPLICAS]
            )
            for name in FINAL_ARMS[1:]
        }


def confirm_init(commit):
    global driver, identity
    setup()
    identity = commit
    driver = FinalDriver()


def confirm_case(spec):
    s.resources()
    if time.time() + 310 >= END:
        return False
    lease = Deadline(END - 20, s.MAX_CASE_SECONDS)
    arms = {a: driver.play(spec, a, lease, shadow=a == "A") for a in FINAL_ARMS}
    s.save(s.case_path(spec), dict(commit=identity, spec=spec, arms=arms))
    return True


def confirm(manifest):
    if not s.load(CONTROL / "probe.json.gz")["passed"]:
        return
    commit = manifest["commit"]
    specs = manifest["specs"]["confirm"]
    with ProcessPoolExecutor(4, initializer=confirm_init, initargs=(commit,)) as pool:
        for i in range(0, len(specs), 16):
            batch = [spec for spec in specs[i : i + 16] if not tr.registered_case(spec, commit)]
            if not all(pool.map(confirm_case, batch)):
                return
    x = np.empty((128, 4, 4, 5, 2))
    for spec in specs:
        case = tr.registered_case(spec, commit)
        for i, a in enumerate(FINAL_ARMS):
            game = case["arms"][a]
            if not game["replay_verified"]:
                raise ValueError("replay failed")
            x[spec["index"], list(s.TABLES).index(spec["table"]), spec["seat"], i] = (
                game["rank"],
                game["win"],
            )
    rng = random.Random(20261211)
    draws = np.array([[rng.randrange(128) for _ in range(128)] for _ in range(10000)])
    tables = {}
    for i, t in enumerate(s.TABLES):
        diff = (x[:, i, :, 4] - x[:, i, :, 0]).mean(axis=1)
        tables[t] = dict(
            averages=x[:, i].mean(axis=(0, 1)).tolist(),
            rank=depth.effect(-diff[:, 0], draws, 0.05),
            first=depth.effect(diff[:, 1], draws, 0.05),
        )
    main = x[:, [list(s.TABLES).index(t) for t in s.MAIN_TABLES]].mean(axis=(1, 2))
    a, s1, d1, s4, d4 = main[:, :, 0].T
    g2, g4 = s1 - s4, d1 - d4
    contrasts = {
        k: depth.effect(v, draws, 0.05 / 6)
        for k, v in dict(G2=g2, G4=g4, extra=g4 - g2, depth4=s4 - d4, S4=a - s4, D4=a - d4).items()
    }
    passed = (
        all(
            depth.exceeds(contrasts[k], v)
            for k, v in dict(G4=0.05, extra=0.03, depth4=0.05, D4=0.10).items()
        )
        and d4.mean() <= 2
        and all(
            tables[t]["rank"]["ci"][0] >= -0.10 and tables[t]["first"]["ci"][0] >= -0.03
            for t in s.MAIN_TABLES
        )
    )
    s.save(
        CONTROL / "confirm.json.gz",
        dict(
            tables=tables,
            arms=FINAL_ARMS,
            contrasts=contrasts,
            main=main.mean(axis=0).tolist(),
            passed=bool(passed),
        ),
    )


def execute():
    s.RUN = depth.PRIOR
    manifest = register()
    data = depth.dataset()
    proof = depth.engineering(data, manifest["commit"])
    proof.pop("resource_snapshot")
    s.save(CONTROL / "qualification.json.gz", proof)
    print("qualification", proof, flush=True)
    if "--qualify" in sys.argv:
        return
    for level in (1, 2, 4):
        if level > 1 and not collect(manifest, 768 * (level - 1)):
            return
        if not fit(data, level, manifest):
            return
    if collect(manifest, 768, True):
        evaluate(manifest)
        confirm(manifest)


if __name__ == "__main__":
    if "--inside-job" in sys.argv:
        execute()
    else:
        s.RUN = RUN
        with controller_lock(s.BACKUP / RUN):
            tr.supervise(END, entrypoint=__file__, stage=CONTROL, label=RUN)
