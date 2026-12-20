from __future__ import annotations

from typing import Any


def evaluate_quality_gates(
    *,
    tests_passed: bool,
    lint_passed: bool | None,
    modified_files: list[str],
    critical_unwaived_findings: int,
    repair_count: int,
    max_repair_attempts: int,
    forbidden_paths_touched: list[str] | None = None,
) -> dict[str, Any]:
    """Deterministic quality gate evaluation. Humans retain final approval authority."""
    gates = [
        {
            "name": "required_tests_passed",
            "passed": bool(tests_passed),
            "blocking": True,
            "detail": "All executed tests passed." if tests_passed else "Test suite failed or did not pass.",
        },
        {
            "name": "lint_checks_passed",
            "passed": True if lint_passed is None else bool(lint_passed),
            "blocking": False,
            "detail": "No lint command configured."
            if lint_passed is None
            else ("Lint checks passed." if lint_passed else "Lint checks reported issues."),
        },
        {
            "name": "no_unexpected_protected_files",
            "passed": not bool(forbidden_paths_touched),
            "blocking": True,
            "detail": "Only allowed workspace files were modified."
            if not forbidden_paths_touched
            else f"Protected files touched: {forbidden_paths_touched}",
        },
        {
            "name": "no_critical_review_findings",
            "passed": critical_unwaived_findings == 0,
            "blocking": True,
            "detail": "No unwaived critical review findings."
            if critical_unwaived_findings == 0
            else f"{critical_unwaived_findings} unwaived critical finding(s) block completion.",
        },
        {
            "name": "within_repair_limit",
            "passed": repair_count <= max_repair_attempts,
            "blocking": True,
            "detail": f"Repair attempts: {repair_count}/{max_repair_attempts}.",
        },
        {
            "name": "has_changes",
            "passed": len(modified_files) > 0,
            "blocking": False,
            "detail": f"{len(modified_files)} file(s) modified.",
        },
    ]

    all_blocking_passed = all(g["passed"] for g in gates if g["blocking"])
    return {
        "passed": all_blocking_passed,
        "blocking_failures": [g["name"] for g in gates if g["blocking"] and not g["passed"]],
        "gates": gates,
    }


def classify_outcome(
    *,
    cancelled: bool,
    tests_passed: bool,
    has_changes: bool,
    gates_passed: bool,
    critical_unwaived_findings: int,
    error_message: str | None,
) -> str:
    if cancelled:
        return "aborted"
    if error_message and not has_changes:
        return "failed_execution"
    if tests_passed and gates_passed and critical_unwaived_findings == 0:
        return "successful_implementation"
    if tests_passed and critical_unwaived_findings > 0:
        return "partial_completion"
    if has_changes and not tests_passed:
        return "partial_completion"
    if has_changes:
        return "unverified_implementation"
    return "failed_execution"
