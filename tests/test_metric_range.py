from __future__ import annotations

from ptax_pipeline.config import USD_BRL_MAX, USD_BRL_MIN
from ptax_pipeline.metrics import build_metric_alerts, emit_metric_alerts
from ptax_pipeline.observability import Alert


def test_sell_rate_average_inside_range_produces_no_alert() -> None:
    assert build_metric_alerts({"sell_rate_avg": 5.15}) == []


def test_sell_rate_average_at_range_boundaries_is_accepted() -> None:
    assert build_metric_alerts({"sell_rate_avg": USD_BRL_MIN}) == []
    assert build_metric_alerts({"sell_rate_avg": USD_BRL_MAX}) == []


def test_sell_rate_average_below_range_warns() -> None:
    alerts = build_metric_alerts({"sell_rate_avg": 0.5})

    assert len(alerts) == 1
    assert isinstance(alerts[0], Alert)
    assert alerts[0].check_name == "sell_rate_range"
    assert alerts[0].severity.value == "warning"
    assert not alerts[0].blocking
    assert str(USD_BRL_MIN) in alerts[0].message
    assert str(USD_BRL_MAX) in alerts[0].message


def test_sell_rate_average_above_range_warns() -> None:
    alerts = build_metric_alerts({"sell_rate_avg": 12.0})

    assert len(alerts) == 1
    assert alerts[0].check_name == "sell_rate_range"
    assert not alerts[0].blocking


def test_range_warning_ignores_missing_or_non_numeric_average() -> None:
    assert build_metric_alerts({}) == []
    assert build_metric_alerts({"sell_rate_avg": None}) == []
    assert build_metric_alerts({"sell_rate_avg": "not-a-number"}) == []
    assert build_metric_alerts({"sell_rate_avg": True}) == []


def test_drift_and_range_warnings_are_reported_together() -> None:
    alerts = build_metric_alerts(
        {
            "sell_rate_avg": 12.0,
            "sell_rate_drift_anomaly": True,
            "sell_rate_drift_z_score": 4.5,
        }
    )

    assert [alert.check_name for alert in alerts] == ["sell_rate_range", "sell_rate_drift"]
    assert all(alert.severity.value == "warning" for alert in alerts)
    assert not any(alert.blocking for alert in alerts)


def test_emit_metric_alerts_sends_range_warning_without_blocking() -> None:
    captured: list[Alert] = []

    returned = emit_metric_alerts({"sell_rate_avg": 12.0}, channel=captured.extend)

    assert returned == captured
    assert len(captured) == 1
    assert captured[0].check_name == "sell_rate_range"
    assert not captured[0].blocking
