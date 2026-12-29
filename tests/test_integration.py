from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import requests

from ptax_pipeline.config import REQUEST_TIMEOUT
from ptax_pipeline.ingestion import (
    extract_records,
    fetch_period,
    ingest_period,
    save_bronze_csv,
)

if TYPE_CHECKING:
    from .conftest import FakeSession


def test_fetch_period_queries_correct_url(fake_session: FakeSession) -> None:
    records = fetch_period(date(2022, 1, 1), date(2022, 1, 2), session=fake_session)

    assert len(records) == 2
    called_url, timeout = fake_session.calls[0]
    assert "@dataInicial='01-01-2022'" in called_url
    assert timeout is not None


def test_fetch_period_sends_full_period_url_and_timeout(fake_session: FakeSession) -> None:
    _ = fetch_period(date(2022, 1, 1), date(2022, 2, 2), session=fake_session)

    called_url, timeout = fake_session.calls[0]
    assert "@dataFinalCotacao='02-02-2022'" in called_url
    assert "$format=json" in called_url
    assert timeout == REQUEST_TIMEOUT


def test_fetch_period_calls_session_once(fake_session: FakeSession) -> None:
    _ = fetch_period(date(2022, 1, 1), date(2022, 1, 2), session=fake_session)

    assert len(fake_session.calls) == 1


def test_fetch_period_propagates_http_error(fake_session_error: FakeSession) -> None:
    with pytest.raises(requests.HTTPError):
        fetch_period(date(2022, 1, 1), date(2022, 1, 2), session=fake_session_error)


def test_fetch_period_rejects_inverted_period(fake_session: FakeSession) -> None:
    with pytest.raises(ValueError):
        fetch_period(date(2022, 2, 2), date(2022, 1, 1), session=fake_session)

    assert fake_session.calls == []


def test_fetch_period_rejects_malformed_payload() -> None:
    from .conftest import FakeResponse, FakeSession

    broken_session = FakeSession(FakeResponse({"no_value_key": []}))

    with pytest.raises(ValueError):
        fetch_period(date(2022, 1, 1), date(2022, 1, 2), session=broken_session)


def test_fetch_period_uses_default_session_when_none(
    monkeypatch: pytest.MonkeyPatch, fake_session: FakeSession
) -> None:
    import ptax_pipeline.ingestion as ingestion

    monkeypatch.setattr(ingestion, "_build_default_session", lambda: fake_session)

    records = fetch_period(date(2022, 1, 1), date(2022, 1, 2))

    assert len(records) == 2
    assert len(fake_session.calls) == 1


def test_save_bronze_csv_writes_header_and_rows(
    api_payload_sample: dict[str, object], tmp_path: Path
) -> None:
    records = extract_records(api_payload_sample)
    destination = tmp_path / "nested" / "bronze.csv"

    returned = save_bronze_csv(records, destination)

    assert returned == destination
    assert destination.exists()
    lines = destination.read_text(encoding="utf-8").strip().splitlines()
    assert lines[0] == "buy_price,sell_price,quote_datetime"
    assert lines[1] == "5.1,5.12,2022-01-01T00:00:00"
    assert lines[2] == "5.11,5.12,2022-02-01T00:00:00"


def test_save_bronze_csv_handles_empty_records(tmp_path: Path) -> None:
    destination = tmp_path / "empty.csv"

    save_bronze_csv([], destination)

    text = destination.read_text(encoding="utf-8").strip()
    assert text == "buy_price,sell_price,quote_datetime"


def test_ingest_period_end_to_end(fake_session: FakeSession, tmp_path: Path) -> None:
    destination = ingest_period(
        date(2022, 1, 1), date(2022, 1, 2), session=fake_session, output_dir=tmp_path
    )

    assert destination.exists()
    assert destination.name == "usd_brl_2022-01-01_2022-01-02.csv"
    lines = destination.read_text(encoding="utf-8").strip().splitlines()
    assert lines[0] == "buy_price,sell_price,quote_datetime"
    assert len(lines) - 1 == 2


def test_ingest_period_creates_missing_output_dir(
    fake_session: FakeSession, tmp_path: Path
) -> None:
    destination = ingest_period(
        date(2022, 1, 1),
        date(2022, 1, 2),
        session=fake_session,
        output_dir=tmp_path / "does" / "not" / "exist",
    )

    assert destination.exists()


def test_ingest_period_is_idempotent(fake_session: FakeSession, tmp_path: Path) -> None:
    first = ingest_period(
        date(2022, 1, 1), date(2022, 1, 2), session=fake_session, output_dir=tmp_path
    ).read_bytes()
    second = ingest_period(
        date(2022, 1, 1), date(2022, 1, 2), session=fake_session, output_dir=tmp_path
    ).read_bytes()

    assert first == second


def test_save_bronze_is_idempotent(api_payload_sample: dict[str, object], tmp_path: Path) -> None:
    records = extract_records(api_payload_sample)
    destination = tmp_path / "bronze.csv"

    _ = save_bronze_csv(records, destination)
    first = destination.read_bytes()
    _ = save_bronze_csv(records, destination)
    second = destination.read_bytes()

    assert first == second
