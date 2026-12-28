from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Any

from app.security.policy import SecurityPolicyError, resolve_safe_path, validate_branch_name
from app.services.repo_intelligence import compute_unified_diff


class WorkspaceTools:
    """Guarded file & git tools scoped strictly to a single task workspace."""

    def __init__(self, workspace_path: Path | str) -> None:
        self.root = Path(workspace_path).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def read_file(self, relative_path: str) -> str:
        target = resolve_safe_path(self.root, relative_path)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"File not found: {relative_path}")
        return target.read_text(encoding="utf-8", errors="ignore")

    def list_dir(self, relative_path: str = ".") -> list[str]:
        if relative_path in ("", "."):
            target = self.root
        else:
            target = resolve_safe_path(self.root, relative_path)
        if not target.exists() or not target.is_dir():
            return []
        return sorted(p.name for p in target.iterdir() if p.name != ".git")

    def apply_edit(
        self,
        relative_path: str,
        action: str,
        content: str = "",
        rationale: str = "",
    ) -> dict[str, Any]:
        target = resolve_safe_path(self.root, relative_path)
        original: str | None = None
        if target.exists() and target.is_file():
            original = target.read_text(encoding="utf-8", errors="ignore")

        if action == "delete":
            if original is None:
                raise FileNotFoundError(f"Cannot delete missing file: {relative_path}")
            target.unlink()
            diff, added, removed = compute_unified_diff(relative_path, original, None)
            return {
                "file_path": relative_path,
                "change_type": "deleted",
                "original_content": original,
                "modified_content": None,
                "unified_diff": diff,
                "lines_added": added,
                "lines_removed": removed,
                "rationale": rationale,
                "is_test_file": self._is_test_file(relative_path),
            }

        target.parent.mkdir(parents=True, exist_ok=True)
        normalized = content
        if normalized and not normalized.endswith("\n"):
            normalized += "\n"
        target.write_text(normalized, encoding="utf-8")
        change_type = "added" if original is None else "modified"
        diff, added, removed = compute_unified_diff(relative_path, original, normalized)
        return {
            "file_path": relative_path,
            "change_type": change_type,
            "original_content": original,
            "modified_content": normalized,
            "unified_diff": diff,
            "lines_added": added,
            "lines_removed": removed,
            "rationale": rationale,
            "is_test_file": self._is_test_file(relative_path),
        }

    def git_diff(self) -> str:
        if not (self.root / ".git").exists():
            return ""
        res = subprocess.run(
            ["git", "diff"],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        return res.stdout

    def git_status(self) -> str:
        if not (self.root / ".git").exists():
            return ""
        res = subprocess.run(
            ["git", "status", "--short"],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        return res.stdout

    @staticmethod
    def _is_test_file(relative_path: str) -> bool:
        lower = relative_path.lower().replace("\\", "/")
        name = Path(lower).name
        return (
            name.startswith("test_")
            or name.endswith("_test.py")
            or ".test." in name
            or ".spec." in name
            or "/tests/" in f"/{lower}"
        )


def _force_remove_readonly(func, path, _exc_info) -> None:
    """Clear read-only bit (common on Windows .git pack files) and retry removal."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def prepare_task_workspace(
    source_type: str,
    target_dir: Path,
    local_path: str | None = None,
    remote_url: str | None = None,
    base_branch: str = "main",
    github_token: str | None = None,
) -> Path:
    """Clone/copy repository into an isolated per-task workspace directory."""
    if target_dir.exists():
        shutil.rmtree(target_dir, onerror=_force_remove_readonly)
    target_dir.mkdir(parents=True, exist_ok=True)

    if source_type == "local":
        if not local_path:
            raise ValueError("local_path is required for local repositories.")
        src = Path(local_path).resolve()
        if not src.exists() or not src.is_dir():
            raise FileNotFoundError(f"Local repository directory not found: {src}")
        shutil.copytree(
            src,
            target_dir,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns(".venv", "node_modules", "__pycache__", ".next", "dist"),
        )
        return target_dir

    if source_type == "github":
        if not remote_url:
            raise ValueError("remote_url is required for GitHub repositories.")
        clone_url = remote_url
        if github_token and remote_url.startswith("https://github.com/"):
            clone_url = remote_url.replace("https://github.com/", f"https://x-access-token:{github_token}@github.com/")
        proc = subprocess.run(
            ["git", "clone", "--depth", "1", "--branch", base_branch, clone_url, str(target_dir)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if proc.returncode != 0:
            # Redact token if present in error output
            err = proc.stderr.replace(github_token, "[REDACTED]") if github_token else proc.stderr
            raise RuntimeError(f"Failed to clone GitHub repository: {err.strip()}")
        # Strip any embedded token from .git/config immediately after cloning
        if github_token and remote_url.startswith("https://github.com/"):
            subprocess.run(
                ["git", "remote", "set-url", "origin", remote_url],
                cwd=target_dir,
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
        return target_dir

    raise ValueError(f"Unsupported repository source_type: {source_type}")


def create_branch_and_commit(
    workspace_path: Path,
    branch_name: str,
    commit_message: str,
    protected_branches: list[str] | None = None,
) -> str:
    safe_branch = validate_branch_name(branch_name, protected_branches)
    if not (workspace_path / ".git").exists():
        subprocess.run(["git", "init"], cwd=workspace_path, check=True, capture_output=True)
    subprocess.run(["git", "checkout", "-B", safe_branch], cwd=workspace_path, check=True, capture_output=True)
    subprocess.run(["git", "add", "-A"], cwd=workspace_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "-c", "user.name=DevFlow AI", "-c", "user.email=bot@devflow.local", "commit", "-m", commit_message],
        cwd=workspace_path,
        check=True,
        capture_output=True,
    )
    rev = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=workspace_path, check=True, capture_output=True, text=True
    )
    return rev.stdout.strip()


def push_branch_to_github(
    workspace_path: Path,
    remote_url: str,
    branch_name: str,
    github_token: str,
    protected_branches: list[str] | None = None,
) -> None:
    """Safely push a non-protected working branch to GitHub without persisting the token in .git/config."""
    safe_branch = validate_branch_name(branch_name, protected_branches)
    if not github_token:
        raise ValueError("GitHub token is required to push a branch.")
    if not remote_url.startswith("https://github.com/"):
        raise ValueError(f"Only HTTPS GitHub remotes are supported for token push: {remote_url}")

    auth_url = remote_url.replace("https://github.com/", f"https://x-access-token:{github_token}@github.com/")
    proc = subprocess.run(
        ["git", "push", "--force-with-lease", auth_url, f"HEAD:refs/heads/{safe_branch}"],
        cwd=workspace_path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).replace(github_token, "[REDACTED]")
        raise RuntimeError(f"Failed to push branch '{safe_branch}' to GitHub: {err.strip()}")
