from __future__ import annotations

from ptax_pipeline.metrics import build_drift_metrics, build_metric_alerts, detect_sell_rate_drift
from ptax_pipeline.observability import Alert


def _history() -> list[dict[str, object]]:
    return [
        {"metrics": {"sell_rate_avg": 4.90}},
        {"metrics": {"sell_rate_avg": 4.91}},
        {"metrics": {"sell_rate_avg": 4.92}},
        {"metrics": {"sell_rate_avg": 4.93}},
        {"metrics": {"sell_rate_avg": 4.94}},
    ]


def test_sell_rate_drift_reports_anomaly_from_history() -> None:
    drift = detect_sell_rate_drift(_history(), {"sell_rate_avg": 9.0})

    assert drift is not None
    assert drift.is_anomaly
    assert drift.z_score is not None
    assert drift.z_score > 3.0


def test_sell_rate_drift_without_history_does_not_alert() -> None:
    drift = detect_sell_rate_drift([], {"sell_rate_avg": 9.0})

    assert drift is not None
    metrics = build_drift_metrics(drift)
    assert not metrics["sell_rate_drift_anomaly"]
    assert build_metric_alerts(metrics) == []


def test_sell_rate_drift_alert_is_warning() -> None:
    drift = detect_sell_rate_drift(_history(), {"sell_rate_avg": 9.0})
    assert drift is not None

    alerts = build_metric_alerts(build_drift_metrics(drift))

    assert len(alerts) == 1
    assert isinstance(alerts[0], Alert)
    assert not alerts[0].blocking
