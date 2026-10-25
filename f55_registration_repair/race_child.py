"""Real registrar child; tracing only schedules the check/publication interleaving."""

from __future__ import annotations

import ast
import importlib
import inspect
import json
import os
import sys
import textwrap
import time
import traceback
from pathlib import Path
from typing import Any

from scripts import training_process_safety as native
from scripts.f55_deadline import arm_native_deadline
from scripts.f55_native import register
from scripts.f55_protocol import publish, sha
from scripts.training_runtime_safety import ProcessIdentity


def main() -> int:
    module_name, scope_text, slot, pid, ticks, expected_sha = sys.argv[1:]
    scope = Path(scope_text)
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("race writer identity unavailable")
    register(own, "REGFIX01/race_writer")
    arm_native_deadline(time.time() + 45)
    module: Any = importlib.import_module(module_name)
    source_path = Path(module.__file__)
    if sha(source_path) != expected_sha:
        raise RuntimeError("tested source bytes differ")
    # Only the external evidence directory is isolated; the real function is unchanged.
    module.ENGINEERING = scope
    function = module.register
    lines, first = inspect.getsourcelines(function)
    tree = ast.parse(textwrap.dedent("".join(lines)))
    line = next(
        node.lineno + first - 1
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "publish"
    )
    target = ProcessIdentity(int(pid), int(ticks))
    path = scope / "native" / f"{target.pid}_{target.created_ticks}.json"
    paused = False
    link_paused = False
    publisher = module.publish
    publisher_lines, publisher_first = inspect.getsourcelines(publisher)
    publisher_tree = ast.parse(textwrap.dedent("".join(publisher_lines)))
    link_line = next(
        node.lineno + publisher_first - 1
        for node in ast.walk(publisher_tree)
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Attribute)
        and isinstance(node.value.func.value, ast.Name)
        and node.value.func.value.id == "os"
        and node.value.func.attr == "link"
    )

    def observe(frame: Any, event: str, arg: Any) -> Any:
        nonlocal paused, link_paused
        if frame.f_code is publisher.__code__:
            if (
                event == "line"
                and frame.f_lineno == link_line
                and not link_paused
                and Path(frame.f_locals["path"]).name == path.name
            ):
                if path.exists():
                    raise RuntimeError("exclusive-link barrier was not before publication")
                link_paused = True
                publish(
                    scope / f"link_ready_{slot}.json",
                    dict(
                        writer_pid=own.pid,
                        writer_ticks=own.created_ticks,
                        link_line=link_line,
                        real_temporary_file_fsynced=True,
                    ),
                )
                finish = time.monotonic() + 25
                while not (scope / "link_release.json").is_file():
                    if time.monotonic() >= finish:
                        raise TimeoutError("real atomic-link release absent")
                    time.sleep(0.005)
            return observe
        if frame.f_code is not function.__code__:
            return None
        if event == "line" and frame.f_lineno == line and not paused:
            if path.exists():
                raise RuntimeError("barrier did not precede actual exclusive publication")
            paused = True
            publish(
                scope / f"ready_{slot}.json",
                dict(
                    pid=own.pid,
                    created_ticks=own.created_ticks,
                    line=line,
                    tested_source_sha256=expected_sha,
                    target_pid=target.pid,
                    target_ticks=target.created_ticks,
                    absent_after_check=True,
                ),
            )
            finish = time.monotonic() + 25
            while not (scope / "release.json").is_file():
                if time.monotonic() >= finish:
                    raise TimeoutError("real concurrent release absent")
                time.sleep(0.005)
        return observe

    result: dict[str, Any] = dict(
        writer_pid=own.pid,
        writer_ticks=own.created_ticks,
        target_pid=target.pid,
        target_ticks=target.created_ticks,
        tested_source_sha256=expected_sha,
    )
    try:
        sys.settrace(observe)
        function(target, "writer_" + slot)
        sys.settrace(None)
        result.update(
            status="PASS", paused_after_absence_check=paused, paused_before_real_link=link_paused
        )
        code = 0
    except BaseException as error:
        sys.settrace(None)
        frames = []
        trace = error.__traceback__
        while trace is not None:
            frame = trace.tb_frame
            if frame.f_code.co_name == "writable":
                frames.append(
                    {name: str(frame.f_locals.get(name)) for name in ("path", "resolved")}
                )
            trace = trace.tb_next
        result["path_guard_diagnostics"] = frames
        result.update(
            status="REJECTED",
            error_type=type(error).__name__,
            error=str(error),
            winerror=getattr(error, "winerror", None),
            traceback=traceback.format_exc(),
            paused_after_absence_check=paused,
            paused_before_real_link=link_paused,
        )
        code = 11
    publish(scope / f"result_{slot}.json", result)
    print(json.dumps(result, ensure_ascii=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
