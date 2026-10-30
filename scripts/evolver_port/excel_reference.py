"""Owned Excel oracle with temporary, explicitly authorized AccessVBOM access.

The original XLS is read-only and never saved. The parent restores the registry
value even on worker failure/timeout and only terminates its recorded process.
"""

from __future__ import annotations

import argparse
import itertools
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from .build import digest, extract
from .compiler import Declaration, Procedure, parse_modules

TRACED = {
    "setup_game",
    "player_turn",
    "play_game",
    "play_one_game",
    "computer_phase_update",
    "strcomputer_selects_role",
    "strcomputer_positions_men",
    "strcomputer_buys_building",
    "strcomputer_selects_plantation",
    "strchoose_maximum_cash",
    "strget_best_sale",
    "intdecide_role",
    "intdecide_on_hacienda_plantation",
    "intdecide_on_plantation",
    "intdecide_on_hospice_man",
    "intdecide_building_bought",
    "intdecide_on_university_man",
    "intdecide_free_good",
    "intdecide_on_good_traded",
    "strdecide_on_shipping",
    "intdecide_on_wharf_shipping",
    "strdecide_on_goods_kept",
}
KEY = r"Software\Microsoft\Office\16.0\Excel\Security"


def instrument(source: str, procedures: list[Procedure]) -> str:
    """Insert exit observations without changing the original decision statements."""
    import re

    procs = {p.name: p for p in procedures}
    output, current = [], None
    for line in source.splitlines():
        match = re.match(r"\s*(?:Public |Private )?(?:Sub|Function) (\w+)\(", line, re.I)
        if match:
            current = procs.get(match[1].lower())
        if (
            current
            and current.name in TRACED
            and re.fullmatch(r"\s*(?:End|Exit) (Sub|Function)\s*", line, re.I)
        ):
            args = ' & "," & '.join(f"PortJson({a.name})" for a in current.args) or '""'
            result = '"null"' if current.kind == "sub" else f"PortJson({current.name})"
            output.append(f'Call PortRecord("{current.name}", {args}, {result})')
        # Preserve comments/strings; only the Rnd token becomes a recorded original draw.
        parts = re.split(r'("(?:[^"]|"")*"|\'.*)', line)
        output.append(
            "".join(
                re.sub(r"\bRnd\b", "PortRnd()", part, flags=re.I) if i % 2 == 0 else part
                for i, part in enumerate(parts)
            )
        )
    return "\n".join(output)


def bridge(globals_: list[Declaration]) -> str:
    entries = []
    for d in sorted(globals_, key=lambda d: d.name):
        if d.name in ("intpossible_results", "lngplantation_colours", "strdna", "intdna_scores"):
            continue
        if d.bounds:
            for indices in itertools.product(*(range(a, b + 1) for a, b in d.bounds)):
                entries.append(d.name + "(" + ",".join(map(str, indices)) + ")")
        else:
            entries.append(d.name)
    assignments = "\n".join(f"values({i}) = PortJson({entry})" for i, entry in enumerate(entries))
    return (
        """Option Explicit
Public PortTrace As String
Public PortTape As String
Public Function PortJson(ByVal value As Variant) As String
    If VarType(value) = vbString Then
        value = Replace(value, Chr(92), Chr(92) & Chr(92))
        value = Replace(value, Chr(34), Chr(92) & Chr(34))
        value = Replace(value, Chr(13), Chr(92) & "r")
        value = Replace(value, Chr(10), Chr(92) & "n")
        value = Replace(value, Chr(9), Chr(92) & "t")
        PortJson = Chr(34) & value & Chr(34)
    ElseIf VarType(value) = vbBoolean Then
        If value Then
            PortJson = "true"
        Else
            PortJson = "false"
        End If
    ElseIf IsEmpty(value) Then
        PortJson = "0"
    Else
        PortJson = CStr(value)
    End If
End Function
Public Function PortRnd() As Single
    PortRnd = Rnd
    If Len(PortTape) > 0 Then PortTape = PortTape & ","
    PortTape = PortTape & Replace(Format$(CDbl(PortRnd), "0.00000000000000000"), ",", ".")
End Function
Public Function PortSnapshot() As String
    Dim values(0 To """
        + str(len(entries) - 1)
        + """) As String
"""
        + assignments
        + """
    PortSnapshot = "[" & Join(values, ",") & "]"
End Function
Public Sub PortRecord(ByVal name As String, ByVal args As String, ByVal result As String)
    If Len(PortTrace) > 0 Then PortTrace = PortTrace & ","
    PortTrace = PortTrace & "{" & Chr(34) & "name" & Chr(34) & ":" & PortJson(name) & "," & _
        Chr(34) & "args" & Chr(34) & ":[" & args & "]," & _
        Chr(34) & "result" & Chr(34) & ":" & result & "," & _
        Chr(34) & "state" & Chr(34) & ":" & PortSnapshot() & "}"
End Sub
Public Function PortRun(ByVal seed As Long) As String
    Dim i As Integer
    Dim dummy As Single
    PortTrace = ""
    PortTape = ""
    dummy = Rnd(-seed - 1)
    Call Initial_Setup
    intPlayer_Count = 4
    blnDisplay_Results = False
    For i = 1 To 5
        strPlayers(i, 1) = "External port"
        strPlayers(i, 2) = "C"
    Next i
    Call Play_One_Game(4)
    PortRun = "{" & Chr(34) & "trace" & Chr(34) & ":[" & PortTrace & "]," & _
        Chr(34) & "tape" & Chr(34) & ":[" & PortTape & "]}"
End Function
"""
    )


def worker(workbook: Path, output: Path, seeds: list[int]) -> None:
    import winreg

    import win32api  # type: ignore[import-untyped]
    import win32com.client  # type: ignore[import-untyped]
    import win32con  # type: ignore[import-untyped]
    import win32process  # type: ignore[import-untyped]

    app = book = None
    try:
        before = set(win32process.EnumProcesses())
        app = win32com.client.DispatchEx("Excel.Application")
        _, pid = win32process.GetWindowThreadProcessId(app.Hwnd)
        if pid in before:
            app = None
            raise RuntimeError("Excel process was not newly created")
        handle = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION, False, pid)
        try:
            created = str(win32process.GetProcessTimes(handle)["CreationTime"])
        finally:
            handle.Close()
        (output / "excel_pid.json").write_text(json.dumps({"pid": pid, "created": created}))
        app.Visible, app.DisplayAlerts, app.EnableEvents = False, False, False
        app.AutomationSecurity = 1
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            print("ACCESS_AFTER_EXCEL_START", winreg.QueryValueEx(key, "AccessVBOM"), flush=True)
        sources, _ = extract(workbook)
        globals_, procedures = parse_modules(sources)
        for seed in seeds:
            book = app.Workbooks.Open(str(workbook), UpdateLinks=0, ReadOnly=True)
            for module, source in sources.items():
                component = book.VBProject.VBComponents(module.removesuffix(".bas"))
                code = instrument(source, [p for p in procedures if p.module == module])
                code = "\n".join(
                    line for line in code.splitlines() if not line.startswith("Attribute ")
                )
                component.CodeModule.DeleteLines(1, component.CodeModule.CountOfLines)
                component.CodeModule.AddFromString(code)
            component = book.VBProject.VBComponents.Add(1)
            component.Name = "PythonPortReference"
            component.CodeModule.AddFromString(bridge(globals_))
            result = json.loads(app.Run("'" + book.Name + "'!PortRun", seed))
            result.update(seed=seed, workbook_sha256=digest(workbook), excel_version=app.Version)
            (output / f"reference_{seed}.json").write_text(json.dumps(result), encoding="utf-8")
            print(
                json.dumps(
                    {"seed": seed, "events": len(result["trace"]), "draws": len(result["tape"])}
                ),
                flush=True,
            )
            book.Close(SaveChanges=False)
            book = None
    finally:
        if book is not None:
            book.Close(SaveChanges=False)
        if app is not None:
            app.Quit()


def restore_access(receipt: dict[str, Any]) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        if receipt["existed"]:
            winreg.SetValueEx(key, "AccessVBOM", 0, receipt["type"], receipt["value"])
        else:
            try:
                winreg.DeleteValue(key, "AccessVBOM")
            except FileNotFoundError:
                pass


def run(workbook: Path, output: Path, seeds: list[int]) -> None:
    import winreg

    import win32api
    import win32con
    import win32process

    output.mkdir(parents=True, exist_ok=False)
    # Do not alter the security setting while the user's Excel session is open.
    check = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "@(Get-Process EXCEL -ErrorAction SilentlyContinue).Count",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    if int(check.stdout.strip()) != 0:
        raise RuntimeError("Close existing Excel sessions before this temporary access window")
    old = {"existed": False, "key": KEY, "restored": False}
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        try:
            old["value"], old["type"] = winreg.QueryValueEx(key, "AccessVBOM")
            old["existed"] = True
        except FileNotFoundError:
            pass
        (output / "access_receipt.json").write_text(json.dumps(old, indent=2))
        initial_hash = digest(workbook)
        try:
            winreg.SetValueEx(key, "AccessVBOM", 0, winreg.REG_DWORD, 1)
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scripts.evolver_port.excel_reference",
                    str(workbook),
                    str(output),
                    "--worker",
                    "--seeds",
                    *map(str, seeds),
                ],
                timeout=max(90, 45 * len(seeds)),
                check=True,
            )
        finally:
            # Restore security before process cleanup, including after any COM failure.
            restore_access(old)
            try:
                current, typ = winreg.QueryValueEx(key, "AccessVBOM")
                old["restored"] = old["existed"] and (current, typ) == (old["value"], old["type"])
            except FileNotFoundError:
                old["restored"] = not old["existed"]
            old["workbook_unchanged"] = initial_hash == digest(workbook)
            (output / "access_receipt.json").write_text(json.dumps(old, indent=2))
            pid_file = output / "excel_pid.json"
            if pid_file.exists():
                info = json.loads(pid_file.read_text())
                if info["pid"] in win32process.EnumProcesses():
                    handle = win32api.OpenProcess(
                        win32con.PROCESS_QUERY_INFORMATION | win32con.PROCESS_TERMINATE,
                        False,
                        info["pid"],
                    )
                    try:
                        if (
                            str(win32process.GetProcessTimes(handle)["CreationTime"])
                            == info["created"]
                        ):
                            win32api.TerminateProcess(handle, 1)
                    finally:
                        handle.Close()
            if not old["restored"] or not old["workbook_unchanged"]:
                raise RuntimeError("Restoration or workbook identity check failed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seeds", nargs="+", type=int, default=[0])
    parser.add_argument("--worker", action="store_true")
    args = parser.parse_args()
    (worker if args.worker else run)(args.workbook.resolve(), args.output.resolve(), args.seeds)


if __name__ == "__main__":
    main()
