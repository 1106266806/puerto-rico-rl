"""Continue the authorized window after real qualification, then deliver without reruns."""

# ruff: noqa: E402
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.native import controller_lock, register, verify_exit

from scripts import critic_launch as launch
from scripts import critic_ops as ops


def git_command(*args):
    if time.time() + 35 >= ops.cutoff("08:10"):
        raise TimeoutError("Git safe writer margin")
    try:
        row = subprocess.run(
            ["git", *args],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
    except (subprocess.TimeoutExpired, OSError) as error:
        return dict(argv=["git", *args], exit_code=-1, stdout="", stderr=str(error))
    return dict(argv=["git", *args], exit_code=row.returncode, stdout=row.stdout, stderr=row.stderr)


def delivery():
    from scripts.critic_monitor import run

    folder = ops.CONTROL / ("delivery_outer_" + str(time.time_ns()))
    result = run(
        [str(ops.PYTHON), "scripts/critic_delivery.py"],
        folder,
        ops.cutoff("08:10"),
        min(3600, ops.cutoff("08:10") - time.time()),
    )
    ops.put("delivery/report_execution.json", result)
    if result["exit_code"]:
        raise RuntimeError("postscience delivery needs engineering diagnosis")
    identity = ops.get("delivery/report_identity.json")
    name = identity["path"]
    if (
        ops.git("branch", "--show-current") != "codex/next-generation-ai"
        or ops.git("remote", "get-url", "origin")
        != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise ValueError("Git identity changed")
    if ops.git("diff", "--cached", "--name-only"):
        raise ValueError("foreign staged changes; preserve user work")
    for args in [
        ("add", "--", name),
        ("diff", "--cached", "--check"),
        ("commit", "-m", "docs: report shared and independent critic experiment"),
    ]:
        row = git_command(*args)
        if row["exit_code"]:
            raise RuntimeError("report Git failed: " + json.dumps(row))
    attempts = []
    for _ in range(2):
        row = git_command("push", "origin", "codex/next-generation-ai")
        attempts.append(row)
        if row["exit_code"] == 0:
            break
    ops.put(
        "delivery/git_status.json",
        dict(
            commit=ops.git("rev-parse", "HEAD"),
            push_attempts=attempts,
            backup_status="PUSHED" if attempts[-1]["exit_code"] == 0 else "PUSH_PENDING",
            branch=ops.git("branch", "--show-current"),
            upstream=ops.git("rev-parse", "--abbrev-ref", "@{upstream}"),
            ahead_behind=ops.git("rev-list", "--left-right", "--count", "HEAD...@{upstream}"),
        ),
    )
    ops.put(
        "control/status.json",
        dict(
            status="DELIVERY_READY_FOR_EXTERNAL_WITNESS",
            completed_updates=768,
            new_samples=1572864,
            dev_games=5408,
            promotion=False,
            report=name,
            final_writer_self_exit_not_claimed=True,
        ),
    )


def main():
    register(ops.CONTROL / "orchestrator")
    with controller_lock(ops.CONTROL / "orchestrator"):
        outers = list(ops.CONTROL.glob("qualification_outer_*"))
        if not outers:
            raise ValueError("real qualification outer not registered")
        outer = max(outers, key=lambda p: p.stat().st_ctime)
        attempt = outer.name.removeprefix("qualification_outer_")
        while time.time() < ops.cutoff("07:30"):
            ops.guard()
            finished = ops.PRIMARY / f"control/qualification_outer_results/{attempt}.json"
            if (
                finished.exists()
                and ops.get(finished.relative_to(ops.PRIMARY).as_posix())["exit_code"]
            ):
                ops.put(
                    "control/status.json",
                    dict(
                        status="QUALIFICATION_NEEDS_REPAIR",
                        outer=str(outer),
                        production_updates=0,
                        reason="real bounded qualification failed; "
                        "preserve source/state and diagnose",
                    ),
                )
                raise RuntimeError("qualification needs Sol engineering response: " + str(outer))
            if (ops.PRIMARY / "control/qualification.json").exists():
                if ops.get("control/qualification.json")["status"] != "PASS":
                    raise ValueError("qualification rejected")
                scopes = [
                    ops.CONTROL / n
                    for n in ("controller", "workers", "commands")
                    if (ops.CONTROL / n).exists()
                ]
                if verify_exit(scopes, [])["status"] == "PASS":
                    break
            time.sleep(5)
        else:
            raise TimeoutError("qualification did not finish inside original science window")
        from scripts.critic_components import NAME

        if not (ops.PRIMARY / NAME).exists():
            from scripts.critic_monitor import run

            result = run(
                [str(ops.PYTHON), "scripts/critic_components.py", "qualify"],
                ops.CONTROL / ("current_components_outer_" + str(time.time_ns())),
                ops.cutoff("07:30"),
                900,
            )
            ops.put("control/component_v2_outer.json", result)
            if result["exit_code"]:
                raise RuntimeError("current component qualification failed")
        ops.freeze()
        if not ops.authority_path("night_plan").exists():
            original_publish = launch.prepare.__globals__["publish"]

            def publish_current(path, value):
                if Path(path).name == "plan.json":
                    from experiment_ops.core import sha

                    value["commands"]["validate"] = [
                        str(ops.PYTHON),
                        "scripts/critic_components.py",
                        "validate",
                        sha(ops.BACKUP / NAME),
                    ]
                return original_publish(path, value)

            launch.prepare.__globals__["publish"] = publish_current
            launch.prepare()
        from scripts.role_window_control import actual_context

        context = actual_context()
        ops.put(
            "control/heartbeat_manual.json",
            dict(
                context=context,
                manifest_sha256=ops.authority_sha("manifest"),
                check="authorized window/model/input/state pointers read; "
                "no manual scheduled-trigger claim",
            ),
        )
        launch.run()
        if ops.get("control/status.json")["status"] == "SCIENTIFIC_COMPLETE":
            delivery()


if __name__ == "__main__":
    main()
