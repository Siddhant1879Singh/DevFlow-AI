# DevFlow AI — Evaluation & Benchmark Runner

`benchmarks/sample_repo` contains a real, reproducible failing Python repository (`pagination.py` skips index 0 on page 1, verified by `test_pagination.py`).

## Running Verification Tests
```bash
cd services/api
pytest -v
```

The end-to-end test suite executes:
1. Security policy enforcement (path traversal, `.git`/`.env` protection, command allowlist, shell injection blocking, protected branch enforcement).
2. Repository intelligence indexing (language, framework, test framework, AST symbol extraction, text search).
3. Real sandbox execution against `benchmarks/sample_repo` confirming genuine failure detection and exit code parsing.
4. Full LangGraph workflow with human plan-approval pause/resume, genuine failure -> bounded self-repair -> passing re-run, deterministic critical review finding blocking, explicit waiver re-evaluation, final human approval, and real persisted analytics verification.
