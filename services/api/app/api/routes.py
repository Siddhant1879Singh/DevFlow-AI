from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_default_workspace
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    mask_secret,
    verify_password,
)
from app.integrations.github import GitHubClient
from app.models import (
    AgentMessage,
    ApprovalRecord,
    AuditLog,
    BenchmarkRun,
    CodeReviewFinding,
    ExecutionRun,
    FileModification,
    GitHubPullRequest,
    LLMUsageRecord,
    Plan,
    RepairAttempt,
    Repository,
    RepositoryConfig,
    Task,
    TaskSpecification,
    TestExecution,
    User,
    WorkflowCheckpoint,
    Workspace,
)
from app.schemas import (
    ApprovalActionRequest,
    AuthTokenResponse,
    PullRequestCreateRequest,
    RepositoryConfigUpdateRequest,
    RepositoryConnectRequest,
    RepositoryResponse,
    TaskCreateRequest,
    TaskResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
    WaiveFindingRequest,
    WorkspaceResponse,
    WorkspaceUpdateRequest,
)
from app.security.policy import SecurityPolicyError, resolve_safe_path, validate_branch_name
from app.services.audit import write_audit_log
from app.services.quality_gates import evaluate_quality_gates
from app.services.repo_intelligence import RepoIndexer
from app.tools.workspace import create_branch_and_commit, prepare_task_workspace, push_branch_to_github
from app.workflows.runner import WORKFLOW_STAGES, dispatch_workflow

api_router = APIRouter()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _slugify(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "workspace"
    return f"{base}-{int(time.time())}"


def _workspace_to_response(ws: Workspace) -> WorkspaceResponse:
    openai_plain = decrypt_secret(ws.openai_api_key_enc)
    anthropic_plain = decrypt_secret(ws.anthropic_api_key_enc)
    github_plain = decrypt_secret(ws.github_token_enc)
    return WorkspaceResponse(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        has_openai_key=bool(openai_plain),
        has_anthropic_key=bool(anthropic_plain),
        has_github_token=bool(github_plain),
        openai_key_masked=mask_secret(openai_plain),
        anthropic_key_masked=mask_secret(anthropic_plain),
        github_token_masked=mask_secret(github_plain),
        planning_model=ws.planning_model,
        coding_model=ws.coding_model,
        testing_model=ws.testing_model,
        repair_model=ws.repair_model,
        review_model=ws.review_model,
        max_repair_attempts=ws.max_repair_attempts,
        require_plan_approval=ws.require_plan_approval,
        require_code_approval=ws.require_code_approval,
        require_final_approval=ws.require_final_approval,
        require_pr_approval=ws.require_pr_approval,
        created_at=ws.created_at,
    )


# ==================== HEALTH ====================
@api_router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, Any]:
    settings = get_settings()
    db_ok = True
    try:
        db.execute(func.now())
    except Exception:
        db_ok = False

    redis_ok = False
    try:
        import redis as redis_lib

        client = redis_lib.from_url(settings.redis_url, socket_connect_timeout=0.5)
        redis_ok = bool(client.ping())
    except Exception:
        redis_ok = False

    import shutil

    docker_cli = bool(shutil.which("docker"))
    return {
        "status": "ok" if db_ok else "degraded",
        "service": settings.app_name,
        "environment": settings.app_env,
        "checks": {
            "api": True,
            "database": db_ok,
            "redis": redis_ok,
            "docker_cli": docker_cli,
            "sandbox_mode": settings.sandbox_mode,
        },
        "timestamp": _utcnow().isoformat(),
    }


# ==================== AUTH ====================
@api_router.post("/auth/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)) -> AuthTokenResponse:
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered.")

    settings = get_settings()
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role="developer",
    )
    db.add(user)
    db.flush()

    ws = Workspace(
        owner_id=user.id,
        name=f"{user.full_name}'s Workspace",
        slug=_slugify(user.full_name),
        planning_model=settings.default_planning_model,
        coding_model=settings.default_coding_model,
        testing_model=settings.default_testing_model,
        repair_model=settings.default_repair_model,
        review_model=settings.default_review_model,
        max_repair_attempts=settings.default_max_repair_attempts,
    )
    db.add(ws)
    db.commit()
    db.refresh(user)
    db.refresh(ws)

    write_audit_log(db, "user.register", "user", user.id, ws.id, user.id, {"email": user.email})
    token = create_access_token(user.id, {"email": user.email})
    return AuthTokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
        default_workspace_id=ws.id,
    )


@api_router.post("/auth/login", response_model=AuthTokenResponse)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)) -> AuthTokenResponse:
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    ws = get_default_workspace(user, db)
    write_audit_log(db, "user.login", "user", user.id, ws.id, user.id)
    token = create_access_token(user.id, {"email": user.email})
    return AuthTokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
        default_workspace_id=ws.id,
    )


@api_router.get("/auth/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


# ==================== WORKSPACE & SETTINGS ====================
@api_router.get("/workspaces/current", response_model=WorkspaceResponse)
def get_current_workspace(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceResponse:
    ws = get_default_workspace(current_user, db)
    return _workspace_to_response(ws)


@api_router.put("/workspaces/current", response_model=WorkspaceResponse)
def update_current_workspace(
    payload: WorkspaceUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceResponse:
    ws = get_default_workspace(current_user, db)
    if payload.name is not None:
        ws.name = payload.name.strip()
    if payload.openai_api_key is not None:
        ws.openai_api_key_enc = encrypt_secret(payload.openai_api_key.strip() or None)
    if payload.anthropic_api_key is not None:
        ws.anthropic_api_key_enc = encrypt_secret(payload.anthropic_api_key.strip() or None)
    if payload.github_token is not None:
        ws.github_token_enc = encrypt_secret(payload.github_token.strip() or None)

    for field in (
        "planning_model",
        "coding_model",
        "testing_model",
        "repair_model",
        "review_model",
        "max_repair_attempts",
        "require_plan_approval",
        "require_code_approval",
        "require_final_approval",
        "require_pr_approval",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(ws, field, val)

    db.commit()
    db.refresh(ws)
    write_audit_log(
        db,
        "workspace.update",
        "workspace",
        ws.id,
        ws.id,
        current_user.id,
        {"updated_keys": bool(payload.openai_api_key or payload.anthropic_api_key or payload.github_token)},
    )
    return _workspace_to_response(ws)


@api_router.get("/github/status")
def github_link_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ws = get_default_workspace(current_user, db)
    token = decrypt_secret(ws.github_token_enc) or get_settings().github_token
    if not token:
        return {"linked": False, "username": None, "avatar_url": None, "error": None}
    try:
        user_data = GitHubClient(token).get_authenticated_user()
        return {
            "linked": True,
            "username": user_data.get("login"),
            "avatar_url": user_data.get("avatar_url"),
            "error": None,
        }
    except Exception as exc:
        return {"linked": False, "username": None, "avatar_url": None, "error": str(exc)}


# ==================== REPOSITORIES ====================
@api_router.get("/repositories", response_model=list[RepositoryResponse])
def list_repositories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RepositoryResponse]:
    ws = get_default_workspace(current_user, db)
    repos = db.query(Repository).filter(Repository.workspace_id == ws.id).order_by(Repository.created_at.desc()).all()
    return [RepositoryResponse.model_validate(r) for r in repos]


@api_router.post("/repositories", response_model=RepositoryResponse, status_code=status.HTTP_201_CREATED)
def connect_repository(
    payload: RepositoryConnectRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    ws = get_default_workspace(current_user, db)
    index_summary: dict[str, Any] | None = None
    primary_language = framework = test_framework = None
    last_indexed_at = None

    if payload.source_type == "local":
        if not payload.local_path:
            raise HTTPException(status_code=400, detail="local_path is required for local repositories.")
        root = Path(payload.local_path).resolve()
        if not root.exists() or not root.is_dir():
            raise HTTPException(status_code=400, detail=f"Local directory not found: {root}")
        idx = RepoIndexer(root).build_index()
        primary_language = idx.get("primary_language")
        framework = idx.get("framework")
        test_framework = idx.get("test_framework")
        index_summary = {k: v for k, v in idx.items() if k != "symbols"}
        last_indexed_at = _utcnow()
    elif payload.source_type == "github":
        if payload.github_full_name is not None:
            payload.github_full_name = payload.github_full_name.strip().strip("/")
        if payload.remote_url is not None:
            payload.remote_url = payload.remote_url.strip()
        if not payload.remote_url and not payload.github_full_name:
            raise HTTPException(status_code=400, detail="remote_url or github_full_name is required for GitHub repos.")
        remote_url = payload.remote_url or f"https://github.com/{payload.github_full_name}.git"
        payload.remote_url = remote_url

    repo = Repository(
        workspace_id=ws.id,
        name=payload.name.strip(),
        source_type=payload.source_type,
        remote_url=payload.remote_url,
        local_path=payload.local_path,
        github_full_name=payload.github_full_name,
        default_branch=payload.default_branch,
        primary_language=primary_language,
        framework=framework,
        test_framework=test_framework,
        index_summary=index_summary,
        last_indexed_at=last_indexed_at,
    )
    db.add(repo)
    db.flush()

    db.add(
        RepositoryConfig(
            repository_id=repo.id,
            test_command=payload.test_command,
            lint_command=payload.lint_command,
        )
    )
    db.commit()
    db.refresh(repo)
    write_audit_log(db, "repository.connect", "repository", repo.id, ws.id, current_user.id, {"name": repo.name})
    return RepositoryResponse.model_validate(repo)


@api_router.get("/repositories/{repo_id}", response_model=RepositoryResponse)
def get_repository(
    repo_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    ws = get_default_workspace(current_user, db)
    repo = db.query(Repository).filter(Repository.id == repo_id, Repository.workspace_id == ws.id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found.")
    return RepositoryResponse.model_validate(repo)


@api_router.post("/repositories/{repo_id}/index", response_model=RepositoryResponse)
def reindex_repository(
    repo_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    ws = get_default_workspace(current_user, db)
    repo = db.query(Repository).filter(Repository.id == repo_id, Repository.workspace_id == ws.id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found.")
    if repo.source_type == "local" and repo.local_path:
        idx = RepoIndexer(repo.local_path).build_index()
        repo.primary_language = idx.get("primary_language")
        repo.framework = idx.get("framework")
        repo.test_framework = idx.get("test_framework")
        repo.index_summary = {k: v for k, v in idx.items() if k != "symbols"}
        repo.last_indexed_at = _utcnow()
        db.commit()
        db.refresh(repo)
    return RepositoryResponse.model_validate(repo)


@api_router.put("/repositories/{repo_id}/config")
def update_repository_config(
    repo_id: str,
    payload: RepositoryConfigUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ws = get_default_workspace(current_user, db)
    repo = db.query(Repository).filter(Repository.id == repo_id, Repository.workspace_id == ws.id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found.")
    cfg = repo.config or RepositoryConfig(repository_id=repo.id)
    if payload.test_command is not None:
        cfg.test_command = payload.test_command
    if payload.lint_command is not None:
        cfg.lint_command = payload.lint_command
    if payload.protected_branches is not None:
        cfg.protected_branches = payload.protected_branches
    if payload.max_context_tokens is not None:
        cfg.max_context_tokens = payload.max_context_tokens
    db.add(cfg)
    db.commit()
    return {
        "repository_id": repo.id,
        "test_command": cfg.test_command,
        "lint_command": cfg.lint_command,
        "protected_branches": cfg.protected_branches,
        "max_context_tokens": cfg.max_context_tokens,
    }


@api_router.get("/repositories/{repo_id}/search")
def search_repository(
    repo_id: str,
    q: str = Query(min_length=1, max_length=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ws = get_default_workspace(current_user, db)
    repo = db.query(Repository).filter(Repository.id == repo_id, Repository.workspace_id == ws.id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found.")
    if repo.source_type != "local" or not repo.local_path:
        return {"query": q, "results": []}
    results = RepoIndexer(repo.local_path).search_text(q)
    return {"query": q, "results": results}


_SKIP_TREE_DIRS = {".git", "node_modules", "__pycache__", ".next", ".venv", "venv", "dist", "build", ".pytest_cache"}


@api_router.get("/repositories/{repo_id}/tree")
def get_repository_tree(
    repo_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ws = get_default_workspace(current_user, db)
    repo = db.query(Repository).filter(Repository.id == repo_id, Repository.workspace_id == ws.id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found.")

    if repo.source_type == "local" and repo.local_path:
        root = Path(repo.local_path).resolve()
        if not root.exists() or not root.is_dir():
            raise HTTPException(status_code=404, detail="Local repository directory not found.")
        entries: list[dict[str, Any]] = []
        for p in sorted(root.rglob("*"), key=lambda x: x.as_posix().lower()):
            rel_parts = p.relative_to(root).parts
            if any(part in _SKIP_TREE_DIRS for part in rel_parts):
                continue
            rel = p.relative_to(root).as_posix()
            entries.append(
                {
                    "path": rel,
                    "type": "dir" if p.is_dir() else "file",
                    "size": p.stat().st_size if p.is_file() else None,
                }
            )
            if len(entries) >= 1000:
                break
        return {"repository_id": repo.id, "branch": repo.default_branch, "entries": entries}

    if repo.source_type == "github" and repo.github_full_name:
        token = decrypt_secret(ws.github_token_enc) or get_settings().github_token
        try:
            entries = GitHubClient(token).get_tree(repo.github_full_name.strip().strip("/"), repo.default_branch)
            return {"repository_id": repo.id, "branch": repo.default_branch, "entries": entries}
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Failed to load GitHub file tree: {exc}") from exc

    return {"repository_id": repo.id, "branch": repo.default_branch, "entries": []}


@api_router.get("/repositories/{repo_id}/file")
def get_repository_file(
    repo_id: str,
    path: str = Query(min_length=1, max_length=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ws = get_default_workspace(current_user, db)
    repo = db.query(Repository).filter(Repository.id == repo_id, Repository.workspace_id == ws.id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found.")

    if repo.source_type == "local" and repo.local_path:
        try:
            target = resolve_safe_path(repo.local_path, path)
        except SecurityPolicyError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail=f"File not found: {path}")
        if target.stat().st_size > 1_000_000:
            raise HTTPException(status_code=413, detail="File is too large to preview (>1 MB).")
        return {
            "path": path.replace("\\", "/"),
            "content": target.read_text(encoding="utf-8", errors="replace"),
            "size": target.stat().st_size,
        }

    if repo.source_type == "github" and repo.github_full_name:
        token = decrypt_secret(ws.github_token_enc) or get_settings().github_token
        try:
            return GitHubClient(token).get_file_content(
                repo.github_full_name.strip().strip("/"),
                path.strip("/"),
                repo.default_branch,
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Failed to load GitHub file: {exc}") from exc

    raise HTTPException(status_code=400, detail="Unsupported repository source type.")


@api_router.post("/repositories/{repo_id}/scan")
def scan_repository_errors(
    repo_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run the repo's test/lint command in SandboxRunner without needing a task or LLM key."""
    from app.sandbox.runner import SandboxRunner

    ws = get_default_workspace(current_user, db)
    repo = db.query(Repository).filter(Repository.id == repo_id, Repository.workspace_id == ws.id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found.")

    settings = get_settings()
    scan_dir = Path(settings.artifacts_root) / "scans" / repo.id
    github_token = decrypt_secret(ws.github_token_enc) or settings.github_token
    try:
        prepare_task_workspace(
            source_type=repo.source_type,
            target_dir=scan_dir,
            local_path=repo.local_path,
            remote_url=repo.remote_url,
            base_branch=repo.default_branch,
            github_token=github_token,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to prepare repository for scan: {exc}") from exc

    # Refresh detected test framework if not already indexed
    test_framework = repo.test_framework
    if not test_framework:
        idx = RepoIndexer(scan_dir).build_index()
        repo.primary_language = idx.get("primary_language")
        repo.framework = idx.get("framework")
        repo.test_framework = idx.get("test_framework")
        repo.index_summary = {k: v for k, v in idx.items() if k != "symbols"}
        repo.last_indexed_at = _utcnow()
        test_framework = repo.test_framework
        db.commit()

    test_cmd = repo.config.test_command if repo.config and repo.config.test_command else None
    if not test_cmd:
        test_cmd = "npm test" if test_framework in {"vitest", "jest"} else "pytest -q"

    runner = SandboxRunner()
    try:
        res = runner.run_command(scan_dir, test_cmd)
    except SecurityPolicyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    lint_result = None
    lint_cmd = repo.config.lint_command if repo.config and repo.config.lint_command else None
    if lint_cmd:
        try:
            lr = runner.run_command(scan_dir, lint_cmd)
            lint_result = {
                "command": lr.command,
                "passed": lr.passed,
                "exit_code": lr.exit_code,
                "stdout": lr.stdout,
                "stderr": lr.stderr,
                "duration_ms": lr.duration_ms,
            }
        except SecurityPolicyError:
            lint_result = None

    has_errors = (not res.passed) or (lint_result is not None and not lint_result["passed"])
    if not has_errors:
        summary = f"All checks passed ({res.tests_passed} passed, 0 failed)."
    else:
        summary = (
            f"Detected errors with `{res.command}` (exit {res.exit_code}: "
            f"{res.tests_passed} passed, {res.tests_failed} failed, category={res.failure_category or 'error'})."
        )

    return {
        "repository_id": repo.id,
        "repository_name": repo.name,
        "command": res.command,
        "sandbox_mode": res.sandbox_mode,
        "passed": not has_errors,
        "exit_code": res.exit_code,
        "tests_passed": res.tests_passed,
        "tests_failed": res.tests_failed,
        "tests_skipped": res.tests_skipped,
        "failure_category": res.failure_category,
        "duration_ms": res.duration_ms,
        "stdout": res.stdout,
        "stderr": res.stderr,
        "lint_result": lint_result,
        "summary": summary,
    }


# ==================== TASKS ====================
@api_router.get("/tasks", response_model=list[TaskResponse])
def list_tasks(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TaskResponse]:
    ws = get_default_workspace(current_user, db)
    q = db.query(Task).filter(Task.workspace_id == ws.id)
    if status_filter:
        q = q.filter(Task.status == status_filter)
    tasks = q.order_by(Task.created_at.desc()).limit(200).all()
    return [TaskResponse.model_validate(t) for t in tasks]


@api_router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    ws = get_default_workspace(current_user, db)
    repo = db.query(Repository).filter(Repository.id == payload.repository_id, Repository.workspace_id == ws.id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found.")

    task = Task(
        workspace_id=ws.id,
        repository_id=repo.id,
        created_by_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        task_type=payload.task_type,
        priority=payload.priority,
        base_branch=payload.base_branch or repo.default_branch,
        acceptance_criteria=payload.acceptance_criteria,
        constraints=payload.constraints,
        focus_files=payload.focus_files,
        execution_mode=payload.execution_mode,
        status="queued" if payload.auto_start else "pending",
        current_stage="task_intake",
    )
    db.add(task)
    db.flush()

    run = ExecutionRun(
        task_id=task.id,
        run_number=1,
        status="queued" if payload.auto_start else "pending",
        current_stage="task_intake",
        max_repair_attempts=ws.max_repair_attempts,
    )
    db.add(run)
    db.commit()
    db.refresh(task)
    db.refresh(run)

    write_audit_log(db, "task.create", "task", task.id, ws.id, current_user.id, {"title": task.title})
    if payload.auto_start:
        dispatch_workflow(task.id, run.id)
    return TaskResponse.model_validate(task)


@api_router.get("/tasks/{task_id}")
def get_task_detail(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ws = get_default_workspace(current_user, db)
    task = db.query(Task).filter(Task.id == task_id, Task.workspace_id == ws.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")

    repo = db.query(Repository).filter(Repository.id == task.repository_id).first()
    run = (
        db.query(ExecutionRun)
        .filter(ExecutionRun.task_id == task.id)
        .order_by(ExecutionRun.run_number.desc())
        .first()
    )
    spec = db.query(TaskSpecification).filter(TaskSpecification.task_id == task.id).first()
    plan = db.query(Plan).filter(Plan.task_id == task.id).order_by(Plan.version.desc()).first()

    checkpoints = []
    messages = []
    modifications = []
    tests = []
    repairs = []
    findings = []
    approvals = []
    usage = []
    prs = []

    if run:
        checkpoints = [
            {
                "id": c.id,
                "sequence": c.sequence,
                "stage": c.stage,
                "status": c.status,
                "state_snapshot": c.state_snapshot,
                "duration_ms": c.duration_ms,
                "created_at": c.created_at.isoformat(),
            }
            for c in db.query(WorkflowCheckpoint)
            .filter(WorkflowCheckpoint.execution_run_id == run.id)
            .order_by(WorkflowCheckpoint.sequence.asc())
            .all()
        ]
        messages = [
            {
                "id": m.id,
                "stage": m.stage,
                "agent_name": m.agent_name,
                "level": m.level,
                "content": m.content,
                "created_at": m.created_at.isoformat(),
            }
            for m in db.query(AgentMessage)
            .filter(AgentMessage.execution_run_id == run.id)
            .order_by(AgentMessage.created_at.asc())
            .all()
        ]
        modifications = [
            {
                "id": fm.id,
                "file_path": fm.file_path,
                "change_type": fm.change_type,
                "original_content": fm.original_content,
                "modified_content": fm.modified_content,
                "unified_diff": fm.unified_diff,
                "rationale": fm.rationale,
                "lines_added": fm.lines_added,
                "lines_removed": fm.lines_removed,
                "is_test_file": fm.is_test_file,
            }
            for fm in db.query(FileModification)
            .filter(FileModification.execution_run_id == run.id)
            .order_by(FileModification.created_at.asc())
            .all()
        ]
        tests = [
            {
                "id": t.id,
                "attempt_number": t.attempt_number,
                "command": t.command,
                "sandbox_mode": t.sandbox_mode,
                "exit_code": t.exit_code,
                "passed": t.passed,
                "tests_passed": t.tests_passed,
                "tests_failed": t.tests_failed,
                "tests_skipped": t.tests_skipped,
                "stdout": t.stdout,
                "stderr": t.stderr,
                "duration_ms": t.duration_ms,
                "failure_category": t.failure_category,
                "created_at": t.created_at.isoformat(),
            }
            for t in db.query(TestExecution)
            .filter(TestExecution.execution_run_id == run.id)
            .order_by(TestExecution.attempt_number.asc())
            .all()
        ]
        repairs = [
            {
                "id": r.id,
                "attempt_number": r.attempt_number,
                "failure_category": r.failure_category,
                "root_cause_diagnosis": r.root_cause_diagnosis,
                "repair_plan": r.repair_plan,
                "files_changed": r.files_changed,
                "improved_result": r.improved_result,
                "resolved": r.resolved,
                "error_summary": r.error_summary,
                "created_at": r.created_at.isoformat(),
            }
            for r in db.query(RepairAttempt)
            .filter(RepairAttempt.execution_run_id == run.id)
            .order_by(RepairAttempt.attempt_number.asc())
            .all()
        ]
        findings = [
            {
                "id": f.id,
                "severity": f.severity,
                "category": f.category,
                "file_path": f.file_path,
                "line_number": f.line_number,
                "description": f.description,
                "evidence": f.evidence,
                "suggested_fix": f.suggested_fix,
                "waived": f.waived,
                "waiver_reason": f.waiver_reason,
            }
            for f in db.query(CodeReviewFinding)
            .filter(CodeReviewFinding.execution_run_id == run.id)
            .order_by(CodeReviewFinding.created_at.asc())
            .all()
        ]

    approvals = [
        {
            "id": a.id,
            "gate": a.gate,
            "decision": a.decision,
            "comment": a.comment,
            "created_at": a.created_at.isoformat(),
        }
        for a in db.query(ApprovalRecord).filter(ApprovalRecord.task_id == task.id).order_by(ApprovalRecord.created_at.asc()).all()
    ]
    usage = [
        {
            "id": u.id,
            "agent_role": u.agent_role,
            "model": u.model,
            "prompt_tokens": u.prompt_tokens,
            "completion_tokens": u.completion_tokens,
            "total_tokens": u.total_tokens,
            "cost_usd": u.cost_usd,
            "latency_ms": u.latency_ms,
        }
        for u in db.query(LLMUsageRecord).filter(LLMUsageRecord.task_id == task.id).all()
    ]
    prs = [
        {
            "id": p.id,
            "branch_name": p.branch_name,
            "base_branch": p.base_branch,
            "pr_number": p.pr_number,
            "pr_url": p.pr_url,
            "title": p.title,
            "status": p.status,
            "commit_sha": p.commit_sha,
            "error_message": p.error_message,
            "created_at": p.created_at.isoformat(),
        }
        for p in db.query(GitHubPullRequest).filter(GitHubPullRequest.task_id == task.id).all()
    ]

    return {
        "task": TaskResponse.model_validate(task).model_dump(mode="json"),
        "repository": RepositoryResponse.model_validate(repo).model_dump(mode="json") if repo else None,
        "workflow_stages": WORKFLOW_STAGES,
        "run": {
            "id": run.id,
            "run_number": run.run_number,
            "status": run.status,
            "current_stage": run.current_stage,
            "sandbox_mode": run.sandbox_mode,
            "quality_gates": run.quality_gates,
            "repair_count": run.repair_count,
            "max_repair_attempts": run.max_repair_attempts,
            "error_message": run.error_message,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        }
        if run
        else None,
        "specification": {
            "summary": spec.summary,
            "complexity": spec.complexity,
            "extracted_criteria": spec.extracted_criteria,
            "likely_files": spec.likely_files,
            "ambiguities": spec.ambiguities,
            "clarifying_questions": spec.clarifying_questions,
            "assumptions": spec.assumptions,
            "risks": spec.risks,
        }
        if spec
        else None,
        "plan": {
            "id": plan.id,
            "version": plan.version,
            "goal": plan.goal,
            "acceptance_criteria": plan.acceptance_criteria,
            "relevant_files": plan.relevant_files,
            "proposed_modifications": plan.proposed_modifications,
            "dependencies": plan.dependencies,
            "implementation_steps": plan.implementation_steps,
            "test_strategy": plan.test_strategy,
            "potential_risks": plan.potential_risks,
            "expected_outcomes": plan.expected_outcomes,
            "status": plan.status,
        }
        if plan
        else None,
        "checkpoints": checkpoints,
        "messages": messages,
        "modifications": modifications,
        "tests": tests,
        "repairs": repairs,
        "findings": findings,
        "approvals": approvals,
        "usage": usage,
        "pull_requests": prs,
        "final_patch": task.final_patch,
    }


@api_router.get("/tasks/{task_id}/patch")
def download_task_patch(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    ws = get_default_workspace(current_user, db)
    task = db.query(Task).filter(Task.id == task_id, Task.workspace_id == ws.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    return Response(
        content=task.final_patch or "",
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="devflow-{task.id[:8]}.patch"'},
    )


@api_router.post("/tasks/{task_id}/start")
def start_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    ws = get_default_workspace(current_user, db)
    task = db.query(Task).filter(Task.id == task_id, Task.workspace_id == ws.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    run = ExecutionRun(
        task_id=task.id,
        run_number=db.query(ExecutionRun).filter(ExecutionRun.task_id == task.id).count() + 1,
        status="queued",
        current_stage="task_intake",
        max_repair_attempts=ws.max_repair_attempts,
    )
    db.add(run)
    task.status = "queued"
    task.error_message = None
    db.commit()
    dispatch_workflow(task.id, run.id)
    return {"status": "queued", "task_id": task.id, "run_id": run.id}


@api_router.post("/tasks/{task_id}/resume")
def resume_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Resume a failed/cancelled task from its last failed stage, preserving all prior checkpoints."""
    ws = get_default_workspace(current_user, db)
    task = db.query(Task).filter(Task.id == task_id, Task.workspace_id == ws.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    run = (
        db.query(ExecutionRun)
        .filter(ExecutionRun.task_id == task.id)
        .order_by(ExecutionRun.run_number.desc())
        .first()
    )
    if not run:
        raise HTTPException(status_code=400, detail="No execution run found to resume.")

    stage = run.current_stage or task.current_stage or "task_intake"
    # If the workspace folder was deleted or intake never completed, start from task_intake
    if stage == "task_intake" or not run.workspace_path or not Path(run.workspace_path).exists():
        stage = "task_intake"
    elif stage == "plan_approval":
        stage = "code_implementation"
    elif stage == "final_approval":
        stage = "quality_gates"

    run.status = "running"
    run.error_message = None
    run.cancel_requested = False
    task.status = "running"
    task.error_message = None
    db.commit()
    write_audit_log(db, "task.resume", "task", task.id, ws.id, current_user.id, {"resume_from": stage})
    dispatch_workflow(task.id, run.id, resume_from=stage)
    return {"status": "resumed", "task_id": task.id, "run_id": run.id, "resume_from": stage}


@api_router.post("/tasks/{task_id}/cancel")
def cancel_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    ws = get_default_workspace(current_user, db)
    task = db.query(Task).filter(Task.id == task_id, Task.workspace_id == ws.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    run = (
        db.query(ExecutionRun)
        .filter(ExecutionRun.task_id == task.id)
        .order_by(ExecutionRun.run_number.desc())
        .first()
    )
    if run:
        run.cancel_requested = True
        if run.status in {"pending", "queued", "awaiting_plan_approval", "awaiting_final_approval"}:
            run.status = "cancelled"
            task.status = "cancelled"
            task.outcome_classification = "aborted"
            task.completed_at = _utcnow()
        db.commit()
    write_audit_log(db, "task.cancel", "task", task.id, ws.id, current_user.id)
    return {"status": task.status, "task_id": task.id}


# ==================== APPROVALS & PR ====================
@api_router.post("/tasks/{task_id}/approve-plan")
def approve_plan(
    task_id: str,
    payload: ApprovalActionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ws = get_default_workspace(current_user, db)
    task = db.query(Task).filter(Task.id == task_id, Task.workspace_id == ws.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    run = (
        db.query(ExecutionRun)
        .filter(ExecutionRun.task_id == task.id)
        .order_by(ExecutionRun.run_number.desc())
        .first()
    )
    if not run:
        raise HTTPException(status_code=400, detail="No execution run found.")

    plan = db.query(Plan).filter(Plan.task_id == task.id).order_by(Plan.version.desc()).first()
    if plan:
        plan.status = "approved" if payload.decision == "approved" else "rejected"

    db.add(
        ApprovalRecord(
            task_id=task.id,
            execution_run_id=run.id,
            user_id=current_user.id,
            gate="plan",
            decision=payload.decision,
            comment=payload.comment,
        )
    )
    write_audit_log(db, f"plan.{payload.decision}", "task", task.id, ws.id, current_user.id, {"comment": payload.comment})

    if payload.decision == "approved":
        task.status = "running"
        run.status = "running"
        db.commit()
        dispatch_workflow(task.id, run.id, resume_from="code_implementation")
        return {"status": "resumed", "task_id": task.id}

    task.status = "rejected"
    task.outcome_classification = "aborted"
    task.completed_at = _utcnow()
    run.status = "rejected"
    run.completed_at = _utcnow()
    db.commit()
    return {"status": "rejected", "task_id": task.id}


@api_router.post("/tasks/{task_id}/approve-final")
def approve_final(
    task_id: str,
    payload: ApprovalActionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ws = get_default_workspace(current_user, db)
    task = db.query(Task).filter(Task.id == task_id, Task.workspace_id == ws.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    run = (
        db.query(ExecutionRun)
        .filter(ExecutionRun.task_id == task.id)
        .order_by(ExecutionRun.run_number.desc())
        .first()
    )
    if not run:
        raise HTTPException(status_code=400, detail="No execution run found.")

    if payload.decision == "approved":
        crit_unwaived = (
            db.query(CodeReviewFinding)
            .filter(
                CodeReviewFinding.execution_run_id == run.id,
                CodeReviewFinding.severity == "critical",
                CodeReviewFinding.waived.is_(False),
            )
            .count()
        )
        if crit_unwaived > 0:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot approve: {crit_unwaived} unwaived critical review finding(s) remain.",
            )

    db.add(
        ApprovalRecord(
            task_id=task.id,
            execution_run_id=run.id,
            user_id=current_user.id,
            gate="final",
            decision=payload.decision,
            comment=payload.comment,
        )
    )
    task.status = "completed" if payload.decision == "approved" else "rejected"
    task.completed_at = _utcnow()
    run.status = task.status
    run.completed_at = _utcnow()
    db.commit()
    write_audit_log(db, f"final.{payload.decision}", "task", task.id, ws.id, current_user.id)
    return {"status": task.status, "task_id": task.id}


@api_router.post("/findings/{finding_id}/waive")
def waive_finding(
    finding_id: str,
    payload: WaiveFindingRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ws = get_default_workspace(current_user, db)
    finding = db.query(CodeReviewFinding).filter(CodeReviewFinding.id == finding_id).first()
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found.")
    run = db.query(ExecutionRun).filter(ExecutionRun.id == finding.execution_run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Execution run not found.")
    task = db.query(Task).filter(Task.id == run.task_id, Task.workspace_id == ws.id).first()
    if not task:
        raise HTTPException(status_code=403, detail="Unauthorized.")

    finding.waived = True
    finding.waiver_reason = payload.reason
    db.commit()

    # Re-evaluate deterministic quality gates
    crit_unwaived = (
        db.query(CodeReviewFinding)
        .filter(
            CodeReviewFinding.execution_run_id == run.id,
            CodeReviewFinding.severity == "critical",
            CodeReviewFinding.waived.is_(False),
        )
        .count()
    )
    last_test = (
        db.query(TestExecution)
        .filter(TestExecution.execution_run_id == run.id)
        .order_by(TestExecution.attempt_number.desc())
        .first()
    )
    files = [
        m.file_path
        for m in db.query(FileModification).filter(FileModification.execution_run_id == run.id).all()
    ]
    gates = evaluate_quality_gates(
        tests_passed=bool(last_test.passed if last_test else False),
        lint_passed=None,
        modified_files=list(set(files)),
        critical_unwaived_findings=crit_unwaived,
        repair_count=run.repair_count,
        max_repair_attempts=run.max_repair_attempts,
    )
    run.quality_gates = gates
    db.commit()
    write_audit_log(db, "finding.waive", "finding", finding.id, ws.id, current_user.id, {"reason": payload.reason})
    return {"id": finding.id, "waived": True, "quality_gates": gates}


@api_router.post("/tasks/{task_id}/pull-request")
def create_pull_request(
    task_id: str,
    payload: PullRequestCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ws = get_default_workspace(current_user, db)
    task = db.query(Task).filter(Task.id == task_id, Task.workspace_id == ws.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    if task.status != "completed":
        raise HTTPException(status_code=409, detail="Task must be approved and completed before creating a PR.")
    repo = db.query(Repository).filter(Repository.id == task.repository_id).first()
    run = (
        db.query(ExecutionRun)
        .filter(ExecutionRun.task_id == task.id)
        .order_by(ExecutionRun.run_number.desc())
        .first()
    )
    if not repo or not run or not run.workspace_path:
        raise HTTPException(status_code=400, detail="Task workspace is unavailable.")

    branch_raw = payload.branch_name or f"devflow/{task.id[:8]}"
    protected = repo.config.protected_branches if repo.config else ["main", "master"]
    try:
        branch_name = validate_branch_name(branch_raw, protected)
    except SecurityPolicyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    title = payload.title or f"[DevFlow AI] {task.title}"
    body = (
        f"## Summary\n{task.description}\n\n"
        f"## Outcome\n`{task.outcome_classification}`\n\n"
        f"## Execution\n- Repair attempts: {run.repair_count}\n- Sandbox mode: `{run.sandbox_mode}`\n"
        f"- Total tokens: {task.total_tokens}\n- Estimated cost: ${task.total_cost_usd:.4f}\n"
    )
    commit_sha = None
    pr_url = None
    pr_number = None
    status_str = "local_branch_created"
    err_msg = None

    try:
        commit_sha = create_branch_and_commit(
            Path(run.workspace_path),
            branch_name,
            title,
            protected_branches=protected,
        )
        task.working_branch = branch_name
        token = decrypt_secret(ws.github_token_enc) or get_settings().github_token
        if repo.source_type == "github" and repo.github_full_name:
            if not token:
                raise ValueError("GitHub token not configured in Workspace Settings; local commit preserved.")
            gh = GitHubClient(token)
            user_data = gh.get_authenticated_user()
            user_login = user_data["login"]

            target_full_name = repo.github_full_name.strip().strip("/")
            repo_meta = gh.try_get_repository(target_full_name)
            can_push = bool(
                repo_meta
                and (
                    (repo_meta.get("owner") or {}).get("login", "").lower() == user_login.lower()
                    or (repo_meta.get("permissions") or {}).get("push", False)
                )
            )
            if not can_push:
                repo_name = target_full_name.split("/")[-1]
                fork_full_name = f"{user_login}/{repo_name}"
                if gh.try_get_repository(fork_full_name) is None:
                    if repo_meta is not None:
                        gh.fork_repository(target_full_name)
                    else:
                        gh.create_repository(
                            repo_name,
                            private=True,
                            description=f"Created automatically by DevFlow AI for task: {task.title[:120]}",
                        )
                    gh.wait_for_repository(fork_full_name)
                target_full_name = fork_full_name

            target_remote_url = f"https://github.com/{target_full_name}.git"
            push_branch_to_github(
                Path(run.workspace_path),
                remote_url=target_remote_url,
                branch_name=branch_name,
                github_token=token,
                protected_branches=protected,
            )
            pr_data = gh.create_pull_request(
                target_full_name,
                title=title,
                body=body,
                head_branch=branch_name,
                base_branch=task.base_branch,
            )
            pr_url = pr_data.get("html_url")
            pr_number = pr_data.get("number")
            status_str = "open"
        elif repo.source_type == "local" and token:
            gh = GitHubClient(token)
            user_login = gh.get_authenticated_user()["login"]
            slug_name = re.sub(r"[^a-zA-Z0-9._-]+", "-", repo.name.strip()).strip("-") or f"devflow-{task.id[:8]}"
            target_full_name = f"{user_login}/{slug_name}"
            if gh.try_get_repository(target_full_name) is None:
                gh.create_repository(
                    slug_name,
                    private=True,
                    description=f"Created automatically by DevFlow AI from local repo '{repo.name}'.",
                )
                gh.wait_for_repository(target_full_name)
            target_remote_url = f"https://github.com/{target_full_name}.git"
            push_branch_to_github(
                Path(run.workspace_path),
                remote_url=target_remote_url,
                branch_name=branch_name,
                github_token=token,
                protected_branches=protected,
            )
            pr_url = f"https://github.com/{target_full_name}/tree/{branch_name}"
            status_str = "branch_pushed"
    except Exception as exc:
        err_msg = str(exc)
        status_str = "failed_preserved_locally"

    pr_row = GitHubPullRequest(
        task_id=task.id,
        repository_id=repo.id,
        branch_name=branch_name,
        base_branch=task.base_branch,
        pr_number=pr_number,
        pr_url=pr_url,
        title=title,
        body=body,
        status=status_str,
        commit_sha=commit_sha,
        error_message=err_msg,
    )
    db.add(pr_row)
    db.commit()
    db.refresh(pr_row)
    write_audit_log(db, "pr.create", "pull_request", pr_row.id, ws.id, current_user.id, {"status": status_str})
    return {
        "id": pr_row.id,
        "branch_name": pr_row.branch_name,
        "commit_sha": pr_row.commit_sha,
        "pr_url": pr_row.pr_url,
        "pr_number": pr_row.pr_number,
        "status": pr_row.status,
        "error_message": pr_row.error_message,
    }


# ==================== ANALYTICS ====================
@api_router.get("/analytics/overview")
def analytics_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ws = get_default_workspace(current_user, db)
    repo_count = db.query(Repository).filter(Repository.workspace_id == ws.id).count()
    tasks = db.query(Task).filter(Task.workspace_id == ws.id).all()

    total_tasks = len(tasks)
    active = sum(1 for t in tasks if t.status in {"queued", "running", "awaiting_plan_approval", "awaiting_final_approval"})
    completed = sum(1 for t in tasks if t.status == "completed")
    failed = sum(1 for t in tasks if t.status in {"failed", "rejected", "cancelled"})
    success_rate = round((completed / total_tasks) * 100, 1) if total_tasks > 0 else 0.0

    durations = [
        (t.completed_at - t.started_at).total_seconds()
        for t in tasks
        if t.started_at and t.completed_at and t.completed_at >= t.started_at
    ]
    avg_completion_seconds = round(sum(durations) / len(durations), 1) if durations else 0.0
    total_cost = round(sum(t.total_cost_usd or 0.0 for t in tasks), 4)
    avg_cost = round(total_cost / total_tasks, 4) if total_tasks > 0 else 0.0

    # Breakdown by task type
    by_type_map: dict[str, dict[str, int]] = {}
    for t in tasks:
        bucket = by_type_map.setdefault(t.task_type, {"total": 0, "completed": 0, "failed": 0})
        bucket["total"] += 1
        if t.status == "completed":
            bucket["completed"] += 1
        elif t.status in {"failed", "rejected", "cancelled"}:
            bucket["failed"] += 1

    by_type = [
        {
            "task_type": k,
            "total": v["total"],
            "completed": v["completed"],
            "failed": v["failed"],
            "success_rate": round((v["completed"] / v["total"]) * 100, 1) if v["total"] else 0.0,
        }
        for k, v in by_type_map.items()
    ]

    # Real test & repair stats from persisted runs
    task_ids = [t.id for t in tasks]
    runs = db.query(ExecutionRun).filter(ExecutionRun.task_id.in_(task_ids)).all() if task_ids else []
    run_ids = [r.id for r in runs]
    tests = db.query(TestExecution).filter(TestExecution.execution_run_id.in_(run_ids)).all() if run_ids else []
    repairs = db.query(RepairAttempt).filter(RepairAttempt.execution_run_id.in_(run_ids)).all() if run_ids else []

    test_pass_rate = (
        round((sum(1 for t in tests if t.passed) / len(tests)) * 100, 1) if tests else 0.0
    )
    repair_success_rate = (
        round((sum(1 for r in repairs if r.resolved) / len(repairs)) * 100, 1) if repairs else 0.0
    )
    avg_repairs = round(sum(r.repair_count for r in runs) / len(runs), 2) if runs else 0.0

    failure_cats: dict[str, int] = {}
    for t in tests:
        if t.failure_category:
            failure_cats[t.failure_category] = failure_cats.get(t.failure_category, 0) + 1

    recent_audit = [
        {
            "id": a.id,
            "action": a.action,
            "resource_type": a.resource_type,
            "resource_id": a.resource_id,
            "created_at": a.created_at.isoformat(),
        }
        for a in db.query(AuditLog)
        .filter(AuditLog.workspace_id == ws.id)
        .order_by(AuditLog.created_at.desc())
        .limit(15)
        .all()
    ]

    return {
        "repositories_connected": repo_count,
        "total_tasks": total_tasks,
        "active_tasks": active,
        "completed_tasks": completed,
        "failed_tasks": failed,
        "success_rate": success_rate,
        "avg_completion_seconds": avg_completion_seconds,
        "total_cost_usd": total_cost,
        "avg_cost_per_task_usd": avg_cost,
        "test_pass_rate": test_pass_rate,
        "repair_success_rate": repair_success_rate,
        "avg_repair_attempts": avg_repairs,
        "by_task_type": by_type,
        "failure_categories": [{"category": k, "count": v} for k, v in failure_cats.items()],
        "recent_activity": recent_audit,
        "recent_tasks": [TaskResponse.model_validate(t).model_dump(mode="json") for t in sorted(tasks, key=lambda x: x.created_at, reverse=True)[:8]],
    }


# ==================== BENCHMARKS ====================
@api_router.get("/benchmarks")
def list_benchmarks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    ws = get_default_workspace(current_user, db)
    rows = db.query(BenchmarkRun).filter(BenchmarkRun.workspace_id == ws.id).order_by(BenchmarkRun.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "model_name": r.model_name,
            "total_cases": r.total_cases,
            "passed_cases": r.passed_cases,
            "failed_cases": r.failed_cases,
            "completion_rate": r.completion_rate,
            "avg_cost_usd": r.avg_cost_usd,
            "avg_duration_ms": r.avg_duration_ms,
            "results": r.results,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
