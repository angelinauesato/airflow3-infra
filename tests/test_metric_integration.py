from __future__ import annotations

from datetime import date
from pathlib import Path

from ptax_pipeline.metrics import collect_run_metrics, emit_metric_alerts
from ptax_pipeline.observability import Alert


def _silver_records(sell_rate: float) -> list[dict[str, object]]:
    return [
        {"quote_date": date(2026, 6, 6), "sell_rate": sell_rate},
    ]


def _history() -> str:
    return "\n".join(
        f'{{"metrics": {{"sell_rate_avg": {value}}}}}'
        for value in (4.90, 4.91, 4.92, 4.93, 4.94)
    ) + "\n"


def test_run_metrics_include_drift_and_alert_without_blocking(tmp_path: Path) -> None:
    history_path = tmp_path / "quality.jsonl"
    history_path.write_text(_history(), encoding="utf-8")
    captured: list[Alert] = []

    metrics = collect_run_metrics(
        history_path,
        _silver_records(9.0),
        reference_date=date(2026, 6, 8),
    )
    alerts = emit_metric_alerts(metrics, channel=captured.extend)

    assert metrics["silver_record_count"] == 1
    assert metrics["latest_quote_age_days"] == 2
    assert metrics["sell_rate_drift_anomaly"] is True
    assert alerts == captured
    assert captured[0].severity.value == "warning"
    assert not captured[0].blocking


def test_run_metrics_are_silent_without_previous_runs(tmp_path: Path) -> None:
    metrics = collect_run_metrics(
        tmp_path / "missing.jsonl",
        _silver_records(5.0),
        reference_date=date(2026, 6, 8),
    )

    assert metrics["sell_rate_drift_anomaly"] is False
    assert emit_metric_alerts(metrics) == []
