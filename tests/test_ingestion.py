from __future__ import annotations

from datetime import date

import pytest
import requests

from ptax_pipeline.ingestion import (
    _build_default_session,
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
    then the records keep the translated field names.
    """
    records = extract_records(api_payload_sample)
    assert records[0]["buy_price"] == 5.10
    assert records[0]["sell_price"] == 5.12
    assert records[0]["quote_datetime"] == "2022-01-01T00:00:00"


def test_extract_records_fails_without_value_key() -> None:
    """
    Given a payload without a value key, when extracting records,
    then a ValueError is raised.
    """
    with pytest.raises(ValueError, match="value key"):
        extract_records({"other": "value"})


def test_extract_records_rejects_non_mapping_payload() -> None:
    with pytest.raises(TypeError, match="payload must be a mapping"):
        extract_records([{"cotacaoCompra": 5.10}])


def test_extract_records_rejects_non_list_value(
    api_payload_sample: dict[str, object],
) -> None:
    with pytest.raises(TypeError, match="value must be a list"):
        extract_records({"value": api_payload_sample})


def test_extract_records_rejects_non_mapping_record() -> None:
    with pytest.raises(TypeError, match="record must be a mapping"):
        extract_records({"value": [["cotacaoCompra", 5.10]]})


def test_extract_records_rejects_record_missing_fields() -> None:
    payload = {"value": [{"cotacaoCompra": 5.10, "cotacaoVenda": 5.12}]}

    with pytest.raises(ValueError, match="record 0 is missing fields"):
        extract_records(payload)


def test_extract_records_accepts_empty_value_list() -> None:
    assert extract_records({"value": []}) == []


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


def test_build_default_session_mounts_https_retry_adapter() -> None:
    session = _build_default_session()

    assert isinstance(session, requests.Session)
    adapter = session.get_adapter("https://olinda.bcb.gov.br/")
    assert adapter is not None
    retry = getattr(adapter, "max_retries", None)
    assert retry is not None
    assert retry.total == 3
    assert retry.status_forcelist == [429, 500, 502, 503, 504]
    assert "GET" in retry.allowed_methods
    session.close()
