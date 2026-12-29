from __future__ import annotations

import pytest

from ptax_pipeline.quality.criticality import (
    CriticalityQualityError,
    ExpectationResult,
    Severity,
    ValidationReport,
    enforce_gate,
)


def _res(name: str, success: bool, severity: Severity) -> ExpectationResult:
    return ExpectationResult(name, success, severity)


def test_gate_passes_when_all_ok() -> None:
    report = ValidationReport(
        results=[
            _res("schema", True, Severity.BLOCKER),
            _res("range", True, Severity.WARNING),
        ]
    )

    assert report.passed_gate
    assert report.success_rate == 1.0


def test_failing_warning_does_not_block_gate() -> None:
    report = ValidationReport(
        results=[
            _res("schema", True, Severity.BLOCKER),
            _res("range", False, Severity.WARNING),
        ]
    )

    assert report.passed_gate
    assert len(report.warnings) == 1


def test_failing_blocker_blocks_gate() -> None:
    report = ValidationReport(
        results=[
            _res("not_null", False, Severity.BLOCKER),
            _res("range", False, Severity.WARNING),
        ]
    )

    assert not report.passed_gate
    assert len(report.blocking_failures) == 1


def test_enforce_gates_raises_on_blocking_failure() -> None:
    report = ValidationReport(
        results=[
            _res("uniqueness", False, Severity.BLOCKER),
        ]
    )
    with pytest.raises(CriticalityQualityError):
        enforce_gate(report)


def test_enforce_gates_passes_with_only_warnings() -> None:
    report = ValidationReport(
        results=[
            _res("range", False, Severity.WARNING),
        ]
    )
    assert enforce_gate(report) is report


def test_success_rate_computes_ratio() -> None:
    report = ValidationReport(
        results=[
            _res("a", True, Severity.BLOCKER),
            _res("b", True, Severity.BLOCKER),
            _res("c", True, Severity.BLOCKER),
            _res("d", False, Severity.BLOCKER),
            _res("e", True, Severity.BLOCKER),
            _res("f", True, Severity.BLOCKER),
            _res("g", True, Severity.BLOCKER),
            _res("h", False, Severity.BLOCKER),
            _res("i", True, Severity.BLOCKER),
            _res("j", True, Severity.BLOCKER),
            _res("k", True, Severity.BLOCKER),
            _res("l", True, Severity.WARNING),
            _res("m", True, Severity.WARNING),
            _res("n", False, Severity.WARNING),
            _res("o", True, Severity.INFO),
        ]
    )

    assert report.success_rate == pytest.approx(0.8)


def test_summary_mentions_gate_verdict() -> None:
    report = ValidationReport(
        results=[
            _res("schema", True, Severity.BLOCKER),
        ]
    )
    assert "PASSED" in report.summary()


def test_failures_lists_every_failed_result() -> None:
    failed_blocker = _res("not_null", False, Severity.BLOCKER)
    failed_warning = _res("range", False, Severity.WARNING)
    report = ValidationReport(
        results=[
            _res("schema", True, Severity.BLOCKER),
            failed_blocker,
            failed_warning,
        ]
    )

    assert report.failures == [failed_blocker, failed_warning]
    assert report.passed_gate is False


def test_empty_report_is_vacuously_passing() -> None:
    report = ValidationReport()

    assert report.success_rate == 1.0
    assert report.passed_gate
    assert report.failures == []
