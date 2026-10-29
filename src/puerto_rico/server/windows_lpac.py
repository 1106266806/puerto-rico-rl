"""Native Windows LPAC launcher; no ordinary-process fallback.

Only inherited standard-stream handles cross the boundary. The child is suspended
until its token and job limits have been verified. No network capability is granted.
"""

from __future__ import annotations

import ctypes as c
import json
import os
import queue
import subprocess
import threading
import time
from ctypes import wintypes as w
from pathlib import Path
from typing import Any


class IsolationUnavailable(RuntimeError):
    """The required OS boundary could not be established or verified."""


class SECURITY_ATTRIBUTES(c.Structure):
    _fields_ = [
        ("nLength", w.DWORD),
        ("lpSecurityDescriptor", c.c_void_p),
        ("bInheritHandle", w.BOOL),
    ]


class SID_AND_ATTRIBUTES(c.Structure):
    _fields_ = [("Sid", c.c_void_p), ("Attributes", w.DWORD)]


class TOKEN_GROUPS(c.Structure):
    _fields_ = [("GroupCount", w.DWORD), ("Groups", SID_AND_ATTRIBUTES * 1)]


def _registry_capability() -> tuple[Any, list[Any]]:
    # This is required by the Python/CRT loader in an LPAC (zero capabilities fails
    # with STATUS_ACCESS_DENIED). No file or network capability is granted.
    base = c.WinDLL("kernelbase", use_last_error=True)
    derive = base.DeriveCapabilitySidsFromName
    derive.argtypes = [
        w.LPCWSTR,
        c.POINTER(c.POINTER(c.c_void_p)),
        c.POINTER(w.DWORD),
        c.POINTER(c.POINTER(c.c_void_p)),
        c.POINTER(w.DWORD),
    ]
    derive.restype = w.BOOL
    groups, capabilities = c.POINTER(c.c_void_p)(), c.POINTER(c.c_void_p)()
    group_count, capability_count = w.DWORD(), w.DWORD()
    _check(
        derive(
            "registryRead",
            c.byref(groups),
            c.byref(group_count),
            c.byref(capabilities),
            c.byref(capability_count),
        ),
        "derive registry capability",
    )
    allocated = [groups[index] for index in range(group_count.value)]
    allocated += [capabilities[index] for index in range(capability_count.value)]
    allocated += [c.cast(groups, c.c_void_p), c.cast(capabilities, c.c_void_p)]
    if capability_count.value != 1:
        raise IsolationUnavailable("unexpected registry capability count")
    return (SID_AND_ATTRIBUTES * 1)(SID_AND_ATTRIBUTES(capabilities[0], 4)), allocated


class SECURITY_CAPABILITIES(c.Structure):
    _fields_ = [
        ("AppContainerSid", c.c_void_p),
        ("Capabilities", c.c_void_p),
        ("CapabilityCount", w.DWORD),
        ("Reserved", w.DWORD),
    ]


class UNICODE_STRING(c.Structure):
    _fields_ = [("Length", w.WORD), ("MaximumLength", w.WORD), ("Buffer", c.c_void_p)]


class TOKEN_SECURITY_ATTRIBUTE(c.Structure):
    _fields_ = [
        ("Name", UNICODE_STRING),
        ("ValueType", w.WORD),
        ("Reserved", w.WORD),
        ("Flags", w.DWORD),
        ("ValueCount", w.DWORD),
        ("Values", c.c_void_p),
    ]


class TOKEN_SECURITY_ATTRIBUTES(c.Structure):
    _fields_ = [
        ("Version", w.WORD),
        ("Reserved", w.WORD),
        ("AttributeCount", w.DWORD),
        ("Attributes", c.POINTER(TOKEN_SECURITY_ATTRIBUTE)),
    ]


def _lpac_attribute(data: Any) -> bool:
    """Read the kernel's LPAC marker where TokenIsLessPrivilegedAppContainer is unavailable."""
    info = c.cast(data, c.POINTER(TOKEN_SECURITY_ATTRIBUTES)).contents
    if info.Version != 1 or info.AttributeCount > 128:
        return False
    for index in range(info.AttributeCount):
        item = info.Attributes[index]
        name = c.wstring_at(item.Name.Buffer, item.Name.Length // 2)
        if name == "WIN://NOALLAPPPKG":
            return (
                item.ValueType in (2, 6)
                and item.ValueCount == 1
                and bool(item.Values)
                and c.cast(item.Values, c.POINTER(c.c_uint64))[0] == 1
            )
    return False


class STARTUPINFO(c.Structure):
    _fields_ = [
        ("cb", w.DWORD),
        ("lpReserved", w.LPWSTR),
        ("lpDesktop", w.LPWSTR),
        ("lpTitle", w.LPWSTR),
        ("dwX", w.DWORD),
        ("dwY", w.DWORD),
        ("dwXSize", w.DWORD),
        ("dwYSize", w.DWORD),
        ("dwXCountChars", w.DWORD),
        ("dwYCountChars", w.DWORD),
        ("dwFillAttribute", w.DWORD),
        ("dwFlags", w.DWORD),
        ("wShowWindow", w.WORD),
        ("cbReserved2", w.WORD),
        ("lpReserved2", c.c_void_p),
        ("hStdInput", w.HANDLE),
        ("hStdOutput", w.HANDLE),
        ("hStdError", w.HANDLE),
    ]


class STARTUPINFOEX(c.Structure):
    _fields_ = [("StartupInfo", STARTUPINFO), ("lpAttributeList", c.c_void_p)]


class PROCESS_INFORMATION(c.Structure):
    _fields_ = [
        ("hProcess", w.HANDLE),
        ("hThread", w.HANDLE),
        ("dwProcessId", w.DWORD),
        ("dwThreadId", w.DWORD),
    ]


class BASIC_LIMIT(c.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", c.c_int64),
        ("PerJobUserTimeLimit", c.c_int64),
        ("LimitFlags", w.DWORD),
        ("MinimumWorkingSetSize", c.c_size_t),
        ("MaximumWorkingSetSize", c.c_size_t),
        ("ActiveProcessLimit", w.DWORD),
        ("Affinity", c.c_size_t),
        ("PriorityClass", w.DWORD),
        ("SchedulingClass", w.DWORD),
    ]


class IO_COUNTERS(c.Structure):
    _fields_ = [
        (name, c.c_uint64)
        for name in (
            "ReadOperationCount",
            "WriteOperationCount",
            "OtherOperationCount",
            "ReadTransferCount",
            "WriteTransferCount",
            "OtherTransferCount",
        )
    ]


class EXTENDED_LIMIT(c.Structure):
    _fields_ = [
        ("BasicLimitInformation", BASIC_LIMIT),
        ("IoInfo", IO_COUNTERS),
        ("ProcessMemoryLimit", c.c_size_t),
        ("JobMemoryLimit", c.c_size_t),
        ("PeakProcessMemoryUsed", c.c_size_t),
        ("PeakJobMemoryUsed", c.c_size_t),
    ]


def _api() -> tuple[Any, Any, Any]:
    if os.name != "nt":
        raise IsolationUnavailable("Windows LPAC is required")
    kernel = c.WinDLL("kernel32", use_last_error=True)
    advapi = c.WinDLL("advapi32", use_last_error=True)
    userenv = c.WinDLL("userenv", use_last_error=True)
    signatures = {
        "CloseHandle": ([w.HANDLE], w.BOOL),
        "CreatePipe": (
            [c.POINTER(w.HANDLE), c.POINTER(w.HANDLE), c.POINTER(SECURITY_ATTRIBUTES), w.DWORD],
            w.BOOL,
        ),
        "SetHandleInformation": ([w.HANDLE, w.DWORD, w.DWORD], w.BOOL),
        "InitializeProcThreadAttributeList": (
            [c.c_void_p, w.DWORD, w.DWORD, c.POINTER(c.c_size_t)],
            w.BOOL,
        ),
        "UpdateProcThreadAttribute": (
            [c.c_void_p, w.DWORD, c.c_size_t, c.c_void_p, c.c_size_t, c.c_void_p, c.c_void_p],
            w.BOOL,
        ),
        "DeleteProcThreadAttributeList": ([c.c_void_p], None),
        "CreateProcessW": (
            [
                w.LPCWSTR,
                w.LPWSTR,
                c.c_void_p,
                c.c_void_p,
                w.BOOL,
                w.DWORD,
                c.c_void_p,
                w.LPCWSTR,
                c.c_void_p,
                c.POINTER(PROCESS_INFORMATION),
            ],
            w.BOOL,
        ),
        "CreateJobObjectW": ([c.c_void_p, w.LPCWSTR], w.HANDLE),
        "SetInformationJobObject": ([w.HANDLE, c.c_int, c.c_void_p, w.DWORD], w.BOOL),
        "AssignProcessToJobObject": ([w.HANDLE, w.HANDLE], w.BOOL),
        "ResumeThread": ([w.HANDLE], w.DWORD),
        "TerminateProcess": ([w.HANDLE, w.UINT], w.BOOL),
        "WaitForSingleObject": ([w.HANDLE, w.DWORD], w.DWORD),
        "GetCurrentProcess": ([], w.HANDLE),
        "GetExitCodeProcess": ([w.HANDLE, c.POINTER(w.DWORD)], w.BOOL),
        "GetProcessAffinityMask": (
            [w.HANDLE, c.POINTER(c.c_size_t), c.POINTER(c.c_size_t)],
            w.BOOL,
        ),
        "LocalFree": ([c.c_void_p], c.c_void_p),
    }
    for name, (args, result) in signatures.items():
        function = getattr(kernel, name)
        function.argtypes, function.restype = args, result
    advapi.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, c.POINTER(w.HANDLE)]
    advapi.OpenProcessToken.restype = w.BOOL
    advapi.GetTokenInformation.argtypes = [
        w.HANDLE,
        c.c_int,
        c.c_void_p,
        w.DWORD,
        c.POINTER(w.DWORD),
    ]
    advapi.GetTokenInformation.restype = w.BOOL
    advapi.EqualSid.argtypes = [c.c_void_p, c.c_void_p]
    advapi.EqualSid.restype = w.BOOL
    advapi.FreeSid.argtypes = [c.c_void_p]
    advapi.FreeSid.restype = c.c_void_p
    advapi.ConvertSidToStringSidW.argtypes = [c.c_void_p, c.POINTER(w.LPWSTR)]
    advapi.ConvertSidToStringSidW.restype = w.BOOL
    userenv.DeriveAppContainerSidFromAppContainerName.argtypes = [w.LPCWSTR, c.POINTER(c.c_void_p)]
    userenv.DeriveAppContainerSidFromAppContainerName.restype = c.c_long
    userenv.CreateAppContainerProfile.argtypes = [
        w.LPCWSTR,
        w.LPCWSTR,
        w.LPCWSTR,
        c.c_void_p,
        w.DWORD,
        c.POINTER(c.c_void_p),
    ]
    userenv.CreateAppContainerProfile.restype = c.c_long
    return kernel, advapi, userenv


def _check(ok: Any, operation: str) -> None:
    if not ok:
        raise IsolationUnavailable(f"{operation}: Windows error {c.get_last_error()}")


def container_sid(name: str, *, create: bool = False) -> str:
    """Derive a dedicated SID; profile creation is explicit provisioning only."""
    kernel, advapi, userenv = _api()
    sid = c.c_void_p()
    if create:
        result = userenv.CreateAppContainerProfile(
            name, name, "Local CPU inference", None, 0, c.byref(sid)
        )
        if result not in (0, -2147024713):  # HRESULT_FROM_WIN32(ERROR_ALREADY_EXISTS)
            raise IsolationUnavailable(f"CreateAppContainerProfile HRESULT {result:#x}")
    if not sid.value:
        result = userenv.DeriveAppContainerSidFromAppContainerName(name, c.byref(sid))
        if result:
            raise IsolationUnavailable(f"DeriveAppContainerSid HRESULT {result:#x}")
    text = w.LPWSTR()
    try:
        _check(advapi.ConvertSidToStringSidW(sid, c.byref(text)), "SID conversion")
        return str(text.value)
    finally:
        if text:
            kernel.LocalFree(c.cast(text, c.c_void_p))
        advapi.FreeSid(sid)


class LpacProcess:
    """One bounded JSON-lines worker in a verified, registry-read-only LPAC token."""

    def __init__(self, package: Path, profile: str, *, mode: str = "infer") -> None:
        import msvcrt

        if mode not in {"infer", "probe"}:
            raise ValueError("invalid worker mode")
        self.kernel, advapi, userenv = _api()
        k = self.kernel
        self.process: Any = None
        self.job: Any = None
        self.stdin: Any = None
        self.stdout: Any = None
        self.stderr: Any = None
        self.output: queue.Queue[Any] = queue.Queue(maxsize=8)
        self.errors: list[str] = []
        self.lock = threading.Lock()
        package = package.resolve(strict=True)
        executable = package / "runtime" / "python.exe"
        worker = package / "worker.py"
        if not executable.is_file() or not worker.is_file():
            raise IsolationUnavailable("isolated runtime or worker is missing")
        sid = c.c_void_p()
        if userenv.DeriveAppContainerSidFromAppContainerName(profile, c.byref(sid)):
            raise IsolationUnavailable("cannot derive LPAC SID")
        handles: list[Any] = []
        attribute_buffer: Any = None
        initialized = False
        capability_allocations: list[Any] = []
        pi = PROCESS_INFORMATION()
        try:
            sa = SECURITY_ATTRIBUTES(c.sizeof(SECURITY_ATTRIBUTES), None, True)

            def pipe() -> tuple[Any, Any]:
                read, write = w.HANDLE(), w.HANDLE()
                _check(k.CreatePipe(c.byref(read), c.byref(write), c.byref(sa), 0), "pipe")
                handles.extend([read.value, write.value])
                return read.value, write.value

            child_in, parent_in = pipe()
            parent_out, child_out = pipe()
            parent_err, child_err = pipe()
            for handle in (parent_in, parent_out, parent_err):
                _check(k.SetHandleInformation(handle, 1, 0), "disable handle inheritance")
            size = c.c_size_t()
            k.InitializeProcThreadAttributeList(None, 4, 0, c.byref(size))
            attribute_buffer = c.create_string_buffer(size.value)
            _check(
                k.InitializeProcThreadAttributeList(attribute_buffer, 4, 0, c.byref(size)),
                "attribute list",
            )
            initialized = True
            capabilities, capability_allocations = _registry_capability()
            security = SECURITY_CAPABILITIES(sid, c.cast(capabilities, c.c_void_p), 1, 0)
            lpac = w.DWORD(1)
            child_policy = w.DWORD(1)  # PROCESS_CREATION_CHILD_PROCESS_RESTRICTED
            inherited = (w.HANDLE * 3)(child_in, child_out, child_err)
            for attribute, value in (
                (0x20009, security),
                (0x2000F, lpac),
                (0x20002, inherited),
                (0x2000E, child_policy),
            ):
                _check(
                    k.UpdateProcThreadAttribute(
                        attribute_buffer, 0, attribute, c.byref(value), c.sizeof(value), None, None
                    ),
                    "process restriction",
                )
            startup = STARTUPINFOEX()
            startup.StartupInfo.cb = c.sizeof(startup)
            startup.StartupInfo.dwFlags = 0x100  # STARTF_USESTDHANDLES
            startup.StartupInfo.hStdInput = child_in
            startup.StartupInfo.hStdOutput = child_out
            startup.StartupInfo.hStdError = child_err
            startup.lpAttributeList = c.cast(attribute_buffer, c.c_void_p)
            env = {
                "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
                "PATH": str(executable.parent),
                "TEMP": str(package / "tmp"),
                "TMP": str(package / "tmp"),
                "HOME": str(package / "tmp"),
                "USERPROFILE": str(package / "tmp"),
                "LOCALAPPDATA": str(package / "tmp"),
                "OMP_NUM_THREADS": "1",
                "MKL_NUM_THREADS": "1",
                "OPENBLAS_NUM_THREADS": "1",
                "NUMEXPR_NUM_THREADS": "1",
                "CUDA_VISIBLE_DEVICES": "",
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            environment = c.create_unicode_buffer(
                "\0".join(f"{key}={value}" for key, value in sorted(env.items())) + "\0\0"
            )
            command = c.create_unicode_buffer(
                subprocess.list2cmdline([str(executable), "-I", "-S", "-B", str(worker), mode])
            )
            _check(
                k.CreateProcessW(
                    str(executable),
                    command,
                    None,
                    None,
                    True,
                    0x80000 | 0x400 | 0x4 | 0x8 | 0x4000,
                    environment,
                    str(package / "tmp"),
                    c.byref(startup),
                    c.byref(pi),
                ),
                "CreateProcess LPAC",
            )
            self.process = pi.hProcess
            token = w.HANDLE()
            _check(advapi.OpenProcessToken(self.process, 8, c.byref(token)), "read child token")
            try:

                def token_info(kind: int) -> Any:
                    needed = w.DWORD()
                    advapi.GetTokenInformation(token, kind, None, 0, c.byref(needed))
                    data = c.create_string_buffer(needed.value)
                    _check(
                        advapi.GetTokenInformation(token, kind, data, needed, c.byref(needed)),
                        "verify child token",
                    )
                    return data

                if c.cast(token_info(29), c.POINTER(w.DWORD))[0] != 1:
                    raise IsolationUnavailable("child is not AppContainer")
                # Some Windows builds expose the LPAC marker only via token attributes.
                if not _lpac_attribute(token_info(39)):
                    raise IsolationUnavailable("child lacks the kernel LPAC marker")
                capability_info = token_info(30)
                token_capabilities = c.cast(capability_info, c.POINTER(TOKEN_GROUPS)).contents
                if token_capabilities.GroupCount != 1 or not advapi.EqualSid(
                    token_capabilities.Groups[0].Sid, capabilities[0].Sid
                ):
                    raise IsolationUnavailable("child has unexpected capabilities")
                info = token_info(31)
                actual_sid = c.cast(info, c.POINTER(c.c_void_p))[0]
                if not advapi.EqualSid(actual_sid, sid):
                    raise IsolationUnavailable("child AppContainer SID mismatch")
            finally:
                k.CloseHandle(token)
            self.job = k.CreateJobObjectW(None, None)
            _check(self.job, "create job")
            affinity, system_affinity = c.c_size_t(), c.c_size_t()
            _check(
                k.GetProcessAffinityMask(
                    k.GetCurrentProcess(), c.byref(affinity), c.byref(system_affinity)
                ),
                "CPU affinity",
            )
            limits = EXTENDED_LIMIT()
            limits.BasicLimitInformation.LimitFlags = 0x2000 | 0x8 | 0x10
            limits.BasicLimitInformation.ActiveProcessLimit = 1
            limits.BasicLimitInformation.Affinity = affinity.value & -affinity.value
            _check(
                k.SetInformationJobObject(self.job, 9, c.byref(limits), c.sizeof(limits)),
                "job limits",
            )
            _check(k.AssignProcessToJobObject(self.job, self.process), "assign job")
            for handle in (child_in, child_out, child_err):
                k.CloseHandle(handle)
                handles.remove(handle)
            self.stdin = os.fdopen(
                msvcrt.open_osfhandle(parent_in, os.O_WRONLY | os.O_BINARY), "wb", 0
            )
            handles.remove(parent_in)
            self.stdout = os.fdopen(
                msvcrt.open_osfhandle(parent_out, os.O_RDONLY | os.O_BINARY), "rb", 0
            )
            handles.remove(parent_out)
            self.stderr = os.fdopen(
                msvcrt.open_osfhandle(parent_err, os.O_RDONLY | os.O_BINARY), "rb", 0
            )
            handles.remove(parent_err)
            if k.ResumeThread(pi.hThread) == 0xFFFFFFFF:
                raise IsolationUnavailable("cannot resume verified LPAC worker")
            self.token_verified = True
            threading.Thread(target=self._read, daemon=True).start()
            threading.Thread(target=self._read_errors, daemon=True).start()
        except BaseException:
            self.close()
            raise
        finally:
            if pi.hThread:
                k.CloseHandle(pi.hThread)
            for handle in handles:
                k.CloseHandle(handle)
            if initialized:
                k.DeleteProcThreadAttributeList(attribute_buffer)
            advapi.FreeSid(sid)
            for allocation in capability_allocations:
                k.LocalFree(allocation)

    def _read(self) -> None:
        try:
            while True:
                line = self.stdout.readline(1_048_577)
                if not line or len(line) > 1_048_576:
                    raise IsolationUnavailable("worker exited or exceeded message limit")
                self.output.put(json.loads(line))
        except BaseException as exc:
            self.output.put(exc)

    def _read_errors(self) -> None:
        try:
            while True:
                line = self.stderr.readline(4096)
                if not line:
                    break
                if len(self.errors) < 64:
                    self.errors.append(line.decode("utf-8", errors="replace"))
        except (OSError, ValueError):
            pass

    def receive(self, timeout: float = 60) -> dict[str, Any]:
        try:
            response = self.output.get(timeout=timeout)
        except queue.Empty as exc:
            self.close()
            raise IsolationUnavailable("LPAC worker timed out") from exc
        if isinstance(response, BaseException):
            code = w.DWORD()
            if self.process:
                self.kernel.WaitForSingleObject(self.process, 1000)
                self.kernel.GetExitCodeProcess(self.process, c.byref(code))
            self.close()
            raise IsolationUnavailable(
                f"LPAC worker failed (exit {code.value:#x}): {''.join(self.errors)}"
            ) from response
        if type(response) is not dict or "error" in response:
            self.close()
            raise IsolationUnavailable(f"LPAC worker rejected request: {response}")
        return response

    def request(self, payload: dict[str, Any], timeout: float = 60) -> dict[str, Any]:
        encoded = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode() + b"\n"
        if len(encoded) > 1_048_576:
            raise ValueError("inference request too large")
        with self.lock:
            if self.process is None:
                raise IsolationUnavailable("LPAC worker is closed")
            completed = threading.Event()
            write_errors: list[BaseException] = []

            def write_request() -> None:
                try:
                    self.stdin.write(encoded)
                except (OSError, ValueError) as exc:
                    write_errors.append(exc)
                finally:
                    completed.set()

            deadline = time.monotonic() + timeout
            threading.Thread(target=write_request, daemon=True).start()
            if not completed.wait(timeout):
                self.close()
                raise IsolationUnavailable("LPAC IPC write timed out")
            if write_errors:
                self.close()
                raise IsolationUnavailable("LPAC IPC failed") from write_errors[0]
            return self.receive(max(0.0, deadline - time.monotonic()))

    def close(self) -> None:
        """Terminate this dedicated job only, then release inherited pipe handles."""
        if self.job:
            self.kernel.CloseHandle(self.job)
            self.job = None
        if self.process:
            self.kernel.TerminateProcess(self.process, 1)
            self.kernel.WaitForSingleObject(self.process, 5000)
            self.kernel.CloseHandle(self.process)
            self.process = None
        for stream in (self.stdin, self.stdout, self.stderr):
            if stream:
                try:
                    stream.close()
                except OSError:
                    pass
