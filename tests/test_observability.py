from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from ptax_pipeline.observability import (
    Alert,
    build_alerts,
    console_alerter,
    detect_drift,
    emit_alerts,
    read_history,
    record_run,
    route_alerts,
)
from ptax_pipeline.quality.criticality import (
    ExpectationResult,
    Severity,
    ValidationReport,
)


def _report(*results: ExpectationResult) -> ValidationReport:
    return ValidationReport(results=list(results))


def test_build_alerts_only_for_failures() -> None:
    report = _report(
        ExpectationResult("schema", True, Severity.BLOCKER),
        ExpectationResult("not_null", False, Severity.BLOCKER),
        ExpectationResult("range", False, Severity.WARNING),
    )
    alerts = build_alerts(report)
    assert len(alerts) == 2


def test_route_alerts_splits_blocking_and_notifying() -> None:
    alerts = [
        Alert(Severity.BLOCKER, "check", "message"),
        Alert(Severity.WARNING, "check", "message"),
    ]
    routes = route_alerts(alerts)
    assert len(routes["blocking"]) == 1
    assert len(routes["notifying"]) == 1


def test_emit_alerts_uses_injected_channel() -> None:
    captured: list[Alert] = []
    report = _report(ExpectationResult("schema", False, Severity.BLOCKER))
    emit_alerts(report, channel=captured.extend)

    assert len(captured) == 1
    assert captured[0].blocking


def test_emit_alerts_does_not_fire_when_all_pass() -> None:
    captured: list[Alert] = []
    report = _report(ExpectationResult("schema", True, Severity.BLOCKER))
    emit_alerts(report, channel=captured.extend)

    assert captured == []


def test_record_run_appends_jsonl_line(tmp_path: Path) -> None:
    path = tmp_path / "results.jsonl"
    report = _report(
        ExpectationResult("schema", True, Severity.BLOCKER),
        ExpectationResult("range", False, Severity.WARNING),
    )
    when = datetime(2026, 1, 1, tzinfo=UTC)

    record = record_run(
        report, path=path, run_id="run1", when=when, extra_metrics={"sell_rate_avg": 4.91}
    )
    assert record["passed_gates"] is True
    assert record["warnings"] == 1
    metrics = record["metrics"]
    assert isinstance(metrics, dict)
    assert metrics["sell_rate_avg"] == 4.91
    record_run(report, path=path, run_id="run2", when=when)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["run_id"] == "run1"


def test_record_run_accumulates_history(tmp_path: Path) -> None:
    path = tmp_path / "results.jsonl"
    report = _report(
        ExpectationResult("schema", True, Severity.BLOCKER),
    )
    record_run(report, path=path, run_id="run1")
    record_run(report, path=path, run_id="run2")

    history = read_history(path)
    assert [r["run_id"] for r in history] == ["run1", "run2"]


def test_read_history_missing_returns_empty(tmp_path: Path) -> None:
    assert read_history(tmp_path / "does-not-exist.jsonl") == []


def test_drift_does_not_flag_with_short_history() -> None:
    result = detect_drift([4.9, 4.91], 9.0, min_history=5)
    assert not result.is_anomaly


def test_drift_flags_far_value() -> None:
    history = [4.9, 4.91, 4.92, 4.93, 4.94]
    result = detect_drift(history, 9.0, z_threshold=3.0)
    assert result.is_anomaly
    assert result.z_score is not None
    assert result.z_score > 3.0


def test_drift_accepts_normal_values() -> None:
    history = [4.9, 4.91, 4.92, 4.93, 4.89]
    result = detect_drift(history, 4.92, z_threshold=3.0)
    assert not result.is_anomaly


def test_drift_constant_history() -> None:
    result = detect_drift([4.9, 4.9, 4.9, 4.9, 4.9], 5.0)
    assert result.is_anomaly


def test_console_alerter_prints_blocking_and_notifying(capsys) -> None:
    alerts = [
        Alert(Severity.BLOCKER, "schema", "schema failed"),
        Alert(Severity.WARNING, "range", "range warning"),
    ]

    console_alerter(alerts)

    out = capsys.readouterr().out
    assert "BLOCKING ALERT: schema failed" in out
    assert "NOTIFYING ALERT: range warning" in out
