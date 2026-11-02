"""Independent final statistics, cold input restoration and immutable source bundles."""

# ruff: noqa: E402
from __future__ import annotations

import io as stream_io
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from experiment_ops.core import checked, sha
from experiment_ops.native import register, verify_exit

from scripts import role_value_ops as ops


def validate() -> None:
    register(ops.CONTROL / "maintenance/final_validator")
    from scripts.p2_diag_monitor import audit
    from scripts.role_value_resume import check

    check()
    if ops.get("control/production03/status.json")["status"] != "A_COMPLETE_TRAINING_SCREEN_FAILED":
        raise ValueError("finalizer is registered for the no-training terminal only")
    old = ops.get("analysis/A_summary.json")
    if (old["source_games"], old["continuations"], old["training_screen"]) != (192, 4168, False):
        raise ValueError("unexpected scientific terminal")
    for arm in ops.ARMS:
        if ops.exists(f"receipts/revision02/training/A/{arm}.json"):
            raise ValueError("unexpected formal training despite failed screen")
    if ops.exists("analysis/C_summary.json"):
        raise ValueError("unexpected formal C evaluation")
    rows, suffixes = [], 0
    for table in ops.TABLES:
        for index in range(8):
            source = ops.payload(f"collection/A/{table}/{index:02}.json")
            for seat, origin in enumerate(source["roots"]):
                data = ops.payload(f"branches/A/{table}/{index:02}_{seat}.json")
                games = {(r["repeat"], r["role"]): r["game"] for r in data["records"]}
                legal, greedy = origin["legal"], origin["greedy"]
                if set(games) != {(rep, a) for rep in range(4) for a in legal} or len(games) != len(
                    data["records"]
                ):
                    raise ValueError("continuation coverage differs")
                candidates = [
                    (sum(games[rep, a]["terminal_rank"] for rep in (0, 1)) / 2, a)
                    for a in legal
                    if a != greedy
                ]
                chosen = sorted(candidates, key=lambda v: (-v[0], v[1]))[0][1]
                baseline = sum(games[r, greedy]["rank"] for r in (2, 3)) / 2
                alternative = sum(games[r, chosen]["rank"] for r in (2, 3)) / 2
                score_delta = (
                    sum(
                        games[r, chosen]["scores"][str(seat)]
                        - games[r, greedy]["scores"][str(seat)]
                        for r in (2, 3)
                    )
                    / 2
                )
                rows.append(
                    dict(
                        table=table,
                        index=index,
                        seat=seat,
                        greedy=greedy,
                        candidate=chosen,
                        improvement=baseline - alternative,
                        greedy_rank=baseline,
                        candidate_rank=alternative,
                        score_delta=score_delta,
                    )
                )
                suffixes += len(games)
    blocks = np.asarray(
        [
            sum(r["improvement"] for r in rows if r["index"] == i and r["table"] != "T5") / 20
            for i in range(8)
        ]
    )
    draws = np.random.default_rng(ops.seed("bootstrap", "A-confirmation")).integers(
        0, 8, (10000, 8)
    )
    ci = np.quantile(blocks[draws].mean(1), [0.025, 0.975])
    np.testing.assert_allclose(blocks, old["effect"]["blocks"], atol=1e-12, rtol=0)
    np.testing.assert_allclose(ci, old["effect"]["ci95"], atol=1e-12, rtol=0)
    if abs(float(blocks.mean()) - old["effect"]["mean"]) > 1e-12 or suffixes != 4168:
        raise ValueError("independent aggregate mismatch")
    tables = {}
    for t in ops.TABLES:
        selected = [r for r in rows if r["table"] == t]
        tables[t] = dict(
            n=len(selected),
            greedy_rank=sum(r["greedy_rank"] for r in selected) / 32,
            candidate_rank=sum(r["candidate_rank"] for r in selected) / 32,
            improvement=sum(r["improvement"] for r in selected) / 32,
            score_delta=sum(r["score_delta"] for r in selected) / 32,
            positive=sum(r["improvement"] > 0 for r in selected),
            zero=sum(r["improvement"] == 0 for r in selected),
            negative=sum(r["improvement"] < 0 for r in selected),
        )
    monitors = {}
    for name in (
        "outer_qualification",
        "revision02/outer_qualification",
        "production02/outer",
        "production03/outer",
    ):
        monitors[name] = audit(ops.CONTROL / name)
    inputs = ops.get("control/input_inventory.json")
    for item in inputs["files"]:
        a, b = Path(item["primary"]), Path(item["backup"])
        checked(a, item["sha256"])
        checked(b, item["sha256"])
        if os.path.samestat(a.stat(), b.stat()):
            raise ValueError("source input replicas alias")
    proof = verify_exit(
        [ops.CONTROL / "production03"],
        [
            dict(
                path=str(ops.CONTROL / "production03/controller.lock"),
                sha256=sha(ops.CONTROL / "production03/controller.lock"),
            )
        ],
    )
    if proof["status"] != "PASS":
        raise ValueError("scientific controller still alive")
    ops.put(
        "analysis/final_validation.json",
        dict(
            status="PASS",
            states=len(rows),
            continuations=suffixes,
            tables=tables,
            blocks=blocks.tolist(),
            ci95=ci.tolist(),
            mean=float(blocks.mean()),
            formal_supervised_updates=0,
            formal_ppo_updates=0,
            engineering_supervised_updates=600,
            monitors=monitors,
            inputs_verified=len(inputs["files"]),
            scientific_exit=proof,
            old_failed_terminals_preserved=True,
            rows=rows,
        ),
    )
    print("FINAL_INDEPENDENT_STATISTICS_PASS", tables, flush=True)
    cold_restore()
    bundle_sources()


def cold_restore() -> None:
    import torch

    from puerto_rico.rl.expert_pool_credit_train import Resources, configure
    from scripts import followup_work as parent
    from scripts.qualify_expert_pool_p2 import equal
    from scripts.role_diag_work import frame_fingerprint
    from scripts.role_value_work import RoleLane, model, output, policy_digest

    configure()
    resource = Resources("cuda")
    # The trusted original loader validates the entire serialized endpoint before exposing weights.
    source = parent.get("runs/C1M/receipts/0128.json")
    left = parent.load(source, backup=False)
    right = parent.load(source, backup=True)
    equal(left, right)
    del left, right
    m = model()
    before = policy_digest(m)
    cases = []
    for table, index, seat in (("T1", 0, 0), ("T5", 7, 3)):
        origin = ops.payload(f"collection/A/{table}/{index:02}.json")["roots"][seat]
        value = ops.load_blob(origin["blob"], backup=True)
        lane = RoleLane.restore(Path(ops.manifest()["experts"]), value["snapshot"])
        equal(value["snapshot"], lane.snapshot())
        frame = lane.frame()
        if frame_fingerprint(frame) != value["input_sha256"]:
            raise ValueError("cold restored observation differs")
        logits, hidden = output(m, frame)
        np.testing.assert_allclose(logits[:7].cpu().numpy(), value["logits"], atol=1e-5, rtol=1e-5)
        np.testing.assert_allclose(hidden.cpu().numpy(), value["hidden"], atol=1e-5, rtol=1e-5)
        cases.append(dict(table=table, index=index, seat=seat, exact_typed_state=True))
    if before != policy_digest(m):
        raise ValueError("mother policy modified during cold check")
    ops.put(
        "control/final_cold_restore.json",
        dict(
            status="PASS",
            mother_sha256=ops.EXPECTED,
            entire_primary_backup_checkpoint_equal=True,
            cases=cases,
            new_gameplay_transitions=0,
            new_optimizer_updates=0,
            resources=resource.check(),
            cuda_peak=torch.cuda.max_memory_allocated(),
        ),
    )
    print("FINAL_COLD_RESTORE_PASS", flush=True)


def bundle_sources() -> None:
    files: dict[str, str] = {}
    for relative in (
        "control/execution.json",
        "control/revision02/execution.json",
        "control/production02/execution.json",
        "control/production03/execution.json",
    ):
        for name, h in ops.get(relative)["files"].items():
            if name in files and files[name] != h:
                raise ValueError("frozen source versions conflict")
            files[name] = h
    buf = stream_io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, h in sorted(files.items()):
            p = ROOT / name
            checked(p, h)
            archive.writestr(name, p.read_bytes())
    digest = ops.write_bytes("delivery/frozen_sources.zip", buf.getvalue())
    ops.put("control/frozen_source_inventory.json", dict(files=files, bundle_sha256=digest))
    print("SOURCE_BUNDLE_PASS", len(files), flush=True)


def bounded() -> None:
    from scripts.p2_diag_monitor import audit
    from scripts.role_value_resume import monitored

    register(ops.CONTROL / "maintenance/final_validation_launcher")
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    scope = ops.CONTROL / "maintenance/final_validation_command"
    result = monitored(
        [sys.executable, "scripts/role_value_finalize.py", "validate"],
        scope,
        ops.cutoff("08:00") - 120,
        900,
    )
    ops.put("control/final_validation_receipt.json", dict(result=result, monitor=audit(scope)))
    if result["exit_code"] != 0:
        raise RuntimeError("final validation failed; preserve source results")


if __name__ == "__main__":
    {"bounded": bounded, "validate": validate}[sys.argv[1]]()
