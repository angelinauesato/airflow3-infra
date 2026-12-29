from __future__ import annotations

from datetime import date
from pathlib import Path

from ptax_pipeline import cli
from ptax_pipeline import silver as silver_module
from ptax_pipeline.quality.source_check import GateReport


def test_cli_stops_at_bronze(tmp_path: Path, monkeypatch, capsys) -> None:
    bronze = tmp_path / "usd_brl_2026-01-01_2026-01-02.csv"
    called: dict[str, object] = {}

    def fake_ingest(start: date, end: date, **kwargs: object) -> Path:
        called["period"] = (start, end)
        return bronze

    monkeypatch.setattr(cli, "ingest_period", fake_ingest)

    cli.main(["--start", "2026-01-01", "--end", "2026-01-02", "--until", "bronze"])

    out = capsys.readouterr().out
    assert f"Bronze: {bronze}" in out
    assert called["period"] == (date(2026, 1, 1), date(2026, 1, 2))
    assert "Silver:" not in out


def test_cli_runs_until_silver(tmp_path: Path, monkeypatch, capsys) -> None:
    bronze = tmp_path / "usd_brl_2026-01-01_2026-01-02.csv"
    bronze.write_text("buy_price,sell_price,quote_datetime\n", encoding="utf-8")
    written: dict[str, object] = {}

    def fake_write_silver(records: object, destination: Path) -> Path:
        written["destination"] = destination
        written["records"] = records
        return destination

    monkeypatch.setattr(cli, "ingest_period", lambda start, end, **kw: bronze)
    monkeypatch.setattr(silver_module, "read_bronze_csv", lambda path: [])
    monkeypatch.setattr(
        silver_module,
        "build_silver",
        lambda raw, reference_date=None: ([], GateReport()),
    )
    monkeypatch.setattr(silver_module, "write_silver", fake_write_silver)
    monkeypatch.setattr("ptax_pipeline.config.SILVER_DIR", tmp_path)

    cli.main(["--start", "2026-01-01", "--end", "2026-01-02", "--until", "silver"])

    out = capsys.readouterr().out
    assert "Silver:" in out
    assert "gate OK" in out
    assert written["destination"] == tmp_path / "usd_brl_silver_2026-01-01_2026-01-02.csv"
    assert "Gold:" not in out
