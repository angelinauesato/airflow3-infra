from __future__ import annotations

from datetime import date

import pytest

from ptax_pipeline.ingestion import (
    build_period_url,
    extract_records,
)


def test_extract_records_returns_all_bulletins(
    api_payload_sample: dict[str, object],
) -> None:
    """
    Given a payload with a list of bulletins, when extracting records,
    then the records are returned.
    """
    records = extract_records(api_payload_sample)
    assert len(records) == 2


def test_extract_records_keeps_bulletin_fields(
    api_payload_sample: dict[str, object],
) -> None:
    """
    Given a payload with a list of bulletins, when extracting records,
    then the records are returned.
    """
    records = extract_records(api_payload_sample)
    assert records[0]["buy_price"] == 5.10
    assert records[0]["sell_price"] == 5.12
    assert records[0]["quote_datetime"] == "2022-01-01T00:00:00"


def test_extract_records_fails_without_value_key() -> None:
    """
    Given a payload without a value key, when extracting records,
    then an exception is raised.::
    """
    with pytest.raises(ValueError):
        extract_records({"other": "value"})


def test_build_period_url_uses_american_date_format() -> None:
    """
    Given a date, when building a period url,
    then the url is built using the american date format.
    """
    url = build_period_url(date(2022, 1, 1), date(2022, 2, 2))
    assert "@dataInicial='01-01-2022'" in url
    assert "@dataFinalCotacao='02-02-2022'" in url
    assert "$format=json" in url


def test_build_period_url_rejects_inverted_period() -> None:
    """
    Given a date, when building a period url,
    then an exception is raised when the period is inverted.
    """
    with pytest.raises(ValueError):
        build_period_url(date(2022, 2, 2), date(2022, 1, 1))
