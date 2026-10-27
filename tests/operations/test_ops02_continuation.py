"""Additive continuation checks; all original assertions remain unchanged."""

from __future__ import annotations

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from ops_reliability.common import ROOT, bound_environment, publish, read, sha
from ops_reliability.continuation02 import fault_histories, guard
from ops_reliability.control import ready
from scripts.night_process import run_tree
from scripts.night_recovery import Supervisor


@pytest.mark.parametrize(
    "body,passes", [(None, False), ("READY = False\n", False), ("READY = True\n", True)]
)
def test_legacy_gate_is_an_explicit_engineering_input(
    tmp_path: Path, body: str | None, passes: bool
) -> None:
    path = tmp_path / "launch.py"
    if body is not None:
        path.write_text(body, encoding="utf8")
    if passes:
        ready(path)
    else:
        with pytest.raises((FileNotFoundError, RuntimeError)):
            ready(path)


def history(repo: Path, stage_ids: list[int], terminal: str) -> dict[str, Any]:
    plan = repo / "plan.json"
    publish(plan, {"repository": str(repo), "evidence": "runs/night"})
    controller = object.__new__(Supervisor)
    controller.root = repo / "runs/night"
    controller.sha = sha(plan)
    controller.events = []
    for rep in stage_ids:
        stage = f"s{rep}_fault8"
        controller.event("STAGE_STARTED", stage=stage)
        controller.event("FAILURE", stage=stage)
        controller.event("AGENT_RESPONSE", role="diagnose")
        controller.event("AGENT_RESPONSE", role="repair")
        controller.event("REPAIR_FINISHED", passed=True)
        controller.event("STAGE_FINISHED", stage=stage)
    controller.event(terminal)
    return {
        "plan": str(plan),
        "sha256": sha(plan),
        "final_event_sha256": sha(
            controller.root / "events" / f"{len(controller.events) - 1:04}.json"
        ),
    }


def test_lineage_requires_all_three_actual_fault_trajectories_once(tmp_path: Path) -> None:
    parent = history(tmp_path / "parent", [0], "ENGINEERING_REVISION_REQUIRED")
    current = history(tmp_path / "current", [1, 2], "COMPLETE")
    manifest = {"lineage": [parent]}
    fault_histories(tmp_path / "current", manifest, Path(current["plan"]))
    duplicate = history(tmp_path / "duplicate", [0, 1, 2], "COMPLETE")
    with pytest.raises(ValueError, match="duplicated"):
        fault_histories(tmp_path / "duplicate", manifest, Path(duplicate["plan"]))


def test_original_frozen_manifest_still_verifies_with_additive_execution_code() -> None:
    import ops_reliability.common as common

    path = common.EVIDENCE / "source_manifest.json"
    if not path.exists():
        pytest.fail("original scientific manifest is a required input")
    value = guard(path, sha(path))
    assert value["qualification_status"] == "PASS"
    assert all(sha(ROOT / n) == h for n, h in value["source_hashes"].items())


def test_continuation_status_plain_route_is_strictly_readonly(tmp_path: Path) -> None:
    root = tmp_path / "control"
    root.mkdir()
    marker = root / "marker"
    marker.write_bytes(b"untouched")
    before = {str(p): sha(p) for p in root.rglob("*") if p.is_file()}
    env = dict(bound_environment())
    env.pop("OPS_REGISTER_ROOT", None)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), str(ROOT)])
    code = run_tree(
        [
            sys.executable,
            "-X",
            "utf8",
            "-B",
            "-m",
            "ops_reliability.continuation02",
            "status",
            "--control-root",
            str(root),
        ],
        ROOT,
        tmp_path / "native",
        time.time() + 30,
        env,
    )
    assert code == 0
    assert before == {str(p): sha(p) for p in root.rglob("*") if p.is_file()}
    assert "NOT_STARTED" in (tmp_path / "native/stdout.log").read_text()
    assert read(tmp_path / "native/closed.json")["all_job_processes_exited"]


def test_forced_process_race_prepares_once_before_claim(tmp_path: Path) -> None:
    worker = """
import os,sys,time
from contextlib import nullcontext
from pathlib import Path
import ops_reliability.continuation02 as c
from scripts.night_process import run_tree as real_run
root=Path(sys.argv[1])
if sys.argv[2]=='inject_no_mutex':c.exclusive=lambda _:nullcontext()
c.guard=lambda *a,**k:{'control_root':str(root)}
def prepare(_):
    with (root/'prepare_calls').open('a') as stream:stream.write(str(os.getpid())+'\\n')
    time.sleep(.5)
    path=root/'plan.json';c.publish(path,{'fixture':True});return path
c.prepare=prepare
def native_stub(argv,cwd,target,deadline,env):
    args=[sys.executable,'-X','utf8','-B','-c','print("isolated observer fixture")']
    return real_run(args,cwd,target,time.time()+15,env)
c.run_tree=native_stub
(root/('ready_'+str(os.getpid()))).write_bytes(b'ready')
while not (root/'go').exists():time.sleep(.01)
raise SystemExit(c.run_layer('run',root/'unused_manifest.json','fixture'))
"""
    env = dict(bound_environment())
    for variant, expected in (("guarded", 1), ("inject_no_mutex", 2)):
        root = tmp_path / variant
        root.mkdir()
        command = [sys.executable, "-X", "utf8", "-B", "-c", worker, str(root), variant]
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(
                    run_tree, command, ROOT, tmp_path / f"{variant}_{i}", time.time() + 45, env
                )
                for i in range(2)
            ]
            limit = time.monotonic() + 20
            while len(list(root.glob("ready_*"))) < 2 and time.monotonic() < limit:
                time.sleep(0.01)
            assert len(list(root.glob("ready_*"))) == 2
            (root / "go").write_bytes(b"race")
            codes = sorted(f.result() for f in futures)
        assert codes == [0, 1]
        assert len((root / "prepare_calls").read_text().splitlines()) == expected
        claim = read(root / "launch_claim.json")
        assert claim["plan_sha256"] == sha(root / "plan.json")
        assert read(root / "observer_external_exit.json")["all_job_processes_exited"]
        for i in range(2):
            assert read(tmp_path / f"{variant}_{i}/closed.json")["all_job_processes_exited"]


def test_incomplete_report_handles_unparented_qualification_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import ops_reliability.continuation02 as continuation

    primary, backup, control = tmp_path / "data", tmp_path / "backup", tmp_path / "control"
    source = tmp_path / "science.json"
    publish(source, {"fixture": "isolated scientific identity"})
    publish(primary / "ops_control.json", {"manifest_sha256": sha(source)})
    manifest = tmp_path / "execution.json"
    publish(manifest, {"science_parent": None})
    monkeypatch.setattr(continuation, "PRIMARY", primary)
    monkeypatch.setattr(continuation, "BACKUP", backup)
    continuation.deliver(control, manifest, 2)
    result = read(control / "report_receipt.json")
    assert result["scientific_status"] == "NOT_ASSESSED"
    assert result["science_manifest_sha256"] == sha(source)
    assert sha(Path(result["report"])) == result["report_sha256"]
    assert sha(backup / Path(result["report"]).relative_to(primary)) == result["report_sha256"]
