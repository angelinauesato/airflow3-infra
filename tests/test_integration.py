from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import requests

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


def test_fetch_period_propagates_http_error(fake_session_error: FakeSession) -> None:
    with pytest.raises(requests.HTTPError):
        fetch_period(date(2022, 1, 1), date(2022, 1, 2), session=fake_session_error)


def test_ingest_period_end_to_end(fake_session: FakeSession, tmp_path: Path) -> None:
    destination = ingest_period(
        date(2022, 1, 1), date(2022, 1, 2), session=fake_session, output_dir=tmp_path
    )

    assert destination.exists()
    lines = destination.read_text(encoding="utf-8").strip().splitlines()
    assert lines[0] == "buy_price,sell_price,quote_datetime"
    assert len(lines) - 1 == 2


def test_save_bronze_is_idempotent(api_payload_sample: dict[str, object], tmp_path: Path) -> None:
    records = extract_records(api_payload_sample)
    destination = tmp_path / "bronze.csv"

    _ = save_bronze_csv(records, destination)
    first = destination.read_bytes()
    _ = save_bronze_csv(records, destination)
    second = destination.read_bytes()

    assert first == second
