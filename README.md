# DevFlow AI

**Autonomous AI Software Engineering Platform**

> **AI proposes and implements. Deterministic systems validate. AI learns from failure. Humans retain control over consequential actions.**

DevFlow AI is a production-oriented monorepo that takes a repository (GitHub or local Git) and an engineering task, inspects the codebase, produces a structured plan, waits for human approval, implements edits inside an isolated workspace, generates/updates tests, runs them inside a sandbox, attempts bounded self-repair on failure, performs an independent code review, enforces deterministic quality gates, and creates a working branch/PR after explicit human approval.

## Architecture Overview

- **`apps/web/`**: Next.js 14 (App Router, strict TypeScript, Tailwind CSS) developer dashboard featuring:
  - Real authentication & workspace settings (encrypted per-workspace OpenAI, Anthropic, and GitHub credentials)
  - Repository onboarding & indexing
  - Task creation & supervised/autonomous execution modes
  - Real-time **React Flow** workflow graph driven by backend checkpoints
  - Side-by-side / unified diff viewer, sandbox test output, repair attempt history
  - Independent code review findings with deterministic critical-severity blocking & waiver flow
  - **Recharts** analytics computed strictly from persisted database metrics
- **`services/api/`**: FastAPI + Pydantic v2 + SQLAlchemy 2.x + Alembic + **LangGraph** state machine + **LiteLLM** multi-provider gateway + **SandboxRunner** (Docker isolation with restricted local fallback) + **GitHub REST API** integration + structured JSON logging with secret redaction + optional **LangFuse** tracing.
- **`benchmarks/`**: Real runnable sample repository fixture (`sample_repo`) with a real pagination off-by-one bug and test suite.
- **`infra/docker/` & `docker-compose.yml`**: Full PostgreSQL + Redis + API + Web stack.
- **`.github/workflows/ci.yml`**: Automated backend `pytest` + frontend `next build` CI.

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

Open `http://localhost:3000`, create an account, configure your OpenAI / Anthropic / GitHub keys in **Settings**, connect a repository (e.g., `benchmarks/sample_repo`), and submit your first task.

### Docker Compose (Production-style Stack)
```bash
cp .env.example .env
docker compose up --build
```

## Documentation
- [Architecture](docs/architecture.md)
- [Security Threat Model](docs/security.md)
- [Development Log](docs/dev-log.md)
