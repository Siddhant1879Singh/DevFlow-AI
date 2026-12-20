from __future__ import annotations

import shutil
import subprocess
import sys
import time
import re
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings
from app.security.policy import SecurityPolicyError, validate_command


@dataclass
class SandboxResult:
    command: str
    sandbox_mode: str  # "docker" | "restricted_local"
    exit_code: int
    passed: bool
    tests_passed: int
    tests_failed: int
    tests_skipped: int
    stdout: str
    stderr: str
    duration_ms: int
    failure_category: str | None = None


def _parse_test_counts(output: str) -> tuple[int, int, int]:
    passed = failed = skipped = 0
    # pytest summary line: e.g. "2 passed, 1 failed, 1 skipped"
    m_pass = re.search(r"(\d+)\s+passed", output)
    m_fail = re.search(r"(\d+)\s+failed", output)
    m_err = re.search(r"(\d+)\s+error", output)
    m_skip = re.search(r"(\d+)\s+skipped", output)
    if m_pass:
        passed = int(m_pass.group(1))
    if m_fail:
        failed = int(m_fail.group(1))
    if m_err:
        failed += int(m_err.group(1))
    if m_skip:
        skipped = int(m_skip.group(1))
    return passed, failed, skipped


def _classify_failure(exit_code: int, output: str) -> str | None:
    if exit_code == 0:
        return None
    low = output.lower()
    if "timed out" in low or exit_code == 124:
        return "timeout"
    if "syntaxerror" in low or "indentationerror" in low:
        return "syntax_error"
    if "modulenotfounderror" in low or "importerror" in low:
        return "import_error"
    if "typeerror" in low:
        return "type_error"
    if "assertionerror" in low or "failed" in low:
        return "assertion_failure"
    if "permission denied" in low or "command not found" in low:
        return "environment_error"
    return "runtime_error"


class SandboxRunner:
    """Executes validated commands in an isolated Docker container or restricted local fallback."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def _docker_available(self) -> bool:
        if self.settings.sandbox_mode == "restricted_local":
            return False
        if not shutil.which("docker"):
            return False
        try:
            proc = subprocess.run(
                ["docker", "info"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return proc.returncode == 0
        except Exception:
            return False

    def run_command(self, workspace_path: Path, command: str, timeout_seconds: int | None = None) -> SandboxResult:
        argv = validate_command(command)
        timeout = timeout_seconds or self.settings.sandbox_timeout_seconds
        ws = Path(workspace_path).resolve()

        if self._docker_available():
            return self._run_docker(ws, argv, command, timeout)
        if self.settings.sandbox_mode == "docker":
            raise RuntimeError("Docker sandbox is required by configuration but Docker daemon is unavailable.")
        return self._run_restricted_local(ws, argv, command, timeout)

    def _run_docker(self, ws: Path, argv: list[str], raw_cmd: str, timeout: int) -> SandboxResult:
        docker_cmd = [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--memory",
            self.settings.sandbox_memory_limit,
            "--cpus",
            self.settings.sandbox_cpu_limit,
            "--pids-limit",
            "128",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "CI=1",
            "-v",
            f"{ws}:/workspace",
            "-w",
            "/workspace",
            self.settings.sandbox_docker_image,
            *argv,
        ]
        return self._execute_subprocess(docker_cmd, ws, raw_cmd, "docker", timeout)

    def _run_restricted_local(self, ws: Path, argv: list[str], raw_cmd: str, timeout: int) -> SandboxResult:
        # Resolve python/pytest to the active interpreter for deterministic local runs
        exec_argv = list(argv)
        if exec_argv[0] in {"python", "python3"}:
            exec_argv[0] = sys.executable
        elif exec_argv[0] == "pytest":
            exec_argv = [sys.executable, "-m", "pytest", *exec_argv[1:]]

        # Minimal stripped environment: no API keys, no DB URL, no GitHub token
        safe_env = {
            "PATH": str(Path(sys.executable).parent) + (";" if sys.platform == "win32" else ":") + "/usr/bin:/bin",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
            "CI": "1",
        }
        if sys.platform == "win32":
            for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
                if k in __import__("os").environ:
                    safe_env[k] = __import__("os").environ[k]
        return self._execute_subprocess(exec_argv, ws, raw_cmd, "restricted_local", timeout, env=safe_env)

    @staticmethod
    def _execute_subprocess(
        cmd: list[str],
        cwd: Path,
        raw_cmd: str,
        mode: str,
        timeout: int,
        env: dict[str, str] | None = None,
    ) -> SandboxResult:
        start = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                cwd=cwd,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            duration_ms = int((time.monotonic() - start) * 1000)
            stdout = proc.stdout[-16000:]
            stderr = proc.stderr[-16000:]
            combined = f"{stdout}\n{stderr}"
            p, f, s = _parse_test_counts(combined)
            if proc.returncode == 0 and p == 0 and f == 0:
                p = 0
            return SandboxResult(
                command=raw_cmd,
                sandbox_mode=mode,
                exit_code=proc.returncode,
                passed=(proc.returncode == 0 and f == 0),
                tests_passed=p,
                tests_failed=f,
                tests_skipped=s,
                stdout=stdout,
                stderr=stderr,
                duration_ms=duration_ms,
                failure_category=_classify_failure(proc.returncode, combined),
            )
        except subprocess.TimeoutExpired:
            duration_ms = int((time.monotonic() - start) * 1000)
            return SandboxResult(
                command=raw_cmd,
                sandbox_mode=mode,
                exit_code=124,
                passed=False,
                tests_passed=0,
                tests_failed=0,
                tests_skipped=0,
                stdout="",
                stderr=f"Command timed out after {timeout} seconds.",
                duration_ms=duration_ms,
                failure_category="timeout",
            )
        except (FileNotFoundError, SecurityPolicyError) as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            return SandboxResult(
                command=raw_cmd,
                sandbox_mode=mode,
                exit_code=127,
                passed=False,
                tests_passed=0,
                tests_failed=0,
                tests_skipped=0,
                stdout="",
                stderr=str(exc),
                duration_ms=duration_ms,
                failure_category="environment_error",
            )
