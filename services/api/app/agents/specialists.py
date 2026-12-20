from __future__ import annotations

from app.agents.llm import LLMCallResult, LLMGateway
from app.schemas import (
    CodeReviewOutput,
    CodingOutput,
    IssueAnalysisOutput,
    PlanOutput,
    RepairOutput,
)
from app.security.policy import sanitize_untrusted_text


def _format_context_files(context_files: dict[str, str], max_total_chars: int = 48_000) -> str:
    parts: list[str] = []
    used = 0
    for path, content in context_files.items():
        block = f"### File: {path}\n```\n{content}\n```\n"
        if used + len(block) > max_total_chars and parts:
            break
        parts.append(block)
        used += len(block)
    return "\n".join(parts)


class IssueAnalyzerAgent:
    def run(
        self,
        llm: LLMGateway,
        model: str,
        title: str,
        description: str,
        task_type: str,
        acceptance_criteria: list[str],
        repo_summary: dict,
    ) -> LLMCallResult:
        system = (
            "You are the DevFlow AI Issue Analyzer. Understand the engineering task, extract concrete "
            "acceptance criteria, identify likely relevant files, call out ambiguities and assumptions, "
            "and assess complexity and risk. Do not invent unstated requirements."
        )
        user = (
            f"Task Type: {task_type}\n"
            f"Title: {sanitize_untrusted_text(title, 500)}\n"
            f"Description:\n{sanitize_untrusted_text(description, 10000)}\n"
            f"User Acceptance Criteria: {acceptance_criteria}\n"
            f"Repository Files ({repo_summary.get('total_files', 0)}): {repo_summary.get('files', [])[:120]}\n"
            f"Primary Language: {repo_summary.get('primary_language')}\n"
            f"Framework: {repo_summary.get('framework')}\n"
            f"Test Framework: {repo_summary.get('test_framework')}\n"
        )
        return llm.call_structured(
            role="issue_analysis",
            model=model,
            system_prompt=system,
            user_prompt=user,
            response_schema=IssueAnalysisOutput,
        )


class PlanningAgent:
    def run(
        self,
        llm: LLMGateway,
        model: str,
        title: str,
        description: str,
        spec: IssueAnalysisOutput,
        context_files: dict[str, str],
        constraints: list[str],
    ) -> LLMCallResult:
        system = (
            "You are the DevFlow AI Principal Architect & Planner. Produce a minimal, focused, "
            "testable implementation plan adhering to the repository's existing conventions."
        )
        user = (
            f"Task: {sanitize_untrusted_text(title, 500)}\n"
            f"Description:\n{sanitize_untrusted_text(description, 8000)}\n"
            f"Specification Summary: {spec.summary}\n"
            f"Acceptance Criteria: {spec.extracted_criteria}\n"
            f"Constraints: {constraints}\n\n"
            f"Relevant Repository Context:\n{sanitize_untrusted_text(_format_context_files(context_files), 40000)}"
        )
        return llm.call_structured(
            role="planning",
            model=model,
            system_prompt=system,
            user_prompt=user,
            response_schema=PlanOutput,
        )


class CodingAgent:
    def run(
        self,
        llm: LLMGateway,
        model: str,
        title: str,
        description: str,
        plan: PlanOutput,
        context_files: dict[str, str],
    ) -> LLMCallResult:
        system = (
            "You are the DevFlow AI Coding Agent. Implement the approved plan with minimal, clean, "
            "idiomatic edits. For each modified or created file, return the COMPLETE updated file content. "
            "Never modify unrelated files, secrets, or .git internals."
        )
        user = (
            f"Task: {sanitize_untrusted_text(title, 500)}\n"
            f"Description:\n{sanitize_untrusted_text(description, 6000)}\n"
            f"Approved Plan:\n{plan.model_dump_json(indent=2)}\n\n"
            f"Repository Files:\n{sanitize_untrusted_text(_format_context_files(context_files), 44000)}"
        )
        return llm.call_structured(
            role="coding",
            model=model,
            system_prompt=system,
            user_prompt=user,
            response_schema=CodingOutput,
            temperature=0.05,
        )


class TestGenerationAgent:
    def run(
        self,
        llm: LLMGateway,
        model: str,
        title: str,
        task_type: str,
        plan: PlanOutput,
        context_files: dict[str, str],
        combined_diff: str,
        test_framework: str | None,
    ) -> LLMCallResult:
        system = (
            "You are the DevFlow AI Test Engineer. Write focused, deterministic unit/regression tests "
            "following the repository's existing test framework and conventions. Return COMPLETE test file contents."
        )
        user = (
            f"Task ({task_type}): {sanitize_untrusted_text(title, 500)}\n"
            f"Test Framework: {test_framework or 'pytest'}\n"
            f"Test Strategy: {plan.test_strategy}\n"
            f"Diff Implemented:\n{sanitize_untrusted_text(combined_diff, 16000)}\n\n"
            f"Existing Repository Context:\n{sanitize_untrusted_text(_format_context_files(context_files, 28000), 30000)}"
        )
        return llm.call_structured(
            role="testing",
            model=model,
            system_prompt=system,
            user_prompt=user,
            response_schema=CodingOutput,
            temperature=0.05,
        )


class SelfRepairAgent:
    def run(
        self,
        llm: LLMGateway,
        model: str,
        title: str,
        attempt_number: int,
        command: str,
        stdout: str,
        stderr: str,
        combined_diff: str,
        context_files: dict[str, str],
    ) -> LLMCallResult:
        system = (
            "You are the DevFlow AI Self-Repair Agent. Diagnose the root cause of the execution/test failure "
            "from the actual output, propose a targeted repair plan, and return COMPLETE updated file contents. "
            "If the error is unrecoverable (e.g. missing external service or invalid environment), set should_abort=true."
        )
        user = (
            f"Task: {sanitize_untrusted_text(title, 500)}\n"
            f"Repair Attempt: {attempt_number}\n"
            f"Failed Command: {command}\n"
            f"STDOUT:\n{sanitize_untrusted_text(stdout, 8000)}\n"
            f"STDERR:\n{sanitize_untrusted_text(stderr, 8000)}\n"
            f"Current Diff:\n{sanitize_untrusted_text(combined_diff, 14000)}\n\n"
            f"Relevant Files:\n{sanitize_untrusted_text(_format_context_files(context_files, 24000), 26000)}"
        )
        return llm.call_structured(
            role="repair",
            model=model,
            system_prompt=system,
            user_prompt=user,
            response_schema=RepairOutput,
            temperature=0.05,
        )


class CodeReviewAgent:
    def run(
        self,
        llm: LLMGateway,
        model: str,
        title: str,
        description: str,
        acceptance_criteria: list[str],
        combined_diff: str,
        test_summary: dict,
    ) -> LLMCallResult:
        system = (
            "You are the DevFlow AI Independent Code Reviewer. Independently audit the diff against "
            "the task, acceptance criteria, security, error handling, edge cases, regressions, scope, "
            "and test coverage. Do NOT trust claims without evidence in the diff or test results. "
            "Flag critical vulnerabilities or broken logic with severity='critical'."
        )
        user = (
            f"Task: {sanitize_untrusted_text(title, 500)}\n"
            f"Description:\n{sanitize_untrusted_text(description, 6000)}\n"
            f"Acceptance Criteria: {acceptance_criteria}\n"
            f"Test Execution Summary: {test_summary}\n"
            f"Unified Diff:\n{sanitize_untrusted_text(combined_diff, 28000)}"
        )
        return llm.call_structured(
            role="review",
            model=model,
            system_prompt=system,
            user_prompt=user,
            response_schema=CodeReviewOutput,
            temperature=0.05,
        )
