"""Actual rollout/store integration; admission authorities use explicit test doubles only."""

import base64
import pickle
import time

import numpy as np
from scripts import f55_training as training
from scripts.f55_context import ENGINEERING, RUN_ROOT, TABLES, read
from scripts.f55_protocol import publish, sha
from scripts.f55_replay import RoleReplay
from scripts.train_stage_f20 import _digest


def test_actual_runtime_rollout_transaction_and_restore(monkeypatch, tmp_path):
    from scripts.f46_trace import play_recorded_game
    from scripts.f55_evaluation import policies
    from scripts.stage_f20 import balanced_assignments
    from scripts.stage_f30 import legal_log_probs
    from scripts.stage_f39_f41 import TABLE_TEMPLATES

    torch = training.require_torch()
    torch.set_num_threads(1)
    common, models = policies("BANK")
    base = read(ENGINEERING / "engineering_eval_scope/seed_manifest.json")["namespaces"][
        "TARGETED_EVAL"
    ]["base"]
    row = play_recorded_game(
        seed=base + 1,
        focal=0,
        labels=balanced_assignments(TABLE_TEMPLATES["X01"], 1)[0],
        policies={**common, "E": models["H"]},
        deadline_at=time.time() + 120,
        record_trace=True,
    )
    samples = [s for s in row["trace"]["samples"] if s["decision_kind"] == "choose_role"]
    obs = np.asarray([s["observation"] for s in samples], dtype=np.float32)
    mask = np.asarray([s["legal_mask"] for s in samples], dtype=np.bool_)
    with torch.inference_mode():
        logits, _ = models["H"].model(torch.as_tensor(obs))
        logp = legal_log_probs(logits, torch.as_tensor(mask)).numpy()

    # These small repeated arrays are an engineering fixture, never a 512-game science bank.
    def fixture_loader(path, seed):
        assert path == RUN_ROOT / "bank/bank_manifest.json"
        return RoleReplay(
            {
                t: [dict(observations=obs.copy(), legal_mask=mask.copy(), teacher_logp=logp.copy())]
                for t in TABLES
            },
            "A" * 64,
            seed,
        )

    monkeypatch.setattr(RoleReplay, "load", fixture_loader)
    monkeypatch.setattr(training, "verify_source", lambda root: "B" * 64)
    monkeypatch.setattr(training, "check_source", lambda: None)
    assert tmp_path.resolve().is_relative_to(
        ENGINEERING.resolve()
    ) or tmp_path.resolve().is_relative_to((training.ROOT / "runs").resolve())
    # Explicit temporary test root is redirected under the permitted engineering subtree.
    root = ENGINEERING / "runtime_body_fixtures" / (tmp_path.name + "_" + str(time.time_ns()))
    root.mkdir(parents=True)
    inputs, parent, updates = training.runtime_inputs(root)
    space = read(RUN_ROOT / "seed_manifest.json")["namespaces"]["TARGETED_INSTRUMENT_s0"]
    publish(root / "seed_manifest.json", dict(namespaces={"INSTRUMENT_s0": space}))
    publish(
        root / "manifest.json",
        dict(protocol=training.PROTOCOL, run_kind="INSTRUMENT", started_at=time.time()),
    )

    def identity(where, run, kind):
        assert kind == "INSTRUMENT" and run in {"s0U", "s0R"}
        spec = training.RUN_SPEC[run]
        item = training.RecoveryIdentity(
            protocol=training.PROTOCOL,
            run_kind=kind,
            run_id=run,
            arm=spec["arm"],
            replicate=0,
            parent_checkpoint_sha256=training.PARENT_SHA256,
            parent_global_steps=training.PARENT_GLOBAL_STEPS,
            parent_update_count=updates,
            target_samples=4096,
            training_seed=space["base"],
            curriculum_hash=training.sha256_json(training.curriculum_identity(spec["arm"])),
            started_at=read(root / "manifest.json")["started_at"],
            manifest_hash=sha(root / "manifest.json"),
            source_hash="B" * 64,
            input_hash=sha(RUN_ROOT / "input_manifest.json"),
            seed_hash=sha(root / "seed_manifest.json"),
            plan_hash="C" * 64,
            learning_rate=training.LEARNING_RATE,
            effective_config_hash=training.sha256_json(
                training.config_for_model(run, parent).to_dict()
            ),
            optimizer_transition=training.OPTIMIZER_TRANSITION,
            objective_config_hash=training.sha256_json(training.objective(spec["arm"])),
            reference_checkpoint_sha256=training.PARENT_SHA256,
            reference_config_hash=training.sha256_json(parent.to_dict()),
            uniform_anchor_beta=0.10,
            numpy_version=np.__version__,
            bank_sha256="A" * 64,
            replay_seed=base,
        )
        item.validate()
        return item

    monkeypatch.setattr(training, "recovery_identity", identity)
    finish = time.time() + 900
    for run in ("s0U", "s0R"):
        live = training.build_runtime(root, run, "INSTRUMENT")
        training.execute_one_update(live, training.make_lease(root, run, "INSTRUMENT", 0, finish))
        # Recover the complete runtime from its actual atomic generation pointer.
        restored = training.build_runtime(root, run, "INSTRUMENT")
        assert restored["added"] == 2048
        assert _digest(live["model"].state_dict()) == _digest(restored["model"].state_dict())
        assert _digest(live["optimizer"].state_dict()) == _digest(
            restored["optimizer"].state_dict()
        )

        def semantic_collector(collector):
            state = collector.state_snapshot()
            # Pickle memo/representation bytes need not match after decode/encode;
            # compare every actual environment value, as the inherited recovery tests do.
            return {
                **state,
                "lanes": [
                    {**lane, "environment": pickle.loads(base64.b64decode(lane["environment"]))}
                    for lane in state["lanes"]
                ],
            }

        assert _digest(semantic_collector(live["collector"])) == _digest(
            semantic_collector(restored["collector"])
        )
        if run.endswith("R"):
            assert restored["role_replay"].snapshot() == live["role_replay"].snapshot()
            assert restored["role_replay"].exposures == 8192
        else:
            assert restored["role_replay"] is None
        training.execute_one_update(
            restored, training.make_lease(root, run, "INSTRUMENT", 2048, finish)
        )
        assert restored["store"].committed_samples() == 4096
        committed = torch.load(
            restored["store"].committed_checkpoint(), map_location="cpu", weights_only=False
        )
        assert committed["stage_f24_state"]["added_updates"] == 2
        assert committed["global_env_steps"] == training.PARENT_GLOBAL_STEPS + 4096
        if run.endswith("R"):
            assert committed["stage_f24_state"]["role_replay"]["exposures"] == 16384
