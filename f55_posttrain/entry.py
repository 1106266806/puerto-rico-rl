"""One new driver, original private Job lifecycle, and the existing night supervisor."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from scripts.f55_deadline import arm_native_deadline

from f55_posttrain import context as c
from f55_posttrain import runtime as r
from f55_posttrain.authority import formal_chain, inherited
from f55_posttrain.delivery import deliver, postcheck

r.life.__dict__.update(report=deliver, postcheck=postcheck)


def prelaunch() -> None:
    from scripts.f55_protocol import agent_configuration

    agent_configuration()
    c.authority()
    inherited(fresh=True)
    request = c.read(c.CONTROL / "quota_requests/POSTTRAIN01_launch.json")
    observation = c.read(c.CONTROL / "quota_observations/POSTTRAIN01_launch.json")
    from scripts.f55_quota import validate_api_evidence

    validate_api_evidence(observation)
    if observation.get("source") != "codex_get_usage_limits" or (
        observation.get("control_sha256") != c.sha(c.authority_path())
        or request.get("control_sha256") != c.sha(c.authority_path())
    ):
        raise ValueError("launch quota source/control binding differs")
    if (
        observation.get("request_sha256")
        != c.sha(c.CONTROL / "quota_requests/POSTTRAIN01_launch.json")
        or not request["requested_at"]
        <= observation["observed_at"]
        <= time.time()
        <= request["expires_at"]
    ):
        raise ValueError("launch quota freshness differs")
    if c.read(c.CONTROL / "qualification_result.json")["status"] != "PASS":
        raise ValueError("real process qualification required")
    if (c.CONTROL / "launch_claim.json").exists():
        raise FileExistsError("new window already claimed")
    if any(
        (c.RUN / name).exists()
        for name in ("dev_result.json", "dev_task_manifest.json", "analysis_result.json")
    ):
        raise ValueError("production output already exists before admission")
    if time.time() + 900 >= c.COMPUTE_END:
        raise TimeoutError("no complete initial DEV unit fits")
    saved = c.read(c.CONTROL / "inheritance_receipt.json")
    for name, digest in saved["artifacts"].items():
        if c.sha(c.ROOT / name).lower() != digest:
            raise ValueError("inherited recovery artifact differs")


def launch() -> int:
    own = r.register_own("launcher")
    arm_native_deadline(time.time() + 300)
    prelaunch()
    r.clear({own})
    now = time.time()
    budget = dict(
        protocol=c.PROTOCOL,
        decided_at=now,
        durations=c.DURATIONS,
        required_compute_seconds=sum(c.DURATIONS.values()),
        required_exit_seconds=2700,
        repair_seconds=5400,
        max_attempts=2,
        forecast_fits=now + sum(c.DURATIONS.values()) + 5400 <= c.COMPUTE_END,
        forecast_is_advisory=True,
        compute_finish_at=c.COMPUTE_END,
        hard_deadline=c.HARD_END,
        old_repairs_preserved=True,
    )
    c.publish(c.CONTROL / "budget.json", budget)
    c.publish(
        c.CONTROL / "admission.json",
        dict(
            status="ACCEPTED",
            at=now,
            budget_sha256=c.sha(c.CONTROL / "budget.json"),
            execution_manifest_sha256=c.sha(c.authority_path()),
            inherited_formal_sha256=c.FORMAL,
            quota_observation_sha256=c.sha(
                c.CONTROL / "quota_observations/POSTTRAIN01_launch.json"
            ),
        ),
    )
    c.publish(
        c.CONTROL / "launch_claim.json",
        dict(protocol=c.PROTOCOL, pid=own.pid, created_ticks=own.created_ticks, at=now),
    )
    flags = subprocess.CREATE_NO_WINDOW | 0x200 | 8 | 0x01000000
    observer = r.life.start("observer", flags=flags)
    r.life.wait_file(c.CONTROL / "guardian_native.json", time.time() + 120)
    roles = {
        name: c.read(c.CONTROL / (name + "_native.json"))
        for name in ("driver", "observer", "guardian")
    }
    if observer.poll() is not None or any(
        r.native.probe(r.life.identity_file(c.CONTROL / (name + "_native.json")))
        != "MATCHING_ALIVE"
        for name in roles
    ):
        raise RuntimeError("new production roles failed startup")
    c.publish(
        c.CONTROL / "launch.json",
        dict(status="STARTED", identities=roles, at=time.time(), deadline_at=c.HARD_END),
    )
    print(json.dumps(dict(status="STARTED", identities=roles)))
    return 0


def driver() -> int:
    own = r.life.own_record("driver")
    arm_native_deadline(c.WRITER_END)
    c.authority()
    inherited()
    r.life.wait_file(c.CONTROL / "observer_native.json", time.time() + 300)
    observer = c.read(c.CONTROL / "observer_native.json")
    if (
        not observer.get("holds_driver_handle")
        or r.native.probe(r.life.identity_file(c.CONTROL / "observer_native.json"))
        != "MATCHING_ALIVE"
    ):
        raise RuntimeError("held observer missing")
    c.publish(c.RUN / "controller.lock", dict(pid=own.pid, created_ticks=own.created_ticks))
    guardian = r.life.start("guardian")
    try:
        r.life.wait_file(c.CONTROL / "guardian_native.json", time.time() + 300)
        from scripts.night_recovery import Supervisor

        supervisor = Supervisor(c.CONTROL / "night_plan.json")
        code = supervisor.execute()
        if code:
            raise RuntimeError("bounded night adapter stopped; inspect immutable night events")
        r.life.state("DELIVER")
        receipt = deliver()
        if receipt["scientific_status"] != "VERIFIED":
            raise ValueError("full scientific chain incomplete")
        c.publish(c.CONTROL / "driver_result.json", dict(status="PASS", at=time.time()))
        r.life.state("DELIVERED_PENDING_EXTERNAL_EXIT")
        return 0
    except BaseException as error:
        c.publish(
            c.CONTROL / "driver_failure.json",
            dict(
                type=type(error).__name__,
                error=str(error),
                traceback=traceback.format_exc(),
                at=time.time(),
            ),
        )
        r.life.state("INCOMPLETE_PENDING_SAFE_DELIVERY", error=str(error))
        if not (c.CONTROL / "report_receipt.json").exists():
            try:
                deliver(str(error))
            except BaseException as exc:
                c.publish(
                    c.CONTROL / "failure_delivery_error.json", dict(error=str(exc), at=time.time())
                )
        return 1
    finally:
        lock = c.RUN / "controller.lock"
        if lock.exists() and c.read(lock) == dict(pid=own.pid, created_ticks=own.created_ticks):
            lock.unlink()
        c.publish(c.CONTROL / "guardian_stop.json", dict(at=time.time(), driver=own.pid))
        guardian.wait(timeout=15)
        if vars(r)["nt"]._kernel().WaitForSingleObject(r.life._process_handle(guardian), 0) != 0:
            raise RuntimeError("guardian held exit unavailable")
        c.publish(
            c.CONTROL / "guardian_external_exit.json",
            dict(
                pid=guardian.pid, held_handle_wait=0, returncode=guardian.returncode, at=time.time()
            ),
        )


def hook(role: str) -> int:
    from scripts.training_runtime_safety import publish_once

    from f55_posttrain import recovery

    r.register_own("night_" + role)
    finish = float(os.environ["NIGHT_DEADLINE"])
    arm_native_deadline(finish)
    value: dict[str, Any] = dict(
        plan_sha256=os.environ["NIGHT_PLAN_SHA256"], token=os.environ["NIGHT_TOKEN"]
    )
    if role == "restore":
        value.update(recovery.restore(finish))
    elif role == "repair":
        value.update(recovery.repair(finish))
    elif role == "validate":
        value.update(recovery.validate(finish))
    elif role == "task":
        from scripts.night_resume import consume_resume

        restored, resume = consume_resume(c.ROOT)
        stage = os.environ["NIGHT_STAGE"]
        forecast = (
            c.remaining_gate(stage, time.time())
            if stage in c.STAGES
            else dict(stage=stage, delivery_deadline=c.DELIVERY_END)
        )
        r.life.state(stage.upper(), forecast=forecast)
        try:
            try:
                recovery.support("launch").validate_output_parent(str(c.RUN))
            except (OSError, ValueError) as error:
                raise recovery.EngineeringFault("isolated launch support: " + str(error)) from error
            from f55_posttrain.science import stage as run_stage

            if stage == "report":
                from f55_posttrain.delivery import draft

                result = draft()
            else:
                result = run_stage(
                    stage,
                    min(finish, c.COMPUTE_END),
                    r.life.run_command,
                    r.command,
                    os.environ["NIGHT_TOKEN"],
                )
            value.update(status="COMPLETE", restored_from=restored, result=result)
        except recovery.EngineeringFault as error:
            value.update(failure_kind="ENGINEERING", reason=str(error), processes_stopped=True)
            publish_once(Path(os.environ["NIGHT_RECEIPT"]), value)
            return 76
    else:
        raise ValueError("unknown night role")
    publish_once(Path(os.environ["NIGHT_RECEIPT"]), value)
    return 0


def main() -> int:
    mode = sys.argv[1]
    value = c.authority()
    if value.get("rehearsal"):
        r.fixture_setup(value)
        if mode == "fixture":
            return int(r.life.launch())
        if mode == "driver":
            return int(r.life.driver())
        if mode not in {"observer", "guardian"}:
            raise ValueError("rehearsal cannot enter scientific modes")
    elif mode in {"driver", "observer", "guardian", "worker", "hook"}:
        c.require_admission()
    if mode == "launch":
        return launch()
    if mode == "freeze":
        from f55_posttrain.prepare import freeze

        r.register_own("qualified_window_preparer")
        arm_native_deadline(time.time() + 120)
        print(json.dumps(freeze(time.time() + 115)))
        return 0
    if mode == "request_quota":
        from scripts.f55_protocol import agent_configuration

        configuration = agent_configuration()
        r.register_own("new_window_quota_requester")
        arm_native_deadline(time.time() + 120)
        if c.authority_path().resolve() != (c.CONTROL / "source_manifest.json").resolve():
            raise ValueError("only the complete final authority may request production quota")
        if c.read(c.CONTROL / "local_source_receipt.json")["status"] != (
            "FROZEN_PENDING_FRESH_QUOTA_AND_ADMISSION"
        ):
            raise ValueError("local source backup/complete qualification required")
        if time.time() >= c.NETWORK_END:
            raise TimeoutError("network cutoff passed")
        path = c.CONTROL / "quota_requests/POSTTRAIN01_launch.json"
        c.publish(
            path,
            dict(
                label="POSTTRAIN01_launch",
                requested_at=time.time(),
                expires_at=min(time.time() + 900, c.NETWORK_END),
                configuration=configuration,
                control_sha256=c.sha(c.authority_path()),
            ),
        )
        print(json.dumps(dict(status="PENDING_FRESH_API", request=str(path))))
        return 0
    if mode == "driver":
        return driver()
    if mode == "observer":
        return int(r.life.observer())
    if mode == "guardian":
        return int(r.life.guardian())
    if mode == "worker":
        from f55_posttrain.science import worker

        worker(int(sys.argv[2]), sys.argv[3], float(sys.argv[4]))
        return 0
    if mode == "hook":
        return hook(sys.argv[2])
    if mode == "inherit":
        r.register_own("inheritance_verifier")
        arm_native_deadline(time.time() + 120)
        result = formal_chain(time.time() + 115)
        c.publish(c.CONTROL / "inheritance_receipt.json", result)
        print(
            json.dumps(
                dict(status=result["status"], samples=result["samples"], updates=result["updates"])
            )
        )
        return 0
    if mode == "inputs":
        from f55_posttrain.preflight import inputs

        r.register_own("physical_input_preflight")
        arm_native_deadline(time.time() + 120)
        result = inputs()
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["status"] == "INPUTS_PRESENT" else 2
    if mode == "external":
        own = r.register_own("external_postcheck_writer")
        arm_native_deadline(time.time() + 120)
        r.reap_development_locks()
        proof = r.clear({own})
        path = c.CONTROL / "external_checks" / f"{time.time_ns()}.json"
        c.publish(
            path,
            dict(
                status="ALL_OTHER_REGISTERED_EXITED_PENDING_WRITER_EXIT",
                proof=proof,
                writer=dict(pid=own.pid, created_ticks=own.created_ticks),
                requires_external_writer_exit=True,
                safe_to_sleep=False,
                at=time.time(),
            ),
        )
        print(
            json.dumps(
                dict(
                    status="PENDING_EXTERNAL_WRITER_EXIT",
                    receipt=str(path),
                    receipt_sha256=c.sha(path),
                    writer_pid=own.pid,
                    writer_ticks=str(own.created_ticks),
                    registered_count=proof["registered_count"],
                )
            )
        )
        return 0
    if mode == "check":
        r.register_own("read_only_checker")
        arm_native_deadline(time.time() + 120)
        print(
            json.dumps(
                dict(authority=c.authority(), inherited_files=len(inherited()["files"])),
                ensure_ascii=False,
            )
        )
        return 0
    raise ValueError("unknown entry mode")


if __name__ == "__main__":
    raise SystemExit(main())
