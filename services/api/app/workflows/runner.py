from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agents.llm import LLMCallResult, LLMConfigurationError, LLMGateway
from app.agents.specialists import (
    CodeReviewAgent,
    CodingAgent,
    IssueAnalyzerAgent,
    PlanningAgent,
    SelfRepairAgent,
    TestGenerationAgent,
)
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.security import decrypt_secret
from app.models import (
    AgentMessage,
    CodeReviewFinding,
    ExecutionRun,
    FileModification,
    LLMUsageRecord,
    Plan,
    RepairAttempt,
    Repository,
    Task,
    TaskSpecification,
    TestExecution,
    WorkflowCheckpoint,
    Workspace,
)
from app.observability.logging import get_logger
from app.observability.tracer import get_tracer
from app.sandbox.runner import SandboxRunner
from app.schemas import CodeReviewOutput, CodingOutput, IssueAnalysisOutput, PlanOutput, RepairOutput
from app.security.policy import SecurityPolicyError
from app.services.quality_gates import classify_outcome, evaluate_quality_gates
from app.services.repo_intelligence import RepoIndexer
from app.tools.workspace import WorkspaceTools, prepare_task_workspace

logger = get_logger("devflow.workflow")

WORKFLOW_STAGES = [
    "task_intake",
    "issue_analysis",
    "repo_inspection",
    "planning",
    "plan_approval",
    "code_implementation",
    "test_generation",
    "sandbox_execution",
    "failure_analysis",
    "repair",
    "code_review",
    "quality_gates",
    "final_approval",
    "final_report",
]


class DevFlowState(TypedDict, total=False):
    task_id: str
    run_id: str
    stage: str
    paused: bool
    cancelled: bool
    error: str | None
    tests_passed: bool
    repair_count: int
    max_repair_attempts: int
    should_abort_repair: bool


class WorkflowCancelledError(RuntimeError):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DevFlowWorkflowEngine:
    """Executes the real LangGraph state machine with full DB checkpointing and human-in-the-loop pauses."""

    def __init__(self, llm_override: LLMGateway | None = None) -> None:
        self.llm_override = llm_override
        self.settings = get_settings()
        self.issue_analyzer = IssueAnalyzerAgent()
        self.planner = PlanningAgent()
        self.coder = CodingAgent()
        self.tester = TestGenerationAgent()
        self.repairer = SelfRepairAgent()
        self.reviewer = CodeReviewAgent()
        self.sandbox = SandboxRunner()

    def run(self, task_id: str, run_id: str | None = None, resume_from: str | None = None) -> None:
        session_factory = get_session_factory()
        with session_factory() as db:
            task = db.query(Task).filter(Task.id == task_id).first()
            if not task:
                logger.error("workflow_task_missing", task_id=task_id)
                return
            repo = db.query(Repository).filter(Repository.id == task.repository_id).first()
            workspace = db.query(Workspace).filter(Workspace.id == task.workspace_id).first()
            if not repo or not workspace:
                task.status = "failed"
                task.error_message = "Repository or workspace missing."
                db.commit()
                return

            if run_id:
                run = db.query(ExecutionRun).filter(ExecutionRun.id == run_id).first()
            else:
                run = (
                    db.query(ExecutionRun)
                    .filter(ExecutionRun.task_id == task.id)
                    .order_by(ExecutionRun.run_number.desc())
                    .first()
                )
            if not run:
                run = ExecutionRun(
                    task_id=task.id,
                    run_number=1,
                    status="running",
                    current_stage="task_intake",
                    max_repair_attempts=workspace.max_repair_attempts,
                    started_at=_utcnow(),
                )
                db.add(run)
                db.commit()
                db.refresh(run)

            trace = get_tracer().trace_task(task.id, f"task:{task.title[:60]}", {"run_id": run.id})
            llm = self.llm_override or LLMGateway(
                openai_api_key=decrypt_secret(workspace.openai_api_key_enc),
                anthropic_api_key=decrypt_secret(workspace.anthropic_api_key_enc),
                trace=trace,
            )

            try:
                graph = self._build_graph(db, task, repo, workspace, run, llm, resume_from)
                initial_state: DevFlowState = {
                    "task_id": task.id,
                    "run_id": run.id,
                    "stage": resume_from or "task_intake",
                    "paused": False,
                    "cancelled": False,
                    "error": None,
                    "tests_passed": False,
                    "repair_count": run.repair_count,
                    "max_repair_attempts": run.max_repair_attempts,
                    "should_abort_repair": False,
                }
                graph.invoke(initial_state)
            except WorkflowCancelledError:
                self._mark_cancelled(db, task, run)
            except (LLMConfigurationError, SecurityPolicyError, Exception) as exc:
                logger.exception("workflow_failed", task_id=task.id, run_id=run.id, error=str(exc))
                self._mark_failed(db, task, run, str(exc))

    # ---------- Persistence Helpers ----------
    def _check_cancelled(self, db: Session, run: ExecutionRun) -> None:
        db.refresh(run)
        if run.cancel_requested:
            raise WorkflowCancelledError("Execution cancelled by user.")

    def _log_message(
        self,
        db: Session,
        run: ExecutionRun,
        stage: str,
        agent_name: str,
        content: str,
        level: str = "info",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        db.add(
            AgentMessage(
                execution_run_id=run.id,
                stage=stage,
                agent_name=agent_name,
                level=level,
                content=content,
                metadata_json=metadata,
            )
        )
        db.commit()

    def _next_seq(self, db: Session, run_id: str) -> int:
        last = (
            db.query(WorkflowCheckpoint.sequence)
            .filter(WorkflowCheckpoint.execution_run_id == run_id)
            .order_by(WorkflowCheckpoint.sequence.desc())
            .first()
        )
        return (last[0] + 1) if last else 1

    def _checkpoint(
        self,
        db: Session,
        task: Task,
        run: ExecutionRun,
        stage: str,
        status: str,
        snapshot: dict[str, Any] | None = None,
        duration_ms: int | None = None,
    ) -> None:
        task.current_stage = stage
        run.current_stage = stage
        db.add(
            WorkflowCheckpoint(
                execution_run_id=run.id,
                sequence=self._next_seq(db, run.id),
                stage=stage,
                status=status,
                state_snapshot=snapshot or {},
                duration_ms=duration_ms,
            )
        )
        db.commit()

    def _record_usage(self, db: Session, task: Task, run: ExecutionRun, role: str, result: LLMCallResult) -> None:
        db.add(
            LLMUsageRecord(
                task_id=task.id,
                execution_run_id=run.id,
                agent_role=role,
                model=result.model,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                total_tokens=result.total_tokens,
                cost_usd=result.cost_usd,
                latency_ms=result.latency_ms,
                success=True,
            )
        )
        task.total_tokens = (task.total_tokens or 0) + result.total_tokens
        task.total_cost_usd = round((task.total_cost_usd or 0.0) + result.cost_usd, 6)
        db.commit()

    def _record_edits(self, db: Session, run: ExecutionRun, tools: WorkspaceTools, edits: list[Any]) -> list[str]:
        changed: list[str] = []
        for edit in edits:
            try:
                info = tools.apply_edit(edit.file_path, edit.action, edit.content, edit.rationale)
            except (SecurityPolicyError, FileNotFoundError) as exc:
                self._log_message(
                    db,
                    run,
                    run.current_stage,
                    "WorkspaceTools",
                    f"Rejected edit to {edit.file_path}: {exc}",
                    level="warning",
                )
                continue
            db.add(
                FileModification(
                    execution_run_id=run.id,
                    file_path=info["file_path"],
                    change_type=info["change_type"],
                    original_content=info["original_content"],
                    modified_content=info["modified_content"],
                    unified_diff=info["unified_diff"],
                    rationale=info["rationale"],
                    lines_added=info["lines_added"],
                    lines_removed=info["lines_removed"],
                    is_test_file=info["is_test_file"],
                )
            )
            changed.append(info["file_path"])
        db.commit()
        return changed

    def _combined_diff(self, db: Session, run_id: str) -> tuple[str, list[str]]:
        mods = (
            db.query(FileModification)
            .filter(FileModification.execution_run_id == run_id)
            .order_by(FileModification.created_at.asc())
            .all()
        )
        latest: dict[str, FileModification] = {}
        for m in mods:
            latest[m.file_path] = m
        diff = "\n".join(m.unified_diff or "" for m in latest.values())
        return diff, list(latest.keys())

    def _mark_cancelled(self, db: Session, task: Task, run: ExecutionRun) -> None:
        task.status = "cancelled"
        task.outcome_classification = "aborted"
        task.completed_at = _utcnow()
        run.status = "cancelled"
        run.completed_at = _utcnow()
        self._checkpoint(db, task, run, run.current_stage, "failed", {"cancelled": True})
        self._log_message(db, run, run.current_stage, "System", "Task execution cancelled by user.", level="warning")

    def _mark_failed(self, db: Session, task: Task, run: ExecutionRun, message: str) -> None:
        task.status = "failed"
        task.outcome_classification = "failed_execution"
        task.error_message = message
        task.completed_at = _utcnow()
        run.status = "failed"
        run.error_message = message
        run.completed_at = _utcnow()
        self._checkpoint(db, task, run, run.current_stage, "failed", {"error": message})
        self._log_message(db, run, run.current_stage, "System", f"Execution failed: {message}", level="error")

    # ---------- LangGraph Construction ----------
    def _build_graph(
        self,
        db: Session,
        task: Task,
        repo: Repository,
        workspace: Workspace,
        run: ExecutionRun,
        llm: LLMGateway,
        resume_from: str | None,
    ):
        builder = StateGraph(DevFlowState)

        def node_intake(state: DevFlowState) -> DevFlowState:
            self._check_cancelled(db, run)
            t0 = time.monotonic()
            task.status = "running"
            task.started_at = task.started_at or _utcnow()
            run.status = "running"
            run.started_at = run.started_at or _utcnow()
            self._checkpoint(db, task, run, "task_intake", "entered")

            ws_dir = Path(self.settings.workspaces_root) / task.id / f"run_{run.run_number}"
            github_token = decrypt_secret(workspace.github_token_enc) or self.settings.github_token
            prepare_task_workspace(
                source_type=repo.source_type,
                target_dir=ws_dir,
                local_path=repo.local_path,
                remote_url=repo.remote_url,
                base_branch=task.base_branch,
                github_token=github_token,
            )
            run.workspace_path = str(ws_dir)
            db.commit()

            dur = int((time.monotonic() - t0) * 1000)
            self._log_message(db, run, "task_intake", "Orchestrator", f"Prepared isolated workspace for {repo.name}.")
            self._checkpoint(db, task, run, "task_intake", "completed", {"workspace_path": str(ws_dir)}, dur)
            return {**state, "stage": "issue_analysis"}

        def node_issue_analysis(state: DevFlowState) -> DevFlowState:
            self._check_cancelled(db, run)
            t0 = time.monotonic()
            self._checkpoint(db, task, run, "issue_analysis", "entered")
            ws_dir = Path(run.workspace_path or "")
            indexer = RepoIndexer(ws_dir)
            summary = indexer.build_index()

            res = self.issue_analyzer.run(
                llm=llm,
                model=workspace.planning_model,
                title=task.title,
                description=task.description,
                task_type=task.task_type,
                acceptance_criteria=task.acceptance_criteria or [],
                repo_summary=summary,
            )
            self._record_usage(db, task, run, "issue_analysis", res)
            spec_out: IssueAnalysisOutput = res.parsed  # type: ignore[assignment]

            existing = db.query(TaskSpecification).filter(TaskSpecification.task_id == task.id).first()
            if existing:
                db.delete(existing)
                db.commit()
            db.add(
                TaskSpecification(
                    task_id=task.id,
                    summary=spec_out.summary,
                    complexity=spec_out.complexity,
                    extracted_criteria=spec_out.extracted_criteria,
                    likely_files=spec_out.likely_files,
                    ambiguities=spec_out.ambiguities,
                    clarifying_questions=spec_out.clarifying_questions,
                    assumptions=spec_out.assumptions,
                    risks=spec_out.risks,
                )
            )
            db.commit()

            dur = int((time.monotonic() - t0) * 1000)
            self._log_message(db, run, "issue_analysis", "IssueAnalyzer", f"Analyzed task (complexity={spec_out.complexity}).")
            self._checkpoint(db, task, run, "issue_analysis", "completed", {"complexity": spec_out.complexity}, dur)
            return {**state, "stage": "repo_inspection"}

        def node_repo_inspection(state: DevFlowState) -> DevFlowState:
            self._check_cancelled(db, run)
            t0 = time.monotonic()
            self._checkpoint(db, task, run, "repo_inspection", "entered")
            ws_dir = Path(run.workspace_path or "")
            indexer = RepoIndexer(ws_dir)
            index = indexer.build_index()
            repo.primary_language = index.get("primary_language")
            repo.framework = index.get("framework")
            repo.test_framework = index.get("test_framework")
            repo.index_summary = {k: v for k, v in index.items() if k != "symbols"}
            repo.last_indexed_at = _utcnow()
            db.commit()

            dur = int((time.monotonic() - t0) * 1000)
            self._log_message(
                db,
                run,
                "repo_inspection",
                "RepoIntelligence",
                f"Indexed {index['total_files']} files ({index.get('primary_language') or 'unknown'}, tests: {index.get('test_framework') or 'none'}).",
            )
            self._checkpoint(
                db,
                task,
                run,
                "repo_inspection",
                "completed",
                {"total_files": index["total_files"], "test_framework": index.get("test_framework")},
                dur,
            )
            return {**state, "stage": "planning"}

        def node_planning(state: DevFlowState) -> DevFlowState:
            self._check_cancelled(db, run)
            t0 = time.monotonic()
            self._checkpoint(db, task, run, "planning", "entered")
            ws_dir = Path(run.workspace_path or "")
            indexer = RepoIndexer(ws_dir)
            spec_row = db.query(TaskSpecification).filter(TaskSpecification.task_id == task.id).first()
            spec_out = IssueAnalysisOutput(
                summary=spec_row.summary if spec_row else task.description,
                complexity=(spec_row.complexity if spec_row else "medium"),  # type: ignore[arg-type]
                extracted_criteria=(spec_row.extracted_criteria if spec_row else task.acceptance_criteria or []),
                likely_files=(spec_row.likely_files if spec_row else task.focus_files or []),
            )
            context_files = indexer.select_relevant_context(
                f"{task.title}\n{task.description}",
                focus_files=list(set((task.focus_files or []) + spec_out.likely_files)),
            )
            res = self.planner.run(
                llm=llm,
                model=workspace.planning_model,
                title=task.title,
                description=task.description,
                spec=spec_out,
                context_files=context_files,
                constraints=task.constraints or [],
            )
            self._record_usage(db, task, run, "planning", res)
            plan_out: PlanOutput = res.parsed  # type: ignore[assignment]

            prev_count = db.query(Plan).filter(Plan.task_id == task.id).count()
            plan_row = Plan(
                task_id=task.id,
                execution_run_id=run.id,
                version=prev_count + 1,
                goal=plan_out.goal,
                acceptance_criteria=plan_out.acceptance_criteria,
                relevant_files=plan_out.relevant_files,
                proposed_modifications=[m.model_dump() for m in plan_out.proposed_modifications],
                dependencies=plan_out.dependencies,
                implementation_steps=plan_out.implementation_steps,
                test_strategy=plan_out.test_strategy,
                potential_risks=plan_out.potential_risks,
                expected_outcomes=plan_out.expected_outcomes,
                status="pending_approval" if (workspace.require_plan_approval and task.execution_mode == "supervised") else "approved",
            )
            db.add(plan_row)
            db.commit()

            dur = int((time.monotonic() - t0) * 1000)
            self._log_message(
                db,
                run,
                "planning",
                "Planner",
                f"Created plan v{plan_row.version} with {len(plan_out.implementation_steps)} steps.",
            )
            self._checkpoint(db, task, run, "planning", "completed", {"plan_version": plan_row.version}, dur)

            if workspace.require_plan_approval and task.execution_mode == "supervised":
                task.status = "awaiting_plan_approval"
                run.status = "awaiting_plan_approval"
                self._checkpoint(db, task, run, "plan_approval", "paused", {"reason": "Human plan approval required"})
                self._log_message(db, run, "plan_approval", "QualityGate", "Paused awaiting human plan approval.")
                return {**state, "stage": "plan_approval", "paused": True}
            return {**state, "stage": "code_implementation", "paused": False}

        def node_code_implementation(state: DevFlowState) -> DevFlowState:
            self._check_cancelled(db, run)
            t0 = time.monotonic()
            task.status = "running"
            run.status = "running"
            self._checkpoint(db, task, run, "code_implementation", "entered")
            ws_dir = Path(run.workspace_path or "")
            indexer = RepoIndexer(ws_dir)
            tools = WorkspaceTools(ws_dir)
            plan_row = (
                db.query(Plan)
                .filter(Plan.task_id == task.id)
                .order_by(Plan.version.desc())
                .first()
            )
            if not plan_row:
                raise RuntimeError("No implementation plan available.")
            plan_out = PlanOutput(
                goal=plan_row.goal,
                acceptance_criteria=plan_row.acceptance_criteria,
                relevant_files=plan_row.relevant_files,
                proposed_modifications=plan_row.proposed_modifications,
                dependencies=plan_row.dependencies,
                implementation_steps=plan_row.implementation_steps,
                test_strategy=plan_row.test_strategy,
                potential_risks=plan_row.potential_risks,
                expected_outcomes=plan_row.expected_outcomes,
            )
            context_files = indexer.select_relevant_context(
                f"{task.title}\n{plan_row.goal}",
                focus_files=list(set((task.focus_files or []) + (plan_row.relevant_files or []))),
            )
            res = self.coder.run(
                llm=llm,
                model=workspace.coding_model,
                title=task.title,
                description=task.description,
                plan=plan_out,
                context_files=context_files,
            )
            self._record_usage(db, task, run, "coding", res)
            code_out: CodingOutput = res.parsed  # type: ignore[assignment]
            changed = self._record_edits(db, run, tools, code_out.edits)

            dur = int((time.monotonic() - t0) * 1000)
            self._log_message(db, run, "code_implementation", "CodingAgent", f"{code_out.summary} ({len(changed)} file(s) updated).")
            self._checkpoint(db, task, run, "code_implementation", "completed", {"files_changed": changed}, dur)
            return {**state, "stage": "test_generation"}

        def node_test_generation(state: DevFlowState) -> DevFlowState:
            self._check_cancelled(db, run)
            t0 = time.monotonic()
            self._checkpoint(db, task, run, "test_generation", "entered")
            ws_dir = Path(run.workspace_path or "")
            indexer = RepoIndexer(ws_dir)
            tools = WorkspaceTools(ws_dir)
            plan_row = db.query(Plan).filter(Plan.task_id == task.id).order_by(Plan.version.desc()).first()
            plan_out = PlanOutput(
                goal=plan_row.goal if plan_row else task.title,
                test_strategy=plan_row.test_strategy if plan_row else "",
            )
            diff, changed_files = self._combined_diff(db, run.id)
            context_files = indexer.select_relevant_context(task.title, focus_files=changed_files, max_tokens=10000)

            res = self.tester.run(
                llm=llm,
                model=workspace.testing_model,
                title=task.title,
                task_type=task.task_type,
                plan=plan_out,
                context_files=context_files,
                combined_diff=diff,
                test_framework=repo.test_framework,
            )
            self._record_usage(db, task, run, "testing", res)
            test_out: CodingOutput = res.parsed  # type: ignore[assignment]
            changed = self._record_edits(db, run, tools, test_out.edits)

            dur = int((time.monotonic() - t0) * 1000)
            self._log_message(db, run, "test_generation", "TestAgent", f"{test_out.summary} ({len(changed)} test file(s) updated).")
            self._checkpoint(db, task, run, "test_generation", "completed", {"test_files": changed}, dur)
            return {**state, "stage": "sandbox_execution"}

        def node_sandbox_execution(state: DevFlowState) -> DevFlowState:
            self._check_cancelled(db, run)
            t0 = time.monotonic()
            self._checkpoint(db, task, run, "sandbox_execution", "entered")
            ws_dir = Path(run.workspace_path or "")
            test_cmd = (repo.config.test_command if repo.config and repo.config.test_command else None)
            if not test_cmd:
                if repo.test_framework in {"vitest", "jest"}:
                    test_cmd = "npm test"
                else:
                    test_cmd = "pytest -q"

            attempt_num = (
                db.query(TestExecution).filter(TestExecution.execution_run_id == run.id).count() + 1
            )
            result = self.sandbox.run_command(ws_dir, test_cmd)
            run.sandbox_mode = result.sandbox_mode
            db.add(
                TestExecution(
                    execution_run_id=run.id,
                    attempt_number=attempt_num,
                    command=result.command,
                    sandbox_mode=result.sandbox_mode,
                    exit_code=result.exit_code,
                    passed=result.passed,
                    tests_passed=result.tests_passed,
                    tests_failed=result.tests_failed,
                    tests_skipped=result.tests_skipped,
                    stdout=result.stdout,
                    stderr=result.stderr,
                    duration_ms=result.duration_ms,
                    failure_category=result.failure_category,
                )
            )
            db.commit()

            dur = int((time.monotonic() - t0) * 1000)
            self._log_message(
                db,
                run,
                "sandbox_execution",
                "SandboxRunner",
                f"[{result.sandbox_mode}] `{result.command}` -> exit {result.exit_code} "
                f"({result.tests_passed} passed, {result.tests_failed} failed).",
                level="info" if result.passed else "warning",
            )
            self._checkpoint(
                db,
                task,
                run,
                "sandbox_execution",
                "completed",
                {"passed": result.passed, "exit_code": result.exit_code, "sandbox_mode": result.sandbox_mode},
                dur,
            )
            return {**state, "tests_passed": result.passed}

        def node_repair(state: DevFlowState) -> DevFlowState:
            self._check_cancelled(db, run)
            t0 = time.monotonic()
            next_attempt = int(state.get("repair_count", 0)) + 1
            self._checkpoint(db, task, run, "repair", "entered", {"attempt": next_attempt})
            ws_dir = Path(run.workspace_path or "")
            indexer = RepoIndexer(ws_dir)
            tools = WorkspaceTools(ws_dir)

            last_test = (
                db.query(TestExecution)
                .filter(TestExecution.execution_run_id == run.id)
                .order_by(TestExecution.attempt_number.desc())
                .first()
            )
            diff, changed_files = self._combined_diff(db, run.id)
            context_files = indexer.select_relevant_context(task.title, focus_files=changed_files, max_tokens=10000)
            res = self.repairer.run(
                llm=llm,
                model=workspace.repair_model,
                title=task.title,
                attempt_number=next_attempt,
                command=last_test.command if last_test else "pytest -q",
                stdout=last_test.stdout if last_test else "",
                stderr=last_test.stderr if last_test else "",
                combined_diff=diff,
                context_files=context_files,
            )
            self._record_usage(db, task, run, "repair", res)
            rep_out: RepairOutput = res.parsed  # type: ignore[assignment]
            repaired_files = [] if rep_out.should_abort else self._record_edits(db, run, tools, rep_out.edits)

            run.repair_count = next_attempt
            db.add(
                RepairAttempt(
                    execution_run_id=run.id,
                    attempt_number=next_attempt,
                    failure_category=rep_out.failure_category,
                    root_cause_diagnosis=rep_out.root_cause_diagnosis,
                    repair_plan=rep_out.repair_plan,
                    files_changed=repaired_files,
                    improved_result=bool(repaired_files),
                    resolved=False,
                    error_summary=(last_test.stderr or last_test.stdout)[:500] if last_test else None,
                )
            )
            db.commit()

            dur = int((time.monotonic() - t0) * 1000)
            self._log_message(
                db,
                run,
                "repair",
                "RepairAgent",
                f"Attempt {next_attempt}: {rep_out.failure_category} — {rep_out.root_cause_diagnosis}",
                level="warning" if rep_out.should_abort else "info",
            )
            self._checkpoint(
                db,
                task,
                run,
                "repair",
                "completed",
                {"attempt": next_attempt, "should_abort": rep_out.should_abort},
                dur,
            )
            return {**state, "repair_count": next_attempt, "should_abort_repair": rep_out.should_abort}

        def node_code_review(state: DevFlowState) -> DevFlowState:
            self._check_cancelled(db, run)
            t0 = time.monotonic()
            self._checkpoint(db, task, run, "code_review", "entered")
            diff, _ = self._combined_diff(db, run.id)
            last_test = (
                db.query(TestExecution)
                .filter(TestExecution.execution_run_id == run.id)
                .order_by(TestExecution.attempt_number.desc())
                .first()
            )
            test_summary = {
                "passed": last_test.passed if last_test else False,
                "tests_passed": last_test.tests_passed if last_test else 0,
                "tests_failed": last_test.tests_failed if last_test else 0,
                "command": last_test.command if last_test else None,
            }
            if state.get("tests_passed") and run.repair_count > 0:
                last_rep = (
                    db.query(RepairAttempt)
                    .filter(RepairAttempt.execution_run_id == run.id)
                    .order_by(RepairAttempt.attempt_number.desc())
                    .first()
                )
                if last_rep:
                    last_rep.resolved = True
                    db.commit()

            res = self.reviewer.run(
                llm=llm,
                model=workspace.review_model,
                title=task.title,
                description=task.description,
                acceptance_criteria=task.acceptance_criteria or [],
                combined_diff=diff,
                test_summary=test_summary,
            )
            self._record_usage(db, task, run, "review", res)
            rev_out: CodeReviewOutput = res.parsed  # type: ignore[assignment]

            for f in rev_out.findings:
                db.add(
                    CodeReviewFinding(
                        execution_run_id=run.id,
                        severity=f.severity,
                        category=f.category,
                        file_path=f.file_path,
                        line_number=f.line_number,
                        description=f.description,
                        evidence=f.evidence,
                        suggested_fix=f.suggested_fix,
                    )
                )
            db.commit()

            dur = int((time.monotonic() - t0) * 1000)
            self._log_message(
                db,
                run,
                "code_review",
                "CodeReviewer",
                f"Review complete: {len(rev_out.findings)} finding(s), regression risk={rev_out.regression_risk}.",
            )
            self._checkpoint(
                db,
                task,
                run,
                "code_review",
                "completed",
                {"findings_count": len(rev_out.findings), "approved": rev_out.approved},
                dur,
            )
            return {**state, "stage": "quality_gates"}

        def node_quality_gates(state: DevFlowState) -> DevFlowState:
            self._check_cancelled(db, run)
            diff, changed_files = self._combined_diff(db, run.id)
            crit_count = (
                db.query(CodeReviewFinding)
                .filter(
                    CodeReviewFinding.execution_run_id == run.id,
                    CodeReviewFinding.severity == "critical",
                    CodeReviewFinding.waived.is_(False),
                )
                .count()
            )
            gates = evaluate_quality_gates(
                tests_passed=bool(state.get("tests_passed")),
                lint_passed=None,
                modified_files=changed_files,
                critical_unwaived_findings=crit_count,
                repair_count=run.repair_count,
                max_repair_attempts=run.max_repair_attempts,
            )
            run.quality_gates = gates
            task.final_patch = diff
            outcome = classify_outcome(
                cancelled=False,
                tests_passed=bool(state.get("tests_passed")),
                has_changes=len(changed_files) > 0,
                gates_passed=gates["passed"],
                critical_unwaived_findings=crit_count,
                error_message=None,
            )
            task.outcome_classification = outcome
            task.final_report = {
                "outcome": outcome,
                "files_changed": changed_files,
                "repair_attempts": run.repair_count,
                "tests_passed": bool(state.get("tests_passed")),
                "critical_unwaived_findings": crit_count,
                "quality_gates": gates,
                "sandbox_mode": run.sandbox_mode,
            }
            db.commit()

            self._checkpoint(db, task, run, "quality_gates", "completed", gates)
            self._log_message(
                db,
                run,
                "quality_gates",
                "QualityGate",
                f"Quality gates {'PASSED' if gates['passed'] else 'BLOCKED'} (outcome={outcome}).",
                level="info" if gates["passed"] else "warning",
            )

            if workspace.require_final_approval or not gates["passed"]:
                task.status = "awaiting_final_approval"
                run.status = "awaiting_final_approval"
                self._checkpoint(db, task, run, "final_approval", "paused", {"gates_passed": gates["passed"]})
                self._log_message(db, run, "final_approval", "QualityGate", "Paused awaiting human final patch review.")
                return {**state, "paused": True, "stage": "final_approval"}

            task.status = "completed"
            task.completed_at = _utcnow()
            run.status = "completed"
            run.completed_at = _utcnow()
            self._checkpoint(db, task, run, "final_report", "completed", {"outcome": outcome})
            return {**state, "paused": False, "stage": "final_report"}

        def route_after_planning(state: DevFlowState) -> str:
            return END if state.get("paused") else "code_implementation"

        def route_after_sandbox(state: DevFlowState) -> str:
            if state.get("tests_passed"):
                return "code_review"
            if int(state.get("repair_count", 0)) < int(state.get("max_repair_attempts", 3)) and not state.get(
                "should_abort_repair"
            ):
                return "repair"
            return "code_review"

        def route_after_repair(state: DevFlowState) -> str:
            if state.get("should_abort_repair"):
                return "code_review"
            return "sandbox_execution"

        builder.add_node("task_intake", node_intake)
        builder.add_node("issue_analysis", node_issue_analysis)
        builder.add_node("repo_inspection", node_repo_inspection)
        builder.add_node("planning", node_planning)
        builder.add_node("code_implementation", node_code_implementation)
        builder.add_node("test_generation", node_test_generation)
        builder.add_node("sandbox_execution", node_sandbox_execution)
        builder.add_node("repair", node_repair)
        builder.add_node("code_review", node_code_review)
        builder.add_node("quality_gates", node_quality_gates)

        resumable_nodes = {
            "task_intake",
            "issue_analysis",
            "repo_inspection",
            "planning",
            "code_implementation",
            "test_generation",
            "sandbox_execution",
            "repair",
            "code_review",
            "quality_gates",
        }
        entry_node = resume_from if resume_from in resumable_nodes else "task_intake"
        builder.add_edge(START, entry_node)

        # Always wire forward transitions so any resumed node continues through the rest of the graph
        builder.add_edge("task_intake", "issue_analysis")
        builder.add_edge("issue_analysis", "repo_inspection")
        builder.add_edge("repo_inspection", "planning")
        builder.add_conditional_edges(
            "planning",
            route_after_planning,
            {"code_implementation": "code_implementation", END: END},
        )
        builder.add_edge("code_implementation", "test_generation")
        builder.add_edge("test_generation", "sandbox_execution")
        builder.add_conditional_edges(
            "sandbox_execution",
            route_after_sandbox,
            {"code_review": "code_review", "repair": "repair"},
        )
        builder.add_conditional_edges(
            "repair",
            route_after_repair,
            {"sandbox_execution": "sandbox_execution", "code_review": "code_review"},
        )
        builder.add_edge("code_review", "quality_gates")
        builder.add_edge("quality_gates", END)
        return builder.compile()


def dispatch_workflow(task_id: str, run_id: str | None = None, resume_from: str | None = None) -> None:
    """Dispatch workflow execution in a background thread (or external queue in production)."""
    engine = DevFlowWorkflowEngine()
    thread = threading.Thread(
        target=engine.run,
        kwargs={"task_id": task_id, "run_id": run_id, "resume_from": resume_from},
        daemon=True,
    )
    thread.start()
