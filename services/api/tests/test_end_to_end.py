from __future__ import annotations

import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from app.agents.llm import LLMCallResult
from app.core.database import get_session_factory, init_db, reset_db_engine
from app.core.security import encrypt_secret
from app.main import create_app
from app.models import CodeReviewFinding, ExecutionRun, RepairAttempt, Task, TestExecution
from app.sandbox.runner import SandboxRunner
from app.schemas import (
    CodeReviewOutput,
    CodingOutput,
    FileEdit,
    IssueAnalysisOutput,
    PlanOutput,
    ProposedModification,
    RepairOutput,
    ReviewFindingOutput,
)
from app.workflows.runner import DevFlowWorkflowEngine


class FakeTestLLMGateway:
    """Test-only deterministic LLM double verifying real LangGraph orchestration, sandbox, self-repair, and review blocking."""

    def __init__(self):
        self.calls: list[str] = []

    def call_structured(self, *, role: str, model: str, system_prompt: str, user_prompt: str, response_schema, temperature: float = 0.1):
        self.calls.append(role)
        if role == "issue_analysis":
            parsed = IssueAnalysisOutput(
                summary="Off-by-one bug in paginate()",
                complexity="low",
                extracted_criteria=["page=1 returns items starting at index 0"],
                likely_files=["pagination.py"],
            )
        elif role == "planning":
            parsed = PlanOutput(
                goal="Fix start index calculation in paginate()",
                acceptance_criteria=["page=1 starts at 0"],
                relevant_files=["pagination.py"],
                proposed_modifications=[
                    ProposedModification(file_path="pagination.py", action="modify", description="Remove +1 offset")
                ],
                implementation_steps=["Change start = (page - 1) * page_size + 1 to start = (page - 1) * page_size"],
                test_strategy="Run pytest -q",
            )
        elif role == "coding":
            # Intentionally leave the off-by-one bug so the FIRST sandbox run genuinely fails!
            parsed = CodingOutput(
                summary="Initial edit attempt",
                edits=[
                    FileEdit(
                        file_path="pagination.py",
                        action="modify",
                        content=(
                            "def paginate(items: list, page: int = 1, page_size: int = 10) -> list:\n"
                            "    if page < 1 or page_size < 1:\n"
                            "        raise ValueError('page and page_size must be positive integers')\n"
                            "    start = (page - 1) * page_size + 1\n"
                            "    return items[start:start + page_size]\n"
                        ),
                        rationale="Attempted refactor",
                    )
                ],
            )
        elif role == "testing":
            parsed = CodingOutput(summary="Existing tests already cover pagination.", edits=[])
        elif role == "repair":
            # Now actually fix the bug!
            parsed = RepairOutput(
                failure_category="assertion_failure",
                root_cause_diagnosis="start offset still added +1 causing index 0 to be skipped.",
                repair_plan="Remove +1 from start index calculation.",
                edits=[
                    FileEdit(
                        file_path="pagination.py",
                        action="modify",
                        content=(
                            "def paginate(items: list, page: int = 1, page_size: int = 10) -> list:\n"
                            "    if page < 1 or page_size < 1:\n"
                            "        raise ValueError('page and page_size must be positive integers')\n"
                            "    start = (page - 1) * page_size\n"
                            "    return items[start:start + page_size]\n"
                        ),
                        rationale="Fix off-by-one start index",
                    )
                ],
                should_abort=False,
            )
        elif role == "review":
            # Produce a critical finding to verify deterministic blocking & waiver flow!
            parsed = CodeReviewOutput(
                overall_assessment="Logic fix verified by tests, flagging sample critical review finding.",
                approved=False,
                regression_risk="low",
                findings=[
                    ReviewFindingOutput(
                        severity="critical",
                        category="security",
                        file_path="pagination.py",
                        line_number=1,
                        description="Simulated critical finding for policy enforcement test.",
                    )
                ],
            )
        else:
            raise AssertionError(f"Unexpected role: {role}")

        return LLMCallResult(
            parsed=parsed,
            model=model,
            prompt_tokens=100,
            completion_tokens=80,
            total_tokens=180,
            cost_usd=0.001,
            latency_ms=10,
        )


def test_sandbox_executes_real_sample_repo(tmp_path: Path):
    sample_src = Path(__file__).resolve().parents[3] / "benchmarks" / "sample_repo"
    dst = tmp_path / "repo"
    shutil.copytree(sample_src, dst)
    runner = SandboxRunner()
    runner.settings.sandbox_mode = "restricted_local"
    res = runner.run_command(dst, "pytest -q")
    assert res.exit_code != 0
    assert res.passed is False
    assert res.tests_failed >= 1
    assert res.failure_category == "assertion_failure"


def test_full_end_to_end_workflow_with_self_repair_and_review_blocker(tmp_path: Path):
    db_file = tmp_path / "test_devflow.db"
    reset_db_engine(f"sqlite:///{db_file}")
    init_db()

    app = create_app()
    client = TestClient(app)

    # 1. Health check
    assert client.get("/api/v1/health").status_code == 200

    # 2. Register user & verify encrypted keys are masked
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "dev@example.com", "password": "strongpassword123", "full_name": "Dev User"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    ws_upd = client.put(
        "/api/v1/workspaces/current",
        headers=headers,
        json={"openai_api_key": "sk-testsecretkey1234567890"},
    )
    assert ws_upd.status_code == 200
    assert ws_upd.json()["has_openai_key"] is True
    assert "testsecretkey" not in str(ws_upd.json())

    # 3. Connect local benchmark repository
    sample_src = Path(__file__).resolve().parents[3] / "benchmarks" / "sample_repo"
    local_repo = tmp_path / "sample_repo"
    shutil.copytree(sample_src, local_repo)

    repo_resp = client.post(
        "/api/v1/repositories",
        headers=headers,
        json={
            "name": "sample-pagination",
            "source_type": "local",
            "local_path": str(local_repo),
            "test_command": "pytest -q",
        },
    )
    assert repo_resp.status_code == 201
    repo_id = repo_resp.json()["id"]
    assert repo_resp.json()["primary_language"] == "Python"

    # 4. Create task with auto_start=False, then execute via real LangGraph engine
    task_resp = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "repository_id": repo_id,
            "title": "Fix off-by-one error in paginate()",
            "description": "paginate() skips index 0 on page 1.",
            "task_type": "bug_fix",
            "auto_start": False,
        },
    )
    assert task_resp.status_code == 201
    task_id = task_resp.json()["id"]

    fake_llm = FakeTestLLMGateway()
    engine = DevFlowWorkflowEngine(llm_override=fake_llm)  # type: ignore[arg-type]
    engine.sandbox.settings.sandbox_mode = "restricted_local"
    engine.run(task_id=task_id)

    # Should pause at plan approval!
    detail = client.get(f"/api/v1/tasks/{task_id}", headers=headers).json()
    assert detail["task"]["status"] == "awaiting_plan_approval"
    assert detail["plan"] is not None

    # 5. Resume from code_implementation after plan approval
    engine.run(task_id=task_id, run_id=detail["run"]["id"], resume_from="code_implementation")

    detail2 = client.get(f"/api/v1/tasks/{task_id}", headers=headers).json()
    assert detail2["task"]["status"] == "awaiting_final_approval"
    # Verify real failure -> repair -> pass happened!
    assert len(detail2["tests"]) == 2
    assert detail2["tests"][0]["passed"] is False
    assert detail2["tests"][1]["passed"] is True
    assert len(detail2["repairs"]) == 1
    assert detail2["repairs"][0]["resolved"] is True

    # 6. Verify critical finding blocks approval until waived
    blocked = client.post(
        f"/api/v1/tasks/{task_id}/approve-final",
        headers=headers,
        json={"decision": "approved"},
    )
    assert blocked.status_code == 409

    finding_id = detail2["findings"][0]["id"]
    waive = client.post(
        f"/api/v1/findings/{finding_id}/waive",
        headers=headers,
        json={"reason": "Accepted after manual verification in test."},
    )
    assert waive.status_code == 200
    assert waive.json()["quality_gates"]["passed"] is True

    approved = client.post(
        f"/api/v1/tasks/{task_id}/approve-final",
        headers=headers,
        json={"decision": "approved"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "completed"

    # 7. Verify analytics reflect real persisted metrics
    overview = client.get("/api/v1/analytics/overview", headers=headers).json()
    assert overview["total_tasks"] == 1
    assert overview["completed_tasks"] == 1
    assert overview["repair_success_rate"] == 100.0
    assert overview["test_pass_rate"] == 50.0
