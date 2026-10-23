"""Independent replay tests: RNG, weighting, gradients and real optimizer equivalence."""

import copy
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from scripts.f55_context import TABLES
from scripts.f55_replay import RoleReplay, replay_loss

from puerto_rico.rl.ppo import PPOConfig, require_torch


def bank() -> RoleReplay:
    games = {}
    for index, table in enumerate(TABLES):
        games[table] = []
        for n in (2, 7):
            obs = np.full((n, 2), index + 1, dtype=np.float32)
            mask = np.ones((n, 4), dtype=np.bool_)
            logp = np.full((n, 4), -np.log(4), dtype=np.float32)
            games[table].append(dict(observations=obs, legal_mask=mask, teacher_logp=logp))
    return RoleReplay(games, "A" * 64, 771)


def toy() -> Any:
    torch = require_torch()

    class Net(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.pi = torch.nn.Linear(2, 4)
            self.v = torch.nn.Linear(2, 1)

        def forward(self, x):
            return self.pi(x), self.v(x).squeeze(-1)

    return Net()


def test_private_rng_restore_and_equal_table_exposure():
    torch = require_torch()
    np.random.seed(123)
    torch.manual_seed(123)
    nr = np.random.get_state()
    tr = torch.get_rng_state().clone()
    a = bank()
    first = a.sample("cpu")
    state = a.snapshot()
    expected = a.sample("cpu")
    b = bank()
    b.restore(state)
    restored = b.sample("cpu")
    for key in first:
        assert torch.equal(expected[key], restored[key])
    assert np.array_equal(nr[1], np.random.get_state()[1])
    assert torch.equal(tr, torch.get_rng_state())
    assert [sum(t == table for t, g, s in a.last_selection) for table in TABLES] == [128] * 4
    assert a.snapshot() == b.snapshot()
    assert a.exposures == 1024
    assert all(not g["observations"].flags.writeable for rows in a.games.values() for g in rows)


@pytest.mark.parametrize("fault", ["bank", "counter", "rng"])
def test_replay_bad_recovery_rejected(fault):
    a = bank()
    saved = a.snapshot()
    if fault == "bank":
        saved["bank_sha256"] = "B" * 64
    elif fault == "counter":
        saved["exposures"] = 1
    else:
        saved["rng"] = {}
    with pytest.raises((ValueError, KeyError)):
        a.restore(saved)


def test_kl_loss_gradient_matches_independent_formula():
    torch = require_torch()
    torch.manual_seed(12)
    a = toy()
    b = copy.deepcopy(a)
    batch = bank().sample("cpu")
    base = a.v.weight.square().sum()
    result = replay_loss(base, a, batch, "R")
    result.backward()
    logits, _ = b(batch["observations"])
    q = torch.softmax(logits, dim=-1)
    independent = (
        b.v.weight.square().sum() + 0.10 * (0.25 * (np.log(0.25) - q.log())).sum(-1).mean()
    )
    independent.backward()
    assert torch.allclose(result, independent)
    for x, y in zip(a.parameters(), b.parameters(), strict=True):
        assert (x.grad is None and y.grad is None) or torch.allclose(
            x.grad, y.grad, atol=1e-7, rtol=1e-6
        )


@pytest.mark.parametrize("fault", ["nonrole", "mask", "teacher", "batch"])
def test_bad_replay_batch_rejected(fault):
    torch = require_torch()
    m = toy()
    batch = bank().sample("cpu")
    if fault == "nonrole":
        batch["is_role"][0] = False
    if fault == "mask":
        batch["legal_mask"][0] = False
    if fault == "teacher":
        batch["teacher_logp"][0, 0] = float("nan")
    if fault == "batch":
        batch["observations"] = batch["observations"][:-1]
    with pytest.raises((ValueError, FloatingPointError)):
        replay_loss(torch.tensor(0.0), m, batch, "R")


def test_control_is_original_update_bit_exact_and_r_one_step_path():
    torch = require_torch()
    from scripts.f40_update import F40PPOUpdater
    from scripts.f55_update import F55PPOUpdater
    from scripts.train_stage_f20 import _digest

    torch.set_num_threads(1)
    torch.manual_seed(122)
    m = toy()
    reference = copy.deepcopy(m).eval().requires_grad_(False)
    rng = np.random.default_rng(888)
    obs = rng.normal(size=(2048, 2)).astype(np.float32)
    mask = np.ones((2048, 4), dtype=np.bool_)
    with torch.no_grad():
        old = torch.log_softmax(m(torch.as_tensor(obs))[0], -1)[:, 0].numpy()
    arrays = dict(
        observations=obs,
        action_masks=mask,
        actions=np.zeros(2048, dtype=np.int64),
        log_probs=old,
        advantages=rng.normal(size=2048).astype(np.float32),
        returns=rng.normal(size=2048).astype(np.float32),
    )
    buffer = SimpleNamespace(flattened=lambda: arrays)
    flags = np.arange(2048) % 10 == 0
    results = []
    for kind in ("old", "U", "R"):
        learner = copy.deepcopy(m)
        teacher = copy.deepcopy(reference)
        optimizer = torch.optim.Adam(learner.parameters(), lr=7.5e-5)
        cls = F40PPOUpdater if kind == "old" else F55PPOUpdater
        update = cls(
            learner, PPOConfig(update_epochs=4, minibatch_size=512), optimizer, teacher, 0.10, 0.10
        )
        if kind != "old":
            update.configure_replay(kind, bank() if kind == "R" else None)
        torch.manual_seed(999)
        metrics = update.update(buffer, flags, 0.0)
        assert all(p.grad is None for p in teacher.parameters())
        assert _digest(teacher.state_dict()) == _digest(reference.state_dict())
        assert {int(s["step"]) for s in optimizer.state.values()} == {16}
        results.append((_digest(learner.state_dict()), _digest(optimizer.state_dict()), metrics))
    assert results[0][:2] == results[1][:2]
    assert results[0][2] == {k: v for k, v in results[1][2].items() if not k.startswith("replay_")}
    assert results[2][0] != results[1][0]
    assert results[1][2]["replay_exposures"] == 0
    assert results[2][2]["replay_exposures"] == 8192


def _resume_core(checkpoint: str, output: str) -> None:
    import json
    from pathlib import Path

    from scripts.f55_update import F55PPOUpdater
    from scripts.train_stage_f20 import _digest

    torch = require_torch()
    torch.set_num_threads(1)
    payload = torch.load(checkpoint, map_location="cpu", weights_only=False)
    model = toy()
    model.load_state_dict(payload["model"])
    teacher = toy()
    teacher.load_state_dict(payload["teacher"])
    teacher.eval().requires_grad_(False)
    optimizer = torch.optim.Adam(model.parameters(), lr=7.5e-5)
    optimizer.load_state_dict(payload["optimizer"])
    sampler = bank()
    sampler.restore(payload["replay"])
    torch.set_rng_state(payload["torch_rng"])
    updater = F55PPOUpdater(
        model, PPOConfig(update_epochs=4, minibatch_size=512), optimizer, teacher, 0.10, 0.10
    )
    updater.configure_replay("R", sampler)
    arrays = payload["buffer"]
    updater.update(SimpleNamespace(flattened=lambda: arrays), payload["flags"], 0.0)
    Path(output).write_text(
        json.dumps(
            dict(
                model=_digest(model.state_dict()),
                optimizer=_digest(optimizer.state_dict()),
                replay=sampler.snapshot(),
                rng=_digest(torch.get_rng_state()),
            )
        ),
        encoding="utf-8",
    )


def test_actual_model_role_observation_encoder_and_update():
    import time

    from scripts.f46_trace import play_recorded_game
    from scripts.f55_context import ENGINEERING, read
    from scripts.f55_evaluation import policies
    from scripts.f55_update import F55PPOUpdater
    from scripts.stage_f20 import balanced_assignments
    from scripts.stage_f30 import legal_log_probs
    from scripts.stage_f39_f41 import TABLE_TEMPLATES
    from scripts.train_stage_f20 import _digest

    torch = require_torch()
    torch.set_num_threads(1)
    common, models = policies("BANK")
    source = models["H"].model
    digest = _digest(source.state_dict())
    namespace = read(ENGINEERING / "engineering_eval_scope/seed_manifest.json")["namespaces"][
        "TARGETED_EVAL"
    ]
    labels = balanced_assignments(TABLE_TEMPLATES["X01"], 0)[0]
    row = play_recorded_game(
        seed=namespace["base"],
        focal=0,
        labels=labels,
        policies={**common, "E": models["H"]},
        deadline_at=time.time() + 90,
        record_trace=True,
    )
    samples = [s for s in row["trace"]["samples"] if s["decision_kind"] == "choose_role"]
    obs = np.asarray([s["observation"] for s in samples], dtype=np.float32)
    masks = np.asarray([s["legal_mask"] for s in samples], dtype=np.bool_)
    with torch.inference_mode():
        logits, _ = source(torch.as_tensor(obs))
        logp = legal_log_probs(logits, torch.as_tensor(masks)).numpy()
    synthetic = RoleReplay(
        {
            table: [
                dict(observations=obs.copy(), legal_mask=masks.copy(), teacher_logp=logp.copy())
            ]
            for table in TABLES
        },
        "C" * 64,
        881,
    )
    index = np.arange(2048) % len(obs)
    actions = np.asarray([s["action_id"] for s in samples], dtype=np.int64)[index]
    arrays = dict(
        observations=obs[index],
        action_masks=masks[index],
        actions=actions,
        log_probs=logp[index, actions],
        advantages=np.linspace(-1, 1, 2048, dtype=np.float32),
        returns=np.zeros(2048, dtype=np.float32),
    )
    learner = copy.deepcopy(source).requires_grad_(True)
    teacher = copy.deepcopy(source)
    optimizer = torch.optim.Adam(learner.parameters(), lr=7.5e-5)
    from scripts.f55_context import RUN_ROOT

    authority = read(RUN_ROOT / "input_manifest.json")["model_sources"]["H"]
    original = torch.load(authority["checkpoint_path"], map_location="cpu", weights_only=False)
    optimizer.load_state_dict(original["optimizer_state"])
    assert _digest(optimizer.state_dict()) == _digest(original["optimizer_state"])
    updater = F55PPOUpdater(
        learner, PPOConfig(update_epochs=4, minibatch_size=512), optimizer, teacher, 0.10, 0.10
    )
    updater.configure_replay("R", synthetic)
    result = updater.update(
        SimpleNamespace(flattened=lambda: arrays), np.ones(2048, dtype=np.bool_), 0.0
    )
    assert result["replay_exposures"] == 8192 and np.isfinite(result["total_loss"])
    assert _digest(source.state_dict()) == digest and all(
        p.grad is None for p in source.parameters()
    )


def test_private_replay_and_optimizer_exact_after_fresh_process(tmp_path):
    import json
    import os
    import sys

    from scripts.f55_update import F55PPOUpdater
    from scripts.train_stage_f20 import _digest

    torch = require_torch()
    torch.set_num_threads(1)
    torch.manual_seed(7711)
    model = toy()
    teacher = copy.deepcopy(model).eval().requires_grad_(False)
    optimizer = torch.optim.Adam(model.parameters(), lr=7.5e-5)
    sampler = bank()
    rng = np.random.default_rng(119)
    obs = rng.normal(size=(2048, 2)).astype(np.float32)
    with torch.inference_mode():
        old = torch.log_softmax(model(torch.as_tensor(obs))[0], -1)[:, 0].numpy()
    arrays = dict(
        observations=obs,
        action_masks=np.ones((2048, 4), dtype=np.bool_),
        actions=np.zeros(2048, dtype=np.int64),
        log_probs=old,
        advantages=rng.normal(size=2048).astype(np.float32),
        returns=rng.normal(size=2048).astype(np.float32),
    )
    flags = np.arange(2048) % 4 == 0
    updater = F55PPOUpdater(
        model, PPOConfig(update_epochs=4, minibatch_size=512), optimizer, teacher, 0.10, 0.10
    )
    updater.configure_replay("R", sampler)
    updater.update(SimpleNamespace(flattened=lambda: arrays), flags, 0.0)
    checkpoint = tmp_path / "one.pt"
    output = tmp_path / "restored.json"
    torch.save(
        dict(
            model=model.state_dict(),
            teacher=teacher.state_dict(),
            optimizer=optimizer.state_dict(),
            replay=sampler.snapshot(),
            torch_rng=torch.get_rng_state(),
            buffer=arrays,
            flags=flags,
        ),
        checkpoint,
    )
    updater.update(SimpleNamespace(flattened=lambda: arrays), flags, 0.0)
    expected = dict(
        model=_digest(model.state_dict()),
        optimizer=_digest(optimizer.state_dict()),
        replay=sampler.snapshot(),
        rng=_digest(torch.get_rng_state()),
    )
    import time

    from scripts.f55_native import run_command

    run_command(
        [
            sys.executable,
            "-B",
            "-c",
            "from tests.training.test_f55_replay import _resume_core;"
            "import sys;_resume_core(*sys.argv[1:])",
            str(checkpoint),
            str(output),
        ],
        f"replay_resume_{time.time_ns()}",
        time.time() + 60,
        dict(os.environ),
    )
    assert json.loads(output.read_text(encoding="utf-8")) == expected
