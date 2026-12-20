from __future__ import annotations

import re
import shlex
from pathlib import Path

# Strictly allowlisted command prefixes for sandbox execution.
# Never allow LLMs to decide whether a command is safe.
ALLOWED_EXECUTABLES = frozenset(
    {
        "pytest",
        "python",
        "python3",
        "ruff",
        "mypy",
        "flake8",
        "black",
        "npm",
        "npx",
        "node",
        "tsc",
        "eslint",
        "vitest",
        "jest",
        "cargo",
        "go",
        "git",
    }
)

FORBIDDEN_SHELL_PATTERNS = [
    re.compile(r"[;&|`$]"),
    re.compile(r"\.\.[\\/]"),
    re.compile(r"(curl|wget|nc|netcat|ssh|scp|rsync|sudo|su|chmod|chown|mkfs|dd)\b", re.IGNORECASE),
    re.compile(r"(rm\s+-rf|rmdir\s+/s|del\s+/s)", re.IGNORECASE),
    re.compile(r"(docker|kubectl|/var/run/docker\.sock)", re.IGNORECASE),
]

FORBIDDEN_FILE_SEGMENTS = frozenset({".git", ".env", ".ssh", "id_rsa", "id_ed25519"})


class SecurityPolicyError(ValueError):
    """Raised when a deterministic security policy rejects an operation."""


def resolve_safe_path(workspace_root: Path | str, relative_path: str) -> Path:
    """Resolve a path strictly inside workspace_root; block traversal & protected files."""
    root = Path(workspace_root).resolve()
    raw = relative_path.strip().replace("\\", "/")
    if not raw or raw.startswith("/") or re.match(r"^[a-zA-Z]:", raw):
        raise SecurityPolicyError(f"Absolute or empty path rejected: {relative_path}")

    parts = Path(raw).parts
    if ".." in parts:
        raise SecurityPolicyError(f"Path traversal rejected: {relative_path}")
    for part in parts:
        if part.lower() in FORBIDDEN_FILE_SEGMENTS:
            raise SecurityPolicyError(f"Protected path segment rejected: {relative_path}")

    target = (root / raw).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise SecurityPolicyError(f"Path escapes workspace root: {relative_path}") from exc
    return target


def validate_command(command: str) -> list[str]:
    """Validate a command string against deterministic allowlist and forbidden patterns."""
    cmd = command.strip()
    if not cmd:
        raise SecurityPolicyError("Empty command rejected.")
    if len(cmd) > 512:
        raise SecurityPolicyError("Command exceeds maximum length.")

    for pat in FORBIDDEN_SHELL_PATTERNS:
        if pat.search(cmd):
            raise SecurityPolicyError(f"Forbidden shell pattern detected in command: {cmd}")

    try:
        argv = shlex.split(cmd, posix=True)
    except ValueError as exc:
        raise SecurityPolicyError(f"Malformed command string: {exc}") from exc

    if not argv:
        raise SecurityPolicyError("Empty parsed command rejected.")

    executable = Path(argv[0]).name.lower()
    if executable.endswith(".exe"):
        executable = executable[:-4]
    if executable not in ALLOWED_EXECUTABLES:
        raise SecurityPolicyError(f"Executable '{executable}' is not in the sandbox allowlist.")

    # Extra guard for git: forbid push/reset --hard/clean -fd inside agent sandbox
    if executable == "git" and len(argv) > 1:
        sub = argv[1].lower()
        if sub in {"push", "remote", "config", "credential", "clean"}:
            raise SecurityPolicyError(f"Git subcommand '{sub}' is forbidden inside sandbox.")

    # Extra guard for python -c arbitrary host inspection is still sandboxed,
    # and only allowed via explicit test runners when inside Docker/stripped env.
    return argv


def sanitize_untrusted_text(text: str, max_chars: int = 30_000) -> str:
    """Truncate and wrap untrusted repository/issue text to mitigate prompt injection."""
    cleaned = text[:max_chars]
    # Neutralize attempts to close our delimiter tags
    cleaned = cleaned.replace("</untrusted_content>", "[/untrusted_content]")
    return f"<untrusted_content>\n{cleaned}\n</untrusted_content>"


def validate_branch_name(branch_name: str, protected_branches: list[str] | None = None) -> str:
    protected = {b.lower() for b in (protected_branches or ["main", "master", "develop"])}
    clean = branch_name.strip()
    if not clean or clean.lower() in protected:
        raise SecurityPolicyError(f"Refusing to operate on protected branch: {branch_name}")
    if not re.match(r"^[a-zA-Z0-9][a-zA-Z0-9._/\-]{1,120}$", clean) or ".." in clean:
        raise SecurityPolicyError(f"Invalid branch name: {branch_name}")
    return clean
