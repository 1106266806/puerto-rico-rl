"""Post-extraction compatibility repair: retain original floating-point candidates.

Frozen replay, exact-tie diagnostics and all committed units remain unchanged.
This new stage corrects the first, failed statistics implementation to the approved
original-candidate contract; it does not change any continuation or its reward.
"""

# ruff: noqa: E402
from __future__ import annotations

import hashlib
import itertools
import json
import os
import sys
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from experiment_ops.core import checked, read, sha
from experiment_ops.native import controller_lock, register, verify_exit
from f21_mixed_repair_continuation import native_bound

from scripts import p2_diag_monitor, p2_native
from scripts import role_ident_control as control
from scripts import role_ident_ops as ops
from scripts import role_ident_work as work
from scripts.role_ident_stats import MAIN, TABLES, reward

PREFIX = "analysis/revision02/"
SCOPE = ops.CONTROL / "revision02"


def proxy_ops(**overrides: Any) -> Any:
    def mapped(name: str) -> str:
        return PREFIX + name[len("analysis/") :] if name.startswith("analysis/") else name

    return types.SimpleNamespace(
        **{
            **vars(ops),
            "get": lambda n: ops.get(mapped(n)),
            "put": lambda n, v, **kw: ops.put(mapped(n), v, **kw),
            **overrides,
        }
    )


def check() -> None:
    ops.freeze_check()
    plan = ops.get("control/revision02/freeze.json")
    for name, digest in plan["files"].items():
        checked(ROOT / name, digest)


def adapt(unit: Any, records: Any) -> Any:
    stat = unit["statistics"]
    seat, greedy = stat["seat"], stat["greedy"]
    games = {(r["repeat"], r["role"]): r["game"] for r in records}
    q = {k: reward(g["ranking_groups"], seat) for k, g in games.items()}
    for split in stat["splits"]:
        choose, confirm = split["choose"], split["confirm"]
        scores = {
            a: sum(games[r, a]["terminal_rank"] for r in choose) / 2
            for a in stat["legal"]
            if a != greedy
        }
        candidate = min(scores, key=lambda a: (-scores[a], a))
        split["exact_minimum_candidate"] = split["candidate"]
        split["float_best"] = sorted(a for a in scores if scores[a] == max(scores.values()))
        split["float_selection_tied"] = len(split["float_best"]) > 1
        split["float_vs_exact_candidate_differs"] = candidate != split["candidate"]
        split["candidate"] = candidate
        gain1 = sum(q[r, candidate] - q[r, greedy] for r in choose) / 2
        gain2 = sum(q[r, candidate] - q[r, greedy] for r in confirm) / 2
        split.update(
            selection_reward_gain=float(gain1),
            confirmation_reward_gain=float(gain2),
            optimism=float(gain1 - gain2),
            confirmation_rank_gain=sum(
                games[r, greedy]["rank"] - games[r, candidate]["rank"] for r in confirm
            )
            / 2,
            positive=gain2 > 0,
            zero=gain2 == 0,
            negative=gain2 < 0,
            candidate_retained=candidate in split["confirmation_best"],
        )
    stat["primary"] = stat["splits"][0]
    return unit


def adjusted_units() -> list[Any]:
    units = []
    for t, i, s in itertools.product(TABLES, range(8), range(4)):
        unit = ops.unit(f"units/{t}/{i:02}_{s}.json.gz")
        records = ops.payload(f"branches/A/{t}/{i:02}_{s}.json")["records"]
        units.append(adapt(unit, records))
    return units


def statistics() -> None:
    check()
    control.clone(work.summarize, all_units=adjusted_units, ops=proxy_ops())()


def audit() -> None:
    check()
    # Preserve and independently audit all original exact metrics using the frozen
    # integer-sixths implementation. Its original-CI check receives the exact
    # diagnostic cube, then the compatibility cube is checked below separately.
    units = work.all_units()
    blocks = [
        sum(
            u["statistics"]["primary"]["confirmation_rank_gain"]
            for u in units
            if u["statistics"]["table"] in MAIN and u["statistics"]["index"] == i
        )
        / 20
        for i in range(8)
    ]
    raw = json.dumps(
        ["EXPERT_POOL_ROLE_VALUE_01", 9600000, "bootstrap", "A-confirmation"], separators=(",", ":")
    ).encode()
    rng = np.random.default_rng(
        int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") & 0x7FFFFFFF
    )
    draws = rng.integers(0, 8, (10000, 8))
    ci = np.quantile(np.array(blocks)[draws].mean(1), [0.025, 0.975]).tolist()

    def read_exact(n: str) -> Any:
        if n == "analysis/summary.json":
            return dict(original_reproduction=dict(ci95=ci))
        return ops.get(n)

    def put_exact(n: str, v: Any) -> str:
        if n != "analysis/validation.json":
            raise ValueError("unexpected frozen audit output")
        return ops.put(PREFIX + "exact_metrics_validation.json", v)

    control.clone(work.audit, ops=proxy_ops(get=read_exact, put=put_exact))()
    adjusted = adjusted_units()
    changes = []
    maximum = 0.0
    original = read(ops.SOURCE / "analysis/A_summary.json")
    old = {(r["table"], r["index"], r["seat"]): r for r in original["rows"]}
    for u in adjusted:
        s = u["statistics"]
        records = ops.payload(f"branches/A/{s['table']}/{s['index']:02}_{s['seat']}.json")[
            "records"
        ]
        for n, selection in enumerate(itertools.combinations(range(4), 2)):
            complement = set(range(4)) - set(selection)
            # Independent original floating reward list, stable action-ID ordering.
            alternatives = sorted(a for a in s["legal"] if a != s["greedy"])
            values = [
                sum(
                    r["game"]["terminal_rank"]
                    for r in records
                    if r["role"] == a and r["repeat"] in selection
                )
                / 2
                for a in alternatives
            ]
            candidate = alternatives[values.index(max(values))]
            means = {
                a: sum(
                    r["game"]["rank"]
                    for r in records
                    if r["role"] == a and r["repeat"] in complement
                )
                / 2
                for a in (candidate, s["greedy"])
            }
            split = s["splits"][n]
            delta = means[s["greedy"]] - means[candidate]
            if (
                split["candidate"] != candidate
                or abs(split["confirmation_rank_gain"] - delta) > 1e-12
            ):
                raise ValueError("independent float compatibility mismatch")
        primary = s["primary"]
        previous = old[s["table"], s["index"], s["seat"]]
        if primary["candidate"] != previous["alternative"]:
            raise ValueError("original candidate not reproduced")
        maximum = max(
            maximum,
            abs(primary["confirmation_rank_gain"] - previous["confirmation_rank_improvement"]),
        )
        if primary["float_vs_exact_candidate_differs"]:
            changes.append(
                dict(
                    table=s["table"],
                    index=s["index"],
                    seat=s["seat"],
                    exact_candidate=primary["exact_minimum_candidate"],
                    original_candidate=primary["candidate"],
                )
            )
    summary = ops.get(PREFIX + "summary.json")
    corrected_blocks = [
        sum(
            u["statistics"]["primary"]["confirmation_rank_gain"]
            for u in adjusted
            if u["statistics"]["table"] in MAIN and u["statistics"]["index"] == i
        )
        / 20
        for i in range(8)
    ]
    corrected_ci = np.quantile(np.array(corrected_blocks)[draws].mean(1), [0.025, 0.975]).tolist()
    if not np.allclose(corrected_ci, summary["original_reproduction"]["ci95"], atol=1e-12, rtol=0):
        raise ValueError("original bootstrap compatibility mismatch")
    exact = ops.get(PREFIX + "exact_metrics_validation.json")
    if maximum > 1e-12:
        raise ValueError("independent original row mismatch")
    ops.put(
        PREFIX + "validation.json",
        {
            **exact,
            "maximum_statistic_difference": max(maximum, exact["maximum_statistic_difference"]),
            "float_candidate_compatibility": "PASS",
            "float_exact_differences": changes,
            "independently_recomputed_blocks": corrected_blocks,
            "independently_recomputed_ci95": corrected_ci,
            "parent_failure_preserved": True,
            "frozen_extraction_unchanged": True,
        },
    )


def freeze() -> None:
    if ops.get("control/external_exit.json")["status"] != "PASS":
        raise ValueError("parent population exit proof required")
    paths = [
        ROOT / "scripts/role_ident_revision.py",
        ROOT / "tests/training/test_role_ident_revision.py",
    ]
    commit = ops.git("rev-parse", "HEAD")
    for p in paths:
        import subprocess

        b = subprocess.check_output(
            ["git", "show", f"{commit}:{p.relative_to(ROOT).as_posix()}"], cwd=ROOT
        )
        if b.replace(b"\r\n", b"\n") != p.read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError("revision not locally committed")
    ops.put(
        "control/revision02/freeze.json",
        dict(
            commit=commit,
            files={p.relative_to(ROOT).as_posix(): sha(p) for p in paths},
            parent_freeze_sha256=sha(ops.PRIMARY / "control/freeze.json"),
            failure_sha256=sha(ops.PRIMARY / "control/failure01.json"),
            root_cause="original_float_tie_compatibility",
            attempts=3,
            extraction="inherit all 192 units after SHA and semantic replay qualification",
            semantics="original actual floating candidate; new exact ties remain descriptive",
        ),
    )


def outer_unlocked() -> None:
    check()
    register(SCOPE)
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    for stage in ("statistics", "audit"):
        proxy = types.SimpleNamespace(WindowBudget=p2_native.WindowBudget)
        proxy.run = lambda *a, proxy=proxy: control.clone(
            p2_native.run, Job=native_bound.CompleteJob, WindowBudget=proxy.WindowBudget
        )(*a)
        root = SCOPE / stage
        result = control.clone(p2_diag_monitor.run, p2_native=proxy)(
            [sys.executable, "-X", "utf8", "scripts/role_ident_revision.py", stage],
            root,
            ops.cutoff("07:30") - 120,
            600,
        )
        ops.put(
            f"control/revision02/{stage}.json",
            dict(
                result=result,
                monitor=p2_diag_monitor.audit(root),  # type: ignore[no-untyped-call]
                resources=read(root / "monitor_result.json"),
            ),
        )
        if result["exit_code"] != 0:
            raise RuntimeError("revision stage failed; preserve attempt")


def outer() -> None:
    with controller_lock(SCOPE):
        outer_unlocked()


def exit_proof() -> None:
    proof = verify_exit(
        [ops.CONTROL],
        [
            dict(
                path=str(ops.CONTROL / "controller.lock"),
                sha256=sha(ops.CONTROL / "controller.lock"),
            )
        ],
    )
    if proof["status"] != "PASS":
        raise ValueError("population not exited")
    ops.put("control/revision02/external_exit.json", proof)


if __name__ == "__main__":
    {
        "statistics": statistics,
        "audit": audit,
        "freeze": freeze,
        "outer": outer,
        "exit": exit_proof,
    }[sys.argv[1]]()
