# DevFlow AI — Product & Architecture Specification

## 1. Philosophy
**AI proposes and implements. Deterministic systems validate. AI learns from failure. Humans retain control over consequential actions.**

DevFlow AI is an autonomous software engineering platform that takes a repository and a software engineering task (bug report, feature request, refactor, performance, or test coverage task) and executes a stateful, persistent, resumable engineering workflow with isolated sandbox execution, self-repair, independent code review, deterministic quality gates, and human-in-the-loop approval before creating a GitHub branch/PR.

## 2. Monorepo Structure

```text
AgentBench/
├── apps/
│   └── web/                      # Next.js (App Router, TypeScript, Tailwind, React Flow, Recharts, TanStack Query)
├── services/
│   └── api/                      # FastAPI backend + background worker + LangGraph engine
│       ├── app/
│       │   ├── api/              # Versioned REST routers (auth, workspaces, repos, tasks, executions, approvals, analytics, benchmarks, health)
│       │   ├── core/             # Settings, security (JWT/argon2/Fernet encryption), DB session, logging
│       │   ├── models/           # SQLAlchemy 2.x ORM models (UUID PKs, FKs, indexes, timestamps)
│       │   ├── schemas/          # Pydantic v2 request/response & structured LLM schemas
│       │   ├── services/         # Auth, repository intelligence, diff/patch, Git/GitHub, analytics, approval
│       │   ├── agents/           # LiteLLM client + Issue Analyzer, Planner, Coder, Tester, Repair, Reviewer
│       │   ├── workflows/        # LangGraph persistent state machine + checkpointer + runner
│       │   ├── tools/            # Guarded workspace file/search/git tools (path traversal protection)
│       │   ├── sandbox/          # Isolated execution sandbox (Docker + restricted subprocess fallback for local dev without Docker daemon)
│       │   ├── integrations/     # GitHub REST API client
│       │   ├── observability/    # Structured JSON logging + optional LangFuse tracer
│       │   ├── security/         # Policy engine, command allowlist, prompt injection defenses, rate limiting
│       │   └── evaluations/      # Reproducible benchmark runner & scoring
│       ├── migrations/           # Alembic migrations
│       └── tests/                # Pytest test suite (unit + integration)
├── infra/
│   ├── docker/                   # Dockerfiles (API, Web, Sandbox runner image)
│   └── scripts/                  # Helper scripts
├── docs/                         # Architecture, security, API, setup, workflow, evaluation, dev-log
├── benchmarks/                   # Real runnable mini-repo benchmark fixtures & task definitions
├── .github/workflows/ci.yml      # GitHub Actions CI pipeline
├── docker-compose.yml            # PostgreSQL, Redis, API, Worker, Web
├── .env.example
└── README.md
```

## 3. Core Architectural Decisions

1. **Unified Multi-Provider LLM Layer (`services/api/app/agents/llm.py`)**: Uses LiteLLM with per-role model configuration (`planning`, `coding`, `testing`, `repair`, `review`). Encrypted per-workspace API keys stored with Fernet symmetric encryption at rest (never returned to frontend).
2. **Stateful Workflow (`services/api/app/workflows/`)**: Implemented with **LangGraph** `StateGraph` and typed `WorkflowState`. Every node transition writes a `WorkflowCheckpoint` row to PostgreSQL (or SQLite in local dev tests) so execution is resumable, cancellable, and inspectable.
3. **Human-in-the-Loop Gates**: Configurable approval policies (`planning_approval`, `code_modification_approval`, `final_patch_approval`, `pr_creation_approval`). The graph cleanly pauses at `awaiting_plan_approval` and `awaiting_final_approval` and resumes when a human approves/rejects via the API.
4. **Isolated Sandbox Execution (`services/api/app/sandbox/`)**:
   - Primary backend: Docker container (`--network none`, `--read-only` rootfs with writable `/workspace` mount, memory/CPU limits, `--user` non-root, hard timeout, clean removal, no Docker socket, no host credentials).
   - Controlled local fallback: When Docker daemon is unavailable in local dev, runs only allowlisted test/lint commands inside an isolated temp copy with stripped environment variables (`env -i` equivalent), hard timeouts, and strict policy enforcement — clearly flagged in execution metadata as `sandbox_mode: "restricted_local"` vs `"docker"`.
5. **Deterministic Quality Gates**: Evaluates real test pass status, lint pass status, unexpected file modification checks, critical review findings blocker, and retry limit status before allowing completion.
6. **Database Compatibility**: Uses SQLAlchemy 2.x with portable UUID/JSON types so production runs on PostgreSQL + Redis + Celery/RQ, and local dev/CI tests can run cleanly with PostgreSQL (Docker Compose) or SQLite (zero-dependency unit/integration verification).
7. **Frontend**: Next.js App Router, dark-theme developer UI, React Flow real-time workflow graph fed by actual backend checkpoint state, Recharts analytics fed by persisted DB records, side-by-side diff viewer (with syntax highlighting & Monaco Editor support), and full auth + workspace/settings management.
