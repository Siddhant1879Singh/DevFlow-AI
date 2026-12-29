<div align="center">

# DevFlow AI

### Turn GitHub issues into reviewable code changes—with an engineer still in control.

**An autonomous software-engineering agent that understands a repository, plans a task, edits code in an isolated workspace, runs tests, repairs failures, and prepares a branch or PR for human review.**

[Architecture](docs/architecture.md) · [Security Model](docs/security.md) · [Development Log](docs/dev-log.md)

</div>

---

## The idea in 10 seconds

Give DevFlow a codebase and an engineering task. It works through a supervised development loop instead of returning a one-shot code snippet.

**Understand → Plan → Approve → Implement → Test → Repair → Review → Human-approved PR**

| What DevFlow does | Why it matters |
|---|---|
| Inspects and indexes a repository | Changes are made with codebase context |
| Builds a structured implementation plan | Work is reviewable before execution |
| Edits inside an isolated workspace | Keeps agent changes away from the original working tree |
| Runs tests and attempts bounded repair | Uses execution feedback instead of trusting generated code |
| Performs an independent code review and quality gates | Flags risky changes before delivery |
| Prepares a branch / PR after human approval | People retain control over consequential actions |

## How it works

1. **Connect a repository** — GitHub or local Git, then inspect files and scan for errors.
2. **Describe the task** — add requirements and acceptance criteria; choose supervised or autonomous execution.
3. **Review the plan** — approve the proposed approach before implementation.
4. **Run the engineering loop** — generate edits, execute sandboxed tests, and use bounded repair attempts when tests fail.
5. **Inspect the result** — review diffs, test output, repair history, and independent review findings.
6. **Approve delivery** — create a working branch or PR only after explicit human approval.

## Built around controlled autonomy

- **LangGraph workflow** with persisted checkpoints and visible task progress
- **SandboxRunner** using Docker isolation with a restricted local fallback
- **Independent review** with critical-severity blocking and an explicit waiver flow
- **Deterministic quality gates** around generated changes
- **Multi-provider LLM gateway** through LiteLLM
- **GitHub REST integration** for repository and PR workflows
- **Workspace credential handling** with encrypted provider and GitHub credentials
- **Real-time workflow graph, diff viewer, test logs, and repair history**
- **Persisted analytics** based on recorded execution metrics, not invented dashboard numbers

## Architecture at a glance

| Layer | Responsibility |
|---|---|
| Next.js dashboard | Repository onboarding, task setup, workflow graph, diffs, logs, analytics |
| FastAPI service | API, auth, task orchestration, persisted state, repository operations |
| LangGraph | Stateful development workflow and checkpointed execution |
| LiteLLM | Provider abstraction for model calls |
| SandboxRunner | Isolated code execution and test feedback |
| PostgreSQL + Redis | Durable application data and supporting runtime services |
| GitHub API | Repository integration and approved delivery workflow |

## Try it with the included benchmark repositories

The repo includes runnable fixtures so you can test the workflow without starting with an external codebase.

| Fixture | Task | What it demonstrates |
|---|---|---|
| [sample_repo](benchmarks/sample_repo) | Pagination off-by-one fix | Small, focused bug repair |
| [order_service](benchmarks/order_service) | Multi-file order/pricing bugfix | Cross-module changes and test-driven feedback |

Connect a fixture as a **Local Git Repository**, run **Scan for Errors**, and submit its matching task from [benchmarks/tasks.json](benchmarks/tasks.json).

## Quick start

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

Open **http://localhost:3000**, create an account, configure your model-provider and GitHub credentials in Settings, connect a repository, and submit a task.

### Docker Compose
```bash
cp .env.example .env
docker compose up --build
```

## Stack

**Web:** Next.js 14 · TypeScript · Tailwind CSS · React Flow  
**API:** FastAPI · Pydantic v2 · SQLAlchemy · Alembic  
**Agent orchestration:** LangGraph · LiteLLM  
**Execution & integrations:** Docker sandbox · GitHub REST API  
**Infrastructure:** PostgreSQL · Redis · Docker Compose · GitHub Actions

<details>
<summary><strong>Repository map</strong></summary>

- <code>apps/web/</code> — dashboard and task workflow UI
- <code>services/api/</code> — API, orchestration, sandbox runner, GitHub integration
- <code>benchmarks/</code> — sample repositories and task definitions
- <code>infra/docker/</code> — container infrastructure
- <code>docs/</code> — architecture, security threat model, development log
- <code>.github/workflows/ci.yml</code> — backend tests and frontend build

</details>

<details>
<summary><strong>Engineering principles & current boundaries</strong></summary>

- AI proposes and implements; deterministic systems validate; humans approve consequential delivery.
- Test results and repository changes are the evidence—not a fluent model response.
- Repair attempts are bounded to avoid uncontrolled loops.
- A local sandbox fallback is more restricted than Docker isolation; treat execution configuration as a security boundary.
- Review the [security threat model](docs/security.md) before exposing the service to untrusted repositories or users.

</details>

---

**DevFlow AI is an engineering workflow, not just a code generator:** it aims to make agent-written changes testable, inspectable, and reviewable.
