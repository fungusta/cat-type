"""Run the CI unittest matrix and expose failures as GitHub annotations."""

from __future__ import annotations

import codecs
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import io
import os
from pathlib import Path
import queue
import re
import signal
import subprocess
import sys
import threading
import time


TEST_MODULES = (
    "tests.test_ci_runner",
    "tests.test_macos_overlay_focus",
    "tests.test_behavior",
    "tests.test_settings",
    "tests.test_typing_sounds",
    "tests.test_cat_artwork",
    "tests.test_cat_animation",
    "tests.test_overlay_frames",
    "tests.test_effect_artwork",
    "tests.test_achievements",
    "tests.test_accessory_artwork",
    "tests.test_wardrobe",
    "tests.test_wardrobe_integration",
    "tests.test_unlock_codes",
    "tests.test_macos_notifications",
    "tests.test_permission_guide",
    "tests.test_macos_secure_input",
    "tests.test_cat_comparison",
    "tests.test_vector_platform_surfaces",
    "tests.test_ui_surfaces",
    "tests.test_overlay_rendering",
    "tests.test_usage_metrics",
    "tests.test_settings_window",
    "tests.test_metrics_chart",
    "tests.test_macos_ui_bridge",
    "tests.test_macos_ui_windows",
    "tests.test_ui_image_cache",
    "tests.test_window_chrome",
    "tests.test_startup_performance",
    "tests.test_platform_assets",
    "tests.test_bundled_icon_check",
    "tests.test_package_smoke",
    "tests.test_site_build",
    "tests.test_download_report",
    "tests.test_goatcounter_check",
    "tests.test_release_version_check",
    "tests.test_release_notes",
    "tests.test_prepare_release",
    "tests.test_auto_update",
    "tests.test_update_controller",
    "tests.test_platform_updater",
    "tests.test_macos_update_helper",
    "tests.test_macos_updater",
    "tests.test_windows_installer_contract",
)


# Each module runs in its own process with its own deadline. A whole-suite
# deadline let the slowest runner (macOS Intel) creep into timeouts, and one
# shared process let a leak in one module (e.g. Tk roots) crash another.
MODULE_TIMEOUT_SECONDS = 300
TRACEBACK_LEAD_SECONDS = 30
DEFAULT_WORKERS = 4
# Modules that take ~100 s on the macOS Intel runner start first, so the
# suite's wall time isn't one of them starting last.
SLOW_MODULES = (
    "tests.test_wardrobe",
    "tests.test_settings_window",
    "tests.test_accessory_artwork",
    "tests.test_effect_artwork",
)


def _escape_annotation(value: str) -> str:
    return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


@contextmanager
def _test_process(command: list[str]):
    """Own a process tree, including Windows children whose parent has exited."""
    options = dict(stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
    if os.name != "nt":
        with subprocess.Popen(command, start_new_session=True, **options) as process:
            yield process, None
        return

    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong),
            ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", BasicLimits),
            ("IoInfo", ctypes.c_ulonglong * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.SetInformationJobObject.restype = wintypes.BOOL
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.TerminateJobObject.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    resume = ctypes.WinDLL("ntdll").NtResumeProcess
    resume.argtypes = [wintypes.HANDLE]
    resume.restype = wintypes.LONG

    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        limits = ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise ctypes.WinError(ctypes.get_last_error())
        # Assignment precedes execution, so even a fast-exiting parent cannot
        # create descendants outside our job. Popen owns the process handle.
        with subprocess.Popen(command, creationflags=0x4, **options) as process:
            try:
                if not kernel.AssignProcessToJobObject(job, int(process._handle)):
                    raise ctypes.WinError(ctypes.get_last_error())
                status = resume(int(process._handle))
                if status < 0:
                    raise OSError(f"NtResumeProcess failed with NTSTATUS {status & 0xffffffff:#x}")

                def terminate_job():
                    if not kernel.TerminateJobObject(job, 124):
                        raise ctypes.WinError(ctypes.get_last_error())

                yield process, terminate_job
            finally:
                # Also handles exceptions before the suspended process resumes.
                kernel.TerminateJobObject(job, 124)
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
    finally:
        kernel.CloseHandle(job)


def _run_streaming(
    command: list[str],
    *,
    timeout: float = 480,
    echo: bool = True,
    label: str = "unittest",
) -> tuple[int, str]:
    """Tee merged output immediately and bound the child process lifetime.

    With echo off the output is only captured, so parallel runs can print
    each module's log as one block instead of interleaving them.
    """
    def show(text: str) -> None:
        if echo:
            print(text, end="", flush=True)

    timed_out = False
    with _test_process(command) as (process, terminate_job):
        def kill_tests() -> None:
            if terminate_job is not None:
                terminate_job()
            else:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

        assert process.stdout is not None
        pipe = process.stdout
        # The reader owns the handle. Popen.__exit__ must not close a pipe
        # while a Windows ReadFile is blocked on an orphaned descendant.
        process.stdout = None
        pending: queue.Queue[bytes | None] = queue.Queue()
        stop_reading = threading.Event()

        def read_output() -> None:
            try:
                while data := pipe.read(4096):
                    if stop_reading.is_set():
                        break
                    pending.put(data)
            finally:
                pipe.close()
                pending.put(None)

        # EOF can be held open by an orphaned descendant. Keep pipe reads off
        # the controlling thread so the deadline never depends on EOF.
        reader = threading.Thread(target=read_output, daemon=True)
        reader.start()
        deadline = time.monotonic() + timeout
        chunks = []
        decoder = io.IncrementalNewlineDecoder(
            codecs.getincrementaldecoder("utf-8")(errors="replace"), translate=True,
        )
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
                try:
                    data = pending.get(timeout=remaining)
                except queue.Empty:
                    raise subprocess.TimeoutExpired(command, timeout) from None
                text = decoder.decode(data or b"", final=data is None)
                if text:
                    chunks.append(text)
                    show(text)
                if data is None:
                    break
            returncode = process.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_tests()
            returncode = process.wait(timeout=5)
            # Preserve traceback bytes already queued or still in the pipe.
            # An escaped descendant must not turn this drain into another hang.
            drain_deadline = time.monotonic() + .5
            while time.monotonic() < drain_deadline:
                try:
                    data = pending.get(timeout=max(0, drain_deadline - time.monotonic()))
                except queue.Empty:
                    break
                if data is None:
                    break
                text = decoder.decode(data)
                if text:
                    chunks.append(text)
                    show(text)
            stop_reading.set()
            text = decoder.decode(b"", final=True)
            if text:
                chunks.append(text)
                show(text)
        finally:
            if process.poll() is None:
                kill_tests()
                process.wait(timeout=5)
    if timed_out:
        if echo:
            print(_timeout_annotation(label, timeout), flush=True)
        returncode = 124
    return returncode, "".join(chunks)


def _test_command(modules: list[str], *, traceback_interval: float = 60) -> list[str]:
    # Run inside the child so a blocked native/UI call still yields Python stacks.
    bootstrap = (
        "import faulthandler, runpy; "
        f"faulthandler.dump_traceback_later({traceback_interval!r}, repeat=True); "
        "runpy.run_module('unittest', run_name='__main__')"
    )
    return [sys.executable, "-u", "-X", "utf8", "-c", bootstrap, *modules, "-v"]


def _timeout_annotation(label: str, timeout: float) -> str:
    return f"::error title=Test timeout::{label} exceeded {timeout:g} seconds"


def _failure_details(output: str) -> list[str]:
    """Name each FAIL/ERROR in unittest output with its exception line."""
    failures = []
    headers = list(re.finditer(r"^(?:FAIL|ERROR): (.+)$", output, re.MULTILINE))
    for index, header in enumerate(headers):
        end = headers[index + 1].start() if index + 1 < len(headers) else len(output)
        body = output[header.end():end]
        body_lines = body.splitlines()
        detail = ""
        for line_index, line in enumerate(body_lines):
            if re.match(r"(?:AssertionError|[A-Za-z]+Error):", line.strip()):
                detail = line.strip()
                for extra in body_lines[line_index + 1:]:
                    extra = extra.strip()
                    if extra.startswith(":"):
                        detail += " " + extra[1:].strip()
                    elif extra.startswith(("- ", "+ ")):
                        continue
                    elif extra:
                        break
                break
        failures.append(header.group(1) + (f" — {detail}" if detail else ""))
    return failures


PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Source that opens windows, directly or through the app's own modules.
_GUI_SOURCE = re.compile(
    r"tkinter|\bTk\(|Toplevel|focus_|"
    r"^\s*(?:from|import)\s+(?:cat_type|achievements_view|wardrobe_view|"
    r"settings_window|window_chrome|ui_surfaces|permission_guide|update_prompt)\b",
    re.MULTILINE,
)


def _module_source(module: str) -> str | None:
    relative = Path(*module.split(".")).with_suffix(".py")
    roots = [PROJECT_ROOT, *filter(None, os.environ.get("PYTHONPATH", "").split(os.pathsep))]
    for root in roots:
        path = Path(root) / relative
        if path.is_file():
            return path.read_text(encoding="utf-8", errors="replace")
    return None


def _uses_gui(module: str) -> bool:
    """Whether a test module may open windows, so must not share the screen."""
    source = _module_source(module)
    return source is not None and bool(_GUI_SOURCE.search(source))


def _worker_count() -> int:
    configured = os.environ.get("CI_TEST_WORKERS", "").strip()
    if configured:
        return max(1, int(configured))
    return max(1, min(DEFAULT_WORKERS, os.cpu_count() or 1))


def main() -> int:
    modules = list(TEST_MODULES)
    if sys.platform.startswith("linux"):
        modules.append("tests.test_linux_update_integration")
    modules.sort(key=lambda module: module not in SLOW_MODULES)
    timeout = MODULE_TIMEOUT_SECONDS
    # Dump stacks once, shortly before the timeout: faulthandler reads other
    # threads' frames without the GIL and has crashed busy Pillow tests when
    # it fired every minute on a healthy run.
    traceback_interval = max(timeout - TRACEBACK_LEAD_SECONDS, timeout * .5)
    print_lock = threading.Lock()

    def run_module(module: str) -> tuple[str, int, float]:
        started = time.monotonic()
        returncode, output = _run_streaming(
            _test_command([module], traceback_interval=traceback_interval),
            timeout=timeout,
            echo=False,
            label=module,
        )
        elapsed = time.monotonic() - started
        if output and not output.endswith("\n"):
            output += "\n"
        with print_lock:
            if returncode == 0:
                # Passing logs fold away; failing ones stay open to read.
                print(f"::group::{module} passed in {elapsed:.0f}s", flush=True)
                print(output, end="", flush=True)
                print("::endgroup::", flush=True)
            else:
                state = "timed out" if returncode == 124 else f"failed (exit {returncode})"
                print(f"===== {module} {state} after {elapsed:.0f}s =====", flush=True)
                print(output, end="", flush=True)
                if returncode == 124:
                    print(_timeout_annotation(module, timeout), flush=True)
                failures = _failure_details(output)
                if not failures and returncode != 124:
                    failures = [f"{module}: unittest exited with code {returncode}"]
                for failure in failures:
                    print(
                        "::error title=Automated test failure::"
                        + _escape_annotation(failure),
                        flush=True,
                    )
        return module, returncode, elapsed

    # Window modules take turns in one lane: in parallel their windows steal
    # keyboard focus from each other, and Tk crashed on a shared Xvfb display.
    # Everything else shares the remaining lanes alongside them.
    gui = [module for module in modules if _uses_gui(module)]
    other = [module for module in modules if module not in gui]
    workers = _worker_count()
    print(
        f"Running {len(modules)} test modules: {len(gui)} with windows one at "
        f"a time, the rest {max(1, workers - 1)} at a time",
        flush=True,
    )
    with ThreadPoolExecutor(max_workers=1) as gui_pool, ThreadPoolExecutor(
        max_workers=max(1, workers - 1)
    ) as other_pool:
        futures = {module: gui_pool.submit(run_module, module) for module in gui}
        futures.update({module: other_pool.submit(run_module, module) for module in other})
        results = [futures[module].result() for module in modules]

    print("Slowest test modules:", flush=True)
    for module, _, elapsed in sorted(results, key=lambda result: -result[2])[:8]:
        print(f"  {elapsed:6.1f}s  {module}", flush=True)
    failed = [returncode for _, returncode, _ in results if returncode]
    return failed[0] if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
