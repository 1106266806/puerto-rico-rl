"""Run one audited legacy Excel game in a disposable, separately owned Excel process.

Does not alter Trust Center settings. If VBA project access is disabled, records
the blocker and closes Excel. Never runs the evolution entry point or saves XLS.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

BRIDGE = """Option Explicit
Public Function DeploymentSmoke() As String
    Dim i As Integer
    Dim result As String
    Call Initial_Setup
    intPlayer_Count = 4
    blnDisplay_Results = False
    For i = 1 To 5
        strPlayers(i, 2) = "C"
        strPlayers(i, 1) = "External smoke"
    Next i
    Call Setup_Game
    For i = 1 To 4
        If intMoney(i) <> 3 Then Err.Raise 513, , "Initial money differs"
    Next i
    Call Play_One_Game(4)
    If Not blnGame_Over Then Err.Raise 514, , "Game did not end"
    result = CStr(intFinal_Scores(1))
    For i = 2 To 4
        result = result & "," & CStr(intFinal_Scores(i))
    Next i
    DeploymentSmoke = result
End Function
"""


def worker(root: Path) -> None:
    import win32api
    import win32com.client
    import win32con
    import win32process

    out = root / "evolver_smoke.json"
    app = book = None
    result = {
        "status": "BLOCKED",
        "scope": "upstream_excel_smoke_only",
        "training_pool_admitted": False,
    }
    start = time.monotonic()
    try:
        existing = set(win32process.EnumProcesses())
        app = win32com.client.DispatchEx("Excel.Application")
        _, excel_pid = win32process.GetWindowThreadProcessId(app.Hwnd)
        if excel_pid in existing:
            app = None  # Never quit or change an Excel process we did not create.
            raise RuntimeError("Excel did not create a separate process")
        handle = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION, False, excel_pid)
        try:
            created = str(win32process.GetProcessTimes(handle)["CreationTime"])
        finally:
            handle.Close()
        (root / "evolver_excel_pid.json").write_text(
            json.dumps({"pid": excel_pid, "created": created})
        )
        app.Visible = False
        app.DisplayAlerts = False
        app.EnableEvents = False
        # A new instance, not the user's existing Excel session. No registry edits.
        app.AutomationSecurity = 1
        book = app.Workbooks.Open(
            str(root / "sources/evolver/PuertoRicoEvolver_1.52_020205.xls"),
            UpdateLinks=0,
            ReadOnly=True,
        )
        result["excel_version"] = app.Version
        module = book.VBProject.VBComponents.Add(1)
        module.Name = "DeploymentSmokeBridge"
        module.CodeModule.AddFromString(BRIDGE)
        scores = app.Run("'" + book.Name + "'!DeploymentSmoke")
        result.update(
            status="PASS",
            players=4,
            initial_money=[3] * 4,
            scores=[int(x) for x in scores.split(",")],
        )
    except Exception as exc:
        result["error"] = str(exc)
    finally:
        if book is not None:
            book.Close(SaveChanges=False)
        if app is not None:
            app.Quit()
        result["elapsed_seconds"] = time.monotonic() - start
        out.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--worker", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.worker:
        worker(root)
        return
    pid_file = root / "evolver_excel_pid.json"
    if pid_file.exists():
        raise RuntimeError("Prior Excel PID receipt exists; inspect it before a new attempt")
    import win32api
    import win32con
    import win32process

    existing = set(win32process.EnumProcesses())
    try:
        subprocess.run([sys.executable, __file__, str(root), "--worker"], timeout=45, check=True)
    except subprocess.TimeoutExpired:
        (root / "evolver_smoke.json").write_text(
            json.dumps(
                {
                    "status": "TIMEOUT",
                    "scope": "upstream_excel_smoke_only",
                    "training_pool_admitted": False,
                    "timeout_seconds": 45,
                }
            ),
            encoding="utf-8",
        )
        raise
    finally:
        if pid_file.exists():
            receipt = json.loads(pid_file.read_text())
            pid = receipt["pid"]
            if pid not in existing and pid in win32process.EnumProcesses():
                handle = win32api.OpenProcess(
                    win32con.PROCESS_TERMINATE | win32con.PROCESS_QUERY_INFORMATION, False, pid
                )
                try:
                    created = str(win32process.GetProcessTimes(handle)["CreationTime"])
                    if created == receipt["created"]:
                        win32api.TerminateProcess(handle, 1)
                finally:
                    handle.Close()


if __name__ == "__main__":
    main()
