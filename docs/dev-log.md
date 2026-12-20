# DevFlow AI — Engineering & Development Log

This log documents architectural decisions, verification results, and remaining external setup items.

## Completed Phases
1. **Architecture & Security Design**: Created `docs/architecture.md`, `docs/security.md`, and `docs/evaluation.md`.
2. **Backend Core, Auth & Persistence (`services/api/app/`)**:
   - FastAPI app with CORS, rate limiting, request-size limits, security headers, and structured JSON logging with secret redaction (`app/observability/logging.py`).
   - SQLAlchemy 2.x schema covering Users, Workspaces, Repositories, RepositoryConfigs, Tasks, TaskSpecifications, ExecutionRuns, WorkflowCheckpoints, AgentMessages, Plans, FileModifications, TestExecutions, RepairAttempts, CodeReviewFindings, ApprovalRecords, GitHubPullRequests, LLMUsageRecords, AuditLogs, and BenchmarkRuns.
   - PBKDF2-SHA256 password hashing, JWT auth, and Fernet encryption at rest for OpenAI/Anthropic/GitHub keys (masked in all API responses).
   - Alembic config and migration env (`services/api/alembic.ini`, `services/api/migrations/env.py`).
3. **Repository Intelligence & Guarded Tools**:
   - `RepoIndexer` with language/framework/test detection, Python AST symbol extraction, text search, and token-budgeted context selection.
   - `WorkspaceTools` enforcing strict workspace path isolation (`resolve_safe_path`), blocking traversal, `.git`, and `.env` writes.
   - `GitHubClient` least-privilege REST API client and protected-branch enforcement (`validate_branch_name`).
4. **LangGraph Workflow, Agents, Sandbox & Self-Repair**:
   - Unified `LLMGateway` (LiteLLM) with per-role configurable models and structured Pydantic output validation.
   - Specialized agents: Issue Analyzer, Planner, Coding Agent, Test Generation Agent, Self-Repair Agent, and Independent Code Reviewer.
   - `DevFlowWorkflowEngine` implemented with LangGraph `StateGraph`, full DB checkpointing, human-in-the-loop pause/resume at `plan_approval` and `final_approval`, cancellation, and bounded self-repair retries.
   - `SandboxRunner` supporting isolated Docker execution (`--network none`, memory/CPU/PID limits, `--cap-drop ALL`) with a stripped-env `restricted_local` fallback for local dev without a Docker daemon.
   - Deterministic quality gates blocking completion on unwaived critical review findings.
5. **Frontend (`apps/web/`)**:
   - Next.js 14 App Router + TypeScript + Tailwind dark-theme UI with real Auth, Dashboard, Repositories, New Task, Task Execution (React Flow graph, Agent timeline, Plan approval, Sandbox logs, Review findings + Waive, Quality Gates, Diff viewer, Patch download, PR action), Analytics (Recharts), and Workspace Settings.
6. **Infra, CI & Benchmarks**:
   - `docker-compose.yml`, `infra/docker/Dockerfile.api`, `infra/docker/Dockerfile.web`, `.env.example`, `.github/workflows/ci.yml`.
   - Real failing benchmark repo (`benchmarks/sample_repo`) and `benchmarks/tasks.json`.

## Verification Performed
- `python -m compileall -q services/api/app services/api/tests benchmarks/sample_repo` → **exit 0** (no syntax errors).
- Deterministic stdlib checks verifying `resolve_safe_path`, `validate_command`, `validate_branch_name`, `RepoIndexer`, and `evaluate_quality_gates` → **ALL_STDLIB_CHECKS_PASSED** (`blocked=5`, `symbols=3`).

## Remaining Steps Requiring Network / External Credentials
- Installing Python packages (`pip install -e ".[dev]"`) and running `pytest -v` (requires network access outside the sandbox).
- Installing Node packages (`npm install && npm run build`) inside `apps/web/` (requires network access).
- Configuring live OpenAI / Anthropic / GitHub credentials in `.env` or Workspace Settings to execute end-to-end tasks against real LLMs and create live GitHub pull requests.
- Running `docker compose up --build` to launch the full PostgreSQL + Redis + API + Web stack.
