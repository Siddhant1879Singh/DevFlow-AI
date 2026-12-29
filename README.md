<div align="center">

# DevFlow AI

### Turn GitHub issues into reviewable code changes—with an engineer still in control.

</div>

## The project in brief

DevFlow AI is an autonomous software-engineering agent that understands a repository, plans a task, edits code in an isolated workspace, runs tests, repairs failures, and prepares a branch or pull request for human review.

Give it a codebase and an engineering task. It follows a supervised development loop rather than returning a one-shot code snippet.

**Understand → Plan → Approve → Implement → Test → Repair → Review → Human-approved PR**

---

## Full technical documentation

**Autonomous AI Software Engineering Platform**

> **AI proposes and implements. Deterministic systems validate. AI learns from failure. Humans retain control over consequential actions.**

DevFlow AI is a production-oriented monorepo that takes a repository (GitHub or local Git) and an engineering task, inspects the codebase, produces a structured plan, waits for human approval, implements edits inside an isolated workspace, generates/updates tests, runs them inside a sandbox, attempts bounded self-repair on failure, performs an independent code review, enforces deterministic quality gates, and creates a working branch/PR after explicit human approval.

## Architecture Overview

- **`apps/web/`**: Next.js 14 (App Router, strict TypeScript, Tailwind CSS) developer dashboard featuring:
  - Real authentication & workspace settings (encrypted per-workspace OpenAI, Anthropic, and GitHub credentials)
  - Repository onboarding, indexing, file browser (`RepoBrowser`), and one-click **Scan for Errors** (`POST /repositories/{id}/scan`)
  - Task creation & supervised/autonomous execution modes with acceptance criteria
  - Real-time **React Flow** workflow graph driven by backend checkpoints
  - Side-by-side / unified diff viewer, authenticated patch download (`devflow-<id>.patch`), sandbox test output, and repair attempt history
  - Independent code review findings with deterministic critical-severity blocking & waiver flow
  - **Recharts** analytics computed strictly from persisted database metrics
- **`services/api/`**: FastAPI + Pydantic v2 + SQLAlchemy 2.x + Alembic + **LangGraph** state machine + **LiteLLM** multi-provider gateway + **SandboxRunner** (Docker isolation with restricted local fallback) + **GitHub REST API** integration + structured JSON logging with secret redaction + optional **LangFuse** tracing.
- **`benchmarks/`**: Runnable sample repository fixtures and benchmark suite definition ([`tasks.json`](benchmarks/tasks.json)).
- **`infra/docker/` & `docker-compose.yml`**: Full PostgreSQL + Redis + API + Web stack.
- **`.github/workflows/ci.yml`**: Automated backend `pytest` + frontend `next build` CI.

## Benchmarks

| Benchmark | Difficulty | Modules | Tests | What It Tests |
| --- | --- | --- | --- | --- |
| [`benchmarks/sample_repo`](benchmarks/sample_repo) | Easy | 2 files | 2 tests | Single-line pagination off-by-one bug (`paginate()`) |
| [`benchmarks/order_service`](benchmarks/order_service) | Medium | 6 files | 9 tests (5 passing, 4 failing) | Multi-file bugfix across `inventory.py` (stock boundary), `discounts.py` (`max_discount` cap & fixed discount clamping), and `pricing.py` (post-discount shipping threshold) |

You can connect either directory as a **Local Git Repository** in the dashboard using `pytest -q`, run **Scan for Errors** to verify detection, and submit the matching task from [`benchmarks/tasks.json`](benchmarks/tasks.json).

## Quick Start (Local Development)

### Backend
```bash
cd services/api
python -m pip install -e ".[dev]"
pytest -v
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd apps/web
npm install
npm run dev
```

Open `http://localhost:3000`, create an account, configure your OpenAI / Anthropic / GitHub keys in **Settings**, connect a repository (e.g., `benchmarks/order_service`), and submit your first task.

### Docker Compose (Production-style Stack)
```bash
cp .env.example .env
docker compose up --build
```

## Documentation
- [Architecture](docs/architecture.md)
- [Security Threat Model](docs/security.md)
- [Development Log](docs/dev-log.md)
