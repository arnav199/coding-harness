"""Controlled subprocess command execution with timeout and process-tree cleanup.

IMPORTANT SECURITY NOTE:
Running arbitrary shell commands via `shell=True` is NOT an OS sandbox. A command
approved by the user runs with the current OS user's privileges. This module
enforces working-directory scoping, stdin isolation (`DEVNULL`), secret env-var
scrubbing (`LLM_API_KEY`), hard wall-clock timeouts, and child process-tree
termination, while `PermissionManager` enforces explicit human approval first.
"""

from dataclasses import dataclass
import os
import signal
import subprocess
from typing import Any, Dict, Optional

from harness.utils.errors import SecurityError, ToolError

_SCRUBBED_ENV_KEYS = ("LLM_API_KEY",)


@dataclass(frozen=True)
class CommandResult:
    """Outcome of a shell command execution."""

    exit_code: Optional[int]
    stdout: str
    stderr: str
    timed_out: bool = False


def _attach_windows_job(proc: subprocess.Popen) -> Optional[int]:  # type: ignore[type-arg]
    """Attach `proc` to an unnamed Windows Job Object so TerminateJobObject kills all descendants."""
    if os.name != "nt":
        return None
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        kernel32.CreateJobObjectW.restype = ctypes.c_void_p
        job_handle = kernel32.CreateJobObjectW(None, None)
        if not job_handle:
            return None
        proc_handle = int(proc._handle)  # type: ignore[attr-defined]
        ok = kernel32.AssignProcessToJobObject(
            ctypes.c_void_p(job_handle), ctypes.c_void_p(proc_handle)
        )
        if not ok:
            kernel32.CloseHandle(ctypes.c_void_p(job_handle))
            return None
        return int(job_handle)
    except Exception:
        return None


def _close_windows_job(job_handle: Optional[int], terminate: bool = False) -> None:
    if os.name != "nt" or not job_handle:
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        if terminate:
            kernel32.TerminateJobObject(ctypes.c_void_p(job_handle), 1)
        kernel32.CloseHandle(ctypes.c_void_p(job_handle))
    except Exception:
        pass


def _terminate_process_tree(
    proc: subprocess.Popen,  # type: ignore[type-arg]
    job_handle: Optional[int] = None,
) -> None:
    """Terminate both the shell wrapper and any child processes it spawned."""
    if os.name == "nt":
        _close_windows_job(job_handle, terminate=True)
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
        except Exception:
            pass
        try:
            proc.kill()
        except Exception:
            pass
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def build_sanitized_env(extra_env: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Copy `os.environ` for child commands while scrubbing harness API credentials."""
    child_env = {
        k: v for k, v in os.environ.items() if k not in _SCRUBBED_ENV_KEYS
    }
    if extra_env:
        child_env.update(extra_env)
    return child_env


def execute_shell_command(
    command: str,
    cwd: str,
    timeout_seconds: float,
    extra_env: Optional[Dict[str, str]] = None,
) -> CommandResult:
    """Execute `command` inside `cwd` with timeout and full process-tree cleanup."""
    if not isinstance(command, str) or not command.strip():
        raise ToolError("Command must be a non-empty string.")
    if "\x00" in command:
        raise SecurityError("Invalid command: null byte detected.")
    if not os.path.isdir(cwd):
        raise ToolError(f"Working directory does not exist: {cwd}")

    effective_timeout = max(0.1, float(timeout_seconds))
    popen_kwargs = {
        "shell": True,
        "cwd": cwd,
        "env": build_sanitized_env(extra_env),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        popen_kwargs["start_new_session"] = True

    proc = subprocess.Popen(command, **popen_kwargs)  # type: ignore[arg-type]
    job_handle = _attach_windows_job(proc)
    try:
        out_bytes, err_bytes = proc.communicate(timeout=effective_timeout)
        _close_windows_job(job_handle, terminate=False)
        return CommandResult(
            exit_code=proc.returncode,
            stdout=(out_bytes or b"").decode("utf-8", errors="replace"),
            stderr=(err_bytes or b"").decode("utf-8", errors="replace"),
            timed_out=False,
        )
    except subprocess.TimeoutExpired:
        _terminate_process_tree(proc, job_handle=job_handle)
        try:
            out_bytes, err_bytes = proc.communicate(timeout=2)
        except Exception:
            out_bytes, err_bytes = b"", b""
        finally:
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()
            try:
                proc.wait(timeout=2)
            except Exception:
                pass
        return CommandResult(
            exit_code=None,
            stdout=(out_bytes or b"").decode("utf-8", errors="replace"),
            stderr=(err_bytes or b"").decode("utf-8", errors="replace"),
            timed_out=True,
        )
