from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------- Auth & User ----------
class UserRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
    default_workspace_id: str


# ---------- Workspace ----------
class WorkspaceResponse(BaseModel):
    id: str
    name: str
    slug: str
    has_openai_key: bool
    has_anthropic_key: bool
    has_github_token: bool
    openai_key_masked: str | None = None
    anthropic_key_masked: str | None = None
    github_token_masked: str | None = None
    planning_model: str
    coding_model: str
    testing_model: str
    repair_model: str
    review_model: str
    max_repair_attempts: int
    require_plan_approval: bool
    require_code_approval: bool
    require_final_approval: bool
    require_pr_approval: bool
    created_at: datetime


class WorkspaceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    github_token: str | None = None
    planning_model: str | None = None
    coding_model: str | None = None
    testing_model: str | None = None
    repair_model: str | None = None
    review_model: str | None = None
    max_repair_attempts: int | None = Field(default=None, ge=0, le=10)
    require_plan_approval: bool | None = None
    require_code_approval: bool | None = None
    require_final_approval: bool | None = None
    require_pr_approval: bool | None = None


# ---------- Repository ----------
class RepositoryConnectRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    source_type: Literal["github", "local"] = "local"
    remote_url: str | None = None
    local_path: str | None = None
    github_full_name: str | None = None
    default_branch: str = "main"
    test_command: str | None = None
    lint_command: str | None = None


class RepositoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workspace_id: str
    name: str
    source_type: str
    remote_url: str | None = None
    local_path: str | None = None
    github_full_name: str | None = None
    default_branch: str
    primary_language: str | None = None
    framework: str | None = None
    test_framework: str | None = None
    index_summary: dict[str, Any] | None = None
    last_indexed_at: datetime | None = None
    created_at: datetime


class RepositoryConfigUpdateRequest(BaseModel):
    test_command: str | None = None
    lint_command: str | None = None
    protected_branches: list[str] | None = None
    max_context_tokens: int | None = Field(default=None, ge=2000, le=200000)


# ---------- Task ----------
class TaskCreateRequest(BaseModel):
    repository_id: str
    title: str = Field(min_length=3, max_length=512)
    description: str = Field(min_length=10, max_length=20000)
    task_type: Literal["bug_fix", "feature", "refactor", "performance", "test_coverage"] = "bug_fix"
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    base_branch: str | None = None
    acceptance_criteria: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    focus_files: list[str] = Field(default_factory=list)
    execution_mode: Literal["supervised", "autonomous"] = "supervised"
    auto_start: bool = True


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workspace_id: str
    repository_id: str
    title: str
    description: str
    task_type: str
    priority: str
    base_branch: str
    working_branch: str | None = None
    acceptance_criteria: list[str]
    constraints: list[str]
    focus_files: list[str]
    status: str
    current_stage: str
    execution_mode: str
    outcome_classification: str | None = None
    error_message: str | None = None
    final_report: dict[str, Any] | None = None
    total_cost_usd: float
    total_tokens: int
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ApprovalActionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str | None = Field(default=None, max_length=2000)


class WaiveFindingRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


class PullRequestCreateRequest(BaseModel):
    title: str | None = None
    branch_name: str | None = None
    confirm_pr_creation: bool = True


# ---------- Structured LLM Output Schemas ----------
class IssueAnalysisOutput(BaseModel):
    summary: str
    complexity: Literal["low", "medium", "high"] = "medium"
    extracted_criteria: list[str] = Field(default_factory=list)
    likely_files: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


class ProposedModification(BaseModel):
    file_path: str
    action: Literal["modify", "create", "delete"] = "modify"
    description: str


class PlanOutput(BaseModel):
    goal: str
    acceptance_criteria: list[str] = Field(default_factory=list)
    relevant_files: list[str] = Field(default_factory=list)
    proposed_modifications: list[ProposedModification] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    implementation_steps: list[str] = Field(default_factory=list)
    test_strategy: str = ""
    potential_risks: list[str] = Field(default_factory=list)
    expected_outcomes: list[str] = Field(default_factory=list)


class FileEdit(BaseModel):
    file_path: str
    action: Literal["create", "modify", "delete"] = "modify"
    content: str = ""
    rationale: str = ""


class CodingOutput(BaseModel):
    summary: str
    edits: list[FileEdit] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class RepairOutput(BaseModel):
    failure_category: Literal[
        "syntax_error",
        "import_error",
        "assertion_failure",
        "type_error",
        "runtime_error",
        "timeout",
        "dependency_error",
        "unrecoverable",
    ] = "runtime_error"
    root_cause_diagnosis: str
    repair_plan: str
    edits: list[FileEdit] = Field(default_factory=list)
    should_abort: bool = False


class ReviewFindingOutput(BaseModel):
    severity: Literal["critical", "high", "medium", "low", "informational"]
    category: Literal[
        "correctness",
        "security",
        "error_handling",
        "regression",
        "performance",
        "maintainability",
        "acceptance_criteria",
        "scope",
        "testing",
    ] = "correctness"
    file_path: str | None = None
    line_number: int | None = None
    description: str
    evidence: str | None = None
    suggested_fix: str | None = None


class CodeReviewOutput(BaseModel):
    overall_assessment: str
    approved: bool
    findings: list[ReviewFindingOutput] = Field(default_factory=list)
    missing_tests: list[str] = Field(default_factory=list)
    regression_risk: Literal["low", "medium", "high"] = "low"
