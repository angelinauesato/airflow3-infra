from __future__ import annotations

import gc
import logging

import pytest
import requests

from ptax_pipeline.ingestion import RawRecord


def pytest_sessionfinish(session: object, exitstatus: int) -> None:
    """Keep py4j from logging after pytest closes its capture streams.

    py4j's ClientServer.__del__ always logs "Closing down clientserver
    connection"; when the gateway is only garbage-collected during interpreter
    shutdown, that record hits a handler whose stream is already closed and
    pytest prints a noisy "--- Logging error ---" traceback after the summary.
    Collect the gateway while streams are still open and detach py4j loggers
    from the root handlers.
    """
    gc.collect()
    for name in ("py4j", "py4j.clientserver", "py4j.java_gateway"):
        logging.getLogger(name).propagate = False


class FakeResponse:
    def __init__(self, json_data: object, status_code: int = 200) -> None:
        self._json_data = json_data
        self.status_code = status_code

    def json(self) -> object:
        return self._json_data

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTPError: {self.status_code}")


class FakeSession:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, float | None]] = []

    def get(self, url: str, *, timeout: float | None = None) -> FakeResponse:
        self.calls.append((url, timeout))
        return self.response


@pytest.fixture
def api_payload_sample() -> dict[str, object]:
    # Raw BCB Olinda API payload: Portuguese keys, exactly as the API returns.
    return {
        "@odata.context": "https://.../$metadata#_CotacaoDolarPeriodo",
        "value": [
            {
                "cotacaoCompra": 5.10,
                "cotacaoVenda": 5.12,
                "dataHoraCotacao": "2022-01-01T00:00:00",
            },
            {
                "cotacaoCompra": 5.11,
                "cotacaoVenda": 5.12,
                "dataHoraCotacao": "2022-02-01T00:00:00",
            },
        ],
    }


@pytest.fixture
def raw_record() -> RawRecord:
    return {
        "buy_price": 5.10,
        "sell_price": 5.12,
        "quote_datetime": "2022-01-01T00:00:00",
    }


@pytest.fixture
def raw_record_csv() -> dict[str, str]:
    return {
        "buy_price": "5.10",
        "sell_price": "5.12",
        "quote_datetime": "2022-01-01T00:00:00",
    }


@pytest.fixture
def fake_session(api_payload_sample: dict[str, object]) -> FakeSession:
    return FakeSession(FakeResponse(api_payload_sample, status_code=200))


@pytest.fixture
def fake_session_error(api_payload_sample: dict[str, object]) -> FakeSession:
    return FakeSession(FakeResponse({"error": "unavailable"}, status_code=500))
