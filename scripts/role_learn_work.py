"""Frozen demonstrations, bounded BC, fresh-state PPO and fixed model evaluation."""

# ruff: noqa: E402
from __future__ import annotations

import copy
import json
import os
import random
import sys
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
import torch
from experiment_ops.core import Deadline, encoded, sha
from experiment_ops.native import register

from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.rl.expert_pool_credit import ActorCritic
from puerto_rico.rl.expert_pool_credit_train import Resources, Trainer, configure, cpu_state
from puerto_rico.rl.rewards import terminal_rank
from scripts import role_confirm_runtime as confirm
from scripts import role_learn_data as data
from scripts import role_learn_ops as ops
from scripts.credit_evaluation import EvaluationLane
from scripts.followup_work import choose
from scripts.p2_transactions import fingerprint
from scripts.qualify_expert_pool_p2 import equal
from scripts.role_confirm_work import model as mother
from scripts.role_ident_replay import replay
from scripts.role_value_work import output


def setup(maximum: int = 300) -> tuple[Any, float]:
    register(ops.CONTROL)
    ops.freeze_check()
    ops.input_check()
    if os.environ.get("NIGHT_WORKLOAD") == "TRAINING":
        from scripts.night_resume import read_resume_receipt, verify_resume

        digest, resume = read_resume_receipt()
        if os.environ.get("ROLE_LEARN_RESUME_SHA") != digest:
            raise ValueError("worker did not inherit the consumed night restore point")
        verify_resume(ROOT, resume)
    configure()
    return Deadline(confirm.cutoff("07:30") - 120, maximum), time.perf_counter()


def production_admission(data_only: bool = False) -> None:
    if os.environ.get("NIGHT_WORKLOAD") != "TRAINING" or not os.environ.get(
        "ROLE_LEARN_RESUME_SHA"
    ):
        raise ValueError(
            "production requires the qualified night adapter and consumed restore binding"
        )
    if ops.get("control/qualification.json")["status"] != "PASS":
        raise ValueError("real learning qualification not passed")
    name = "initial" if data_only else "full_dataset"
    if ops.get(f"control/budgets/{name}.json")["admitted"] is not True:
        raise ValueError("complete fixed production budget not admitted")


def demo(domain: str, index: int) -> None:
    lease, start = setup()
    if domain != "Q":
        production_admission(data_only=True)
    lane: Any = EvaluationLane(Path(ops.manifest()["experts"]), ops.data_spec(domain, index))  # type: ignore[no-untyped-call]
    bot = StrategicHeuristicBot(cross_round_enabled=True)
    resource = Resources("cpu")
    records: list[Any] = []
    while not lane.env.done:
        lease.check()
        if len(records) % 32 == 0:
            resource.check()
        frame = lane.frame()
        action = int(
            bot.act(
                lane.env.observe(lane.seat), lane.env.state.pending_decision, lane.env.action_mask()
            )
        )
        row = data.pack(frame, action)
        if domain == "Q":
            restored = data.unpack([row])
            if (
                restored[0][0].tobytes() != frame["entities"].tobytes()
                or not np.array_equal(restored[1][0], frame["padding"])
                or not np.array_equal(restored[2][0], frame["mask"])
            ):
                raise ValueError("demonstration packing is not lossless")
        records.append(row)
        lane.transition(action)
    game = lane.result()
    game["terminal_rank"] = terminal_rank(game["ranking_groups"], lane.seat)
    game = json.loads(encoded(game))
    trajectory = replay(game, None, None, lease.check)
    payload = dict(
        domain=domain,
        index=index,
        game=game,
        trajectory=trajectory,
        focal_records=records,
        supervised_updates=0,
        ppo_updates=0,
    )
    name = f"data/{domain}/{index:04}.pkl.gz"
    digest = ops.save_bundle(name, payload)
    lease.check()
    ops.put(
        f"data/{domain}/receipts/{index:04}.json",
        dict(
            payload=name,
            sha256=digest,
            domain=domain,
            index=index,
            records=len(records),
            nonforced=sum(not r["forced"] for r in records),
            seconds=time.perf_counter() - start,
            resources=resource.check(),
        ),
    )
    print("DEMO", domain, index, len(records), flush=True)


def load_demo(domain: str, index: int) -> Any:
    row = ops.get(f"data/{domain}/receipts/{index:04}.json")
    value = ops.load_bundle(row["payload"], row["sha256"])
    if value["domain"] != domain or value["index"] != index:
        raise ValueError("demonstration domain mismatch")
    return value


def compile_data(domain: str, count: int) -> None:
    lease, _ = setup(900)
    expected = {"train": 512, "validation": 128, "Q": 8}[domain]
    if count != expected:
        raise ValueError("cannot shrink fixed demonstration dataset")
    kinds: dict[str, list[Any]] = {}
    files = {}
    for i in range(count):
        lease.check()
        value = load_demo(domain, i)
        files[str(i)] = ops.get(f"data/{domain}/receipts/{i:04}.json")["sha256"]
        for j, row in enumerate(value["focal_records"]):
            if not row["forced"]:
                kinds.setdefault(row["kind"], []).append((i, j))
    ops.put(
        f"data/{domain}/index.json",
        dict(
            domain=domain,
            games=count,
            kinds=kinds,
            files=files,
            observations="lossless_sparse_float32",
            hidden_fields=False,
        ),
    )
    print("DATA INDEX", domain, {k: len(v) for k, v in kinds.items()}, flush=True)


def dataset(domain: str) -> Any:
    index = ops.get(f"data/{domain}/index.json")
    return data.Dataset(index, lambda i: load_demo(domain, i))


def save_state(
    run: str, stage: str, update: int, state: Any, metrics: Any, progress: bool = False
) -> Any:
    rows = ops.chain(run, stage)
    old = rows[-1] if rows else None
    if not progress:
        step = 100 if stage == "bc" else 1
        expected = 0 if old is None else min(old["update"] + step, 2000 if stage == "bc" else 128)
        if update != expected:
            raise ValueError("checkpoint cursor not the fixed next update")
    name = f"runs/{run}/{stage}/checkpoints/{update:04}_{uuid.uuid4().hex}.pkl.gz"
    digest = ops.save_bundle(name, dict(run=run, stage=stage, update=update, state=state))
    row = dict(
        run=run,
        stage=stage,
        update=update,
        payload=name,
        sha256=digest,
        state_fingerprint=fingerprint(state),
        metrics=metrics,
        previous_sha256=None
        if old is None
        else sha(ops.PRIMARY / ops.receipt(run, stage, old["update"])),
    )
    receipt = (
        f"runs/{run}/{stage}/progress/{uuid.uuid4().hex}.json"
        if progress
        else ops.receipt(run, stage, update)
    )
    ops.put(receipt, row)
    return row


def load_state(row: Any) -> Any:
    envelope = ops.load_bundle(row["payload"], row["sha256"])
    if tuple(envelope[k] for k in ("run", "stage", "update")) != tuple(
        row[k] for k in ("run", "stage", "update")
    ):
        raise ValueError("checkpoint run/stage/cursor identity mismatch")
    if not row["payload"].startswith(f"runs/{row['run']}/{row['stage']}/checkpoints/"):
        raise ValueError("checkpoint path identity mismatch")
    state = envelope["state"]
    if fingerprint(state) != row["state_fingerprint"]:
        raise ValueError("checkpoint full-state fingerprint mismatch")
    arm, seed_label = row["run"].split("/")
    if arm not in ops.manifest()["arms"] or seed_label not in ("s0", "s1", "s2"):
        raise ValueError("unregistered checkpoint run")
    if row["stage"] == "bc":
        if (state["arm"], state["seed_index"], state["update"]) != (
            arm,
            int(seed_label[1:]),
            row["update"],
        ):
            raise ValueError("BC state run/counter mismatch")
    elif row["stage"] == "ppo":
        if (state["kind"], state["group"], state["run_seed"], state["updates"]) != (
            "A",
            "C1M",
            ops.run_seed(int(seed_label[1:])),
            row["update"],
        ):
            raise ValueError("PPO state identity or counter mismatch")
    else:
        raise ValueError("unknown checkpoint stage")
    if os.environ.get("ROLE_LEARN_RESUME_SHA"):
        from scripts.night_resume import read_resume_receipt

        digest, resume = read_resume_receipt()
        if digest != os.environ["ROLE_LEARN_RESUME_SHA"]:
            raise ValueError("changed runtime admission")
        admitted = resume["cursor"].get(row["run"] + "/" + row["stage"])
        if admitted is not None:
            base = admitted["bc_updates"] if row["stage"] == "bc" else admitted["updates"]
            chain = {r["update"]: r for r in ops.chain(row["run"], row["stage"])}
            if (
                base > row["update"]
                or base not in chain
                or chain[base]["sha256"] != admitted["checkpoint_sha256"]
            ):
                raise ValueError("worker checkpoint does not descend from admitted cursor")
        elif (
            resume["cursor"].get("fresh_factory", {}).get("checkpoint_sha256")
            != ops.manifest()["source"]["sha256"]
        ):
            raise ValueError("fresh child run is not bound to the admitted mother")
    return state


def cold_endpoint(arm: str, seed_index: int) -> None:
    setup(600)
    run = f"{arm}/s{seed_index}"
    saved = load_state(ops.get(ops.receipt(run, "ppo", 128)))
    if saved["updates"] != 128 or saved["partial"]:
        raise ValueError("endpoint is not exactly 128 complete updates")
    trainer = Trainer(
        "A",
        ops.run_seed(seed_index),
        Path(ops.manifest()["expert_backup"]),
        saved=saved,
        group="C1M",
        diagnostics=False,
    )
    try:
        equal(saved, trainer.snapshot())
        ops.put(
            f"control/final_restore/{arm}_s{seed_index}.json",
            dict(
                status="PASS",
                new_samples=0,
                new_updates=0,
                independent_backup=True,
                state_fingerprint=fingerprint(saved),
                resources=trainer.resources.check(),
            ),
        )
    finally:
        trainer.close()


def framework_rng() -> Any:
    return dict(
        random=random.getstate(),
        numpy=np.random.get_state(),
        torch=torch.get_rng_state(),
        cuda=torch.cuda.get_rng_state_all(),
    )


def restore_framework(value: Any) -> None:
    random.setstate(value["random"])
    np.random.set_state(value["numpy"])
    torch.set_rng_state(value["torch"].cpu())
    torch.cuda.set_rng_state_all([v.cpu() for v in value["cuda"]])


def new_bc(arm: str, seed_index: int, qualification: bool = False) -> tuple[Any, Any, Any, Any]:
    if arm not in ("R", "J"):
        raise ValueError("unknown BC route")
    m = mother()
    for p in m.value.parameters():
        p.requires_grad_(False)
    for module in (m.encoder, m.policy):
        for p in module.parameters():
            p.requires_grad_(True)
    optimizer = torch.optim.Adam(
        [p for p in m.parameters() if p.requires_grad],
        lr=3e-4,
        betas=(0.9, 0.999),
        eps=1e-5,
        weight_decay=0,
    )
    labels = ("Q", "bc", seed_index) if qualification else ("bc", seed_index)
    rng = np.random.default_rng(ops.seed(*labels))
    random.seed(ops.seed(*labels, "random"))
    np.random.seed(ops.seed(*labels, "numpy"))
    torch.manual_seed(ops.seed(*labels, "torch"))
    return m, optimizer, rng, copy.deepcopy(m.value.state_dict())


def bc_step(m: Any, optimizer: Any, rng: Any, samples: Any, arm: str) -> Any:
    arrays = samples.sample(arm, rng, 256)
    x, padding, mask, actions = [torch.as_tensor(v, device="cuda") for v in arrays]
    logits, _ = m(x, padding)
    distribution: Any = torch.distributions.Categorical(
        logits=logits.masked_fill(~mask, -torch.inf)
    )
    loss = -distribution.log_prob(actions).mean()
    if not torch.isfinite(loss):
        raise FloatingPointError("nonfinite BC loss")
    optimizer.zero_grad(set_to_none=True)
    loss.backward()
    norm = torch.nn.utils.clip_grad_norm_(
        [p for p in m.parameters() if p.requires_grad], 0.5, error_if_nonfinite=True
    )
    optimizer.step()
    if not all(torch.isfinite(p).all() for p in m.parameters()):
        raise FloatingPointError("nonfinite BC parameters")
    return dict(
        loss=float(loss.detach()),
        entropy=float(distribution.entropy().mean().detach()),
        agreement=float(
            (logits.masked_fill(~mask, -torch.inf).argmax(-1) == actions).float().mean()
        ),
        gradient_norm=float(norm),
    )


def bc(arm: str, seed_index: int) -> None:
    lease, start = setup(600)
    production_admission()
    if arm not in ops.manifest()["arms"]:
        raise ValueError("BC route not admitted")
    run = f"{arm}/s{seed_index}"
    m, optimizer, rng, original_value = new_bc(arm, seed_index)
    rows = ops.chain(run, "bc")
    u = 0
    if rows:
        saved = load_state(rows[-1])
        if (saved["arm"], saved["seed_index"]) != (arm, seed_index):
            raise ValueError("BC checkpoint identity")
        m.load_state_dict(saved["model"], strict=True)
        optimizer.load_state_dict(saved["optimizer"])
        rng.bit_generator.state = saved["rng"]
        restore_framework(saved["framework_rng"])
        u = saved["update"]
    else:
        save_state(
            run,
            "bc",
            0,
            dict(
                arm=arm,
                seed_index=seed_index,
                update=0,
                model=cpu_state(m.state_dict()),
                optimizer=cpu_state(optimizer.state_dict()),
                rng=copy.deepcopy(rng.bit_generator.state),
                framework_rng=framework_rng(),
            ),
            dict(initial=True),
        )
    if u >= 2000:
        return
    samples, resource = dataset("train"), Resources("cuda")
    metrics = []
    end = min(u + 100, 2000)
    while u < end:
        lease.check()
        metrics.append(bc_step(m, optimizer, rng, samples, arm))
        u += 1
        resource.check()
    equal(original_value, m.value.state_dict())
    save_state(
        run,
        "bc",
        u,
        dict(
            arm=arm,
            seed_index=seed_index,
            update=u,
            model=cpu_state(m.state_dict()),
            optimizer=cpu_state(optimizer.state_dict()),
            rng=copy.deepcopy(rng.bit_generator.state),
            framework_rng=framework_rng(),
        ),
        dict(steps=metrics, seconds=time.perf_counter() - start, resources=resource.check()),
    )
    print("BC", run, u, flush=True)


def starting_weights(arm: str, seed_index: int) -> Any:
    if arm == "P":
        return cpu_state(mother().state_dict())
    row = ops.get(ops.receipt(f"{arm}/s{seed_index}", "bc", 2000))
    return load_state(row)["model"]


def validate_bc(arm: str, seed_index: int) -> None:
    lease, _ = setup(900)
    model = evaluation_model(f"{arm}_s{seed_index}_bc")
    original = mother()
    samples = dataset("validation")
    result = {}
    resources = Resources("cuda")
    with torch.inference_mode():
        for kind, pool in samples.kinds.items():
            totals = dict(
                count=0, nll=0.0, entropy=0.0, agreement=0, mother_agreement=0, kl_from_mother=0.0
            )
            for begin in range(0, len(pool), 256):
                lease.check()
                rows = [samples.get(int(g), int(i)) for g, i in pool[begin : begin + 256]]
                x, padding, mask, actions = [
                    torch.as_tensor(v, device="cuda") for v in data.unpack(rows)
                ]
                logits, _ = model(x, padding)
                baseline, _ = original(x, padding)
                logp = torch.log_softmax(logits.masked_fill(~mask, -torch.inf), -1)
                logq = torch.log_softmax(baseline.masked_fill(~mask, -torch.inf), -1)
                safe_p, safe_q = logp.masked_fill(~mask, 0), logq.masked_fill(~mask, 0)
                probability_p = logp.exp()
                probability_q = logq.exp()
                totals["count"] += len(rows)
                totals["nll"] += float(-logp.gather(1, actions[:, None]).sum())
                totals["entropy"] += float(-(probability_p * safe_p).sum())
                totals["agreement"] += int((logp.argmax(-1) == actions).sum())
                totals["mother_agreement"] += int((logq.argmax(-1) == actions).sum())
                totals["kl_from_mother"] += float((probability_q * (safe_q - safe_p)).sum())
                resources.check()
            result[kind] = {
                k: (v if k == "count" else v / totals["count"]) for k, v in totals.items()
            }
    ops.put(
        f"validation/{arm}_s{seed_index}.json",
        dict(metrics=result, selection_used=False, early_stop=False, resources=resources.check()),
    )
    print("BC VALIDATION", arm, seed_index, "complete; not a selection gate", flush=True)


def ppo(arm: str, seed_index: int) -> None:
    lease, start = setup(600)
    production_admission()
    if arm not in ops.manifest()["arms"]:
        raise ValueError("PPO route not admitted")
    run = f"{arm}/s{seed_index}"
    rows = ops.chain(run, "ppo")
    saved = load_state(rows[-1]) if rows else None
    if saved and saved["updates"] >= 128:
        return
    initial_weights = starting_weights(arm, seed_index) if not rows else None
    trainer = Trainer(
        "A",
        ops.run_seed(seed_index),
        Path(ops.manifest()["experts"]),
        saved=saved,
        group="C1M",
        diagnostics=False,
    )
    try:
        if not rows:
            assert initial_weights is not None
            trainer.model.load_state_dict(initial_weights, strict=True)
            if trainer.optimizer.state or trainer.updates or trainer.partial:
                raise ValueError("PPO must start with fresh optimizer, env and update counter")
            save_state(run, "ppo", 0, trainer.snapshot(), dict(initial=True, bc_loss=False))
        else:
            equal(saved, trainer.snapshot())

        def progress(state: Any, phase: Any) -> None:
            save_state(run, "ppo", state["updates"], state, dict(phase=phase), progress=True)

        metrics = trainer.unit(lease, progress=progress)
        save_state(
            run,
            "ppo",
            trainer.updates,
            trainer.snapshot(),
            dict(
                original_metrics=metrics,
                seconds=time.perf_counter() - start,
                bc_loss=False,
                teacher_actions=0,
                resources=trainer.resources.check(),
            ),
        )
        print("PPO", run, trainer.updates, flush=True)
    finally:
        trainer.close()


def evaluation_model(condition: str) -> Any:
    if condition == "mother":
        return mother()
    arm, seed_label, stage = condition.split("_")
    index = int(seed_label[1:])
    endpoint = 2000 if stage == "bc" else 128
    row = ops.get(ops.receipt(f"{arm}/s{index}", stage, endpoint))
    state = load_state(row)
    m = ActorCritic("A").to("cuda").eval()
    m.load_state_dict(state["model"], strict=True)
    m.requires_grad_(False)
    return m


def evaluate(
    condition: str,
    mode: str,
    table: str,
    index: int,
    shared_model: Any = None,
    qualification: bool = False,
) -> None:
    lease, start = setup()
    if not qualification:
        production_admission()
    if condition not in [*ops.manifest()["conditions"], "Strategic"] or mode not in ops.MODES:
        raise ValueError("unregistered evaluation condition")
    if condition == "Strategic" and mode != "argmax":
        raise ValueError("Strategic is a single deterministic reference")
    specification = ops.evaluation_spec(table, index)
    if qualification:
        specification["seed"] = ops.seed("Q", "evaluation", "game", table, index)
        specification["stream"] = f"{ops.ID}/Q/evaluation"
    lane: Any = EvaluationLane(Path(ops.manifest()["experts"]), specification)  # type: ignore[no-untyped-call]
    m = (
        None
        if condition == "Strategic"
        else (shared_model if shared_model is not None else evaluation_model(condition))
    )
    bot = StrategicHeuristicBot(cross_round_enabled=True)
    rng = torch.Generator(device="cuda").manual_seed(
        ops.seed("Q/evaluation" if qualification else "evaluation", "focal", table, index)
    )
    records: list[Any] = []
    resource = Resources("cuda")
    while not lane.env.done:
        lease.check()
        if len(records) % 32 == 0:
            resource.check()
        f = lane.frame()
        if m is not None:
            # Counterfactual diagnostic only: never carry an unexecuted micro-plan.
            bot.reset()
        teacher = int(
            bot.act(
                lane.env.observe(lane.seat), lane.env.state.pending_decision, lane.env.action_mask()
            )
        )
        if m is None:
            selected, entropy = teacher, 0.0
        else:
            logits, _ = output(m, f)
            mask = torch.as_tensor(f["mask"], device="cuda")
            selected = int(choose(logits, mask, mode, f["decision"], rng))
            distribution: Any = torch.distributions.Categorical(
                logits=logits.masked_fill(~mask, -torch.inf)
            )
            entropy = float(distribution.entropy())
        if not f["mask"][selected]:
            raise ValueError("illegal learned policy action")
        records.append(
            dict(
                decision=f["decision"],
                uid=list(f["decision_uid"]),
                micro=f["micro_index"],
                action=selected,
                teacher=teacher,
                entropy=entropy,
                forced=int(f["mask"].sum()) == 1,
            )
        )
        lane.transition(selected)
    game = lane.result()
    game["terminal_rank"] = terminal_rank(game["ranking_groups"], lane.seat)
    game = json.loads(encoded(game))
    trace = replay(game, None, None, lease.check)
    name = (
        "qualification/" if qualification else ""
    ) + f"evaluation/{condition}/{mode}/{table}/{index:02}.pkl.gz"
    digest = ops.save_bundle(
        name,
        dict(
            condition=condition,
            mode=mode,
            table=table,
            index=index,
            game=game,
            trajectory=trace,
            records=records,
        ),
    )
    ops.put(
        "receipts/" + name + ".json",
        dict(
            payload=name,
            sha256=digest,
            condition=condition,
            mode=mode,
            table=table,
            index=index,
            seconds=time.perf_counter() - start,
            resources=resource.check(),
        ),
    )
    print("EVAL", condition, mode, table, index, game["rank"], flush=True)


def evaluate_block(condition: str, mode: str, table: str, begin: int) -> None:
    if begin % 4 or not 0 <= begin <= 28:
        raise ValueError("unregistered four-seat evaluation block")
    m = None if condition == "Strategic" else evaluation_model(condition)
    for index in range(begin, begin + 4):
        receipt_name = f"receipts/evaluation/{condition}/{mode}/{table}/{index:02}.pkl.gz.json"
        if (ops.PRIMARY / receipt_name).exists():
            row = ops.get(receipt_name)
            ops.load_bundle(row["payload"], row["sha256"])
        else:
            evaluate(condition, mode, table, index, m)


def qualify_evaluation(table: str, mode: str) -> None:
    setup()
    m = mother()
    for index in range(4):
        evaluate("mother", mode, table, index, m, qualification=True)


if __name__ == "__main__":
    command = sys.argv[1]
    if command == "demo":
        demo(sys.argv[2], int(sys.argv[3]))
    elif command == "compile":
        compile_data(sys.argv[2], int(sys.argv[3]))
    elif command == "bc":
        bc(sys.argv[2], int(sys.argv[3]))
    elif command == "ppo":
        ppo(sys.argv[2], int(sys.argv[3]))
    elif command == "validate_bc":
        validate_bc(sys.argv[2], int(sys.argv[3]))
    elif command == "cold_endpoint":
        cold_endpoint(sys.argv[2], int(sys.argv[3]))
    elif command == "eval":
        evaluate(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]))
    elif command == "evalblock":
        evaluate_block(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]))
    elif command == "qual_eval":
        qualify_evaluation(sys.argv[2], sys.argv[3])
    else:
        raise ValueError("unknown learning operation")
