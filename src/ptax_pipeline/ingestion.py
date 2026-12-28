from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping
from datetime import date
from pathlib import Path
from typing import Protocol, TypedDict, cast

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .config import BCB_FIELD_MAP, BCB_PTAX_BASE_URL, BRONZE_DIR, EXPECTED_FIELDS, REQUEST_TIMEOUT


class RawRecord(TypedDict):
    buy_price: float
    sell_price: float
    quote_datetime: str


class Response(Protocol):
    def json(self) -> object: ...
    def raise_for_status(self) -> None: ...


class HttpClient(Protocol):
    def get(self, url: str, *, timeout: float | None = None) -> Response: ...


def build_period_url(start: date, end: date) -> str:
    if end < start:
        raise ValueError("end date must be after start date")

    start_str = start.strftime("%m-%d-%Y")
    end_str = end.strftime("%m-%d-%Y")
    resource = "CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)"
    query = f"@dataInicial='{start_str}'&@dataFinalCotacao='{end_str}'&$format=json"
    return f"{BCB_PTAX_BASE_URL}/{resource}?{query}"


def extract_records(payload: object) -> list[RawRecord]:
    if not isinstance(payload, Mapping):
        raise TypeError("payload must be a mapping")

    if "value" not in payload:
        raise ValueError("payload must contain a value key")

    value = payload["value"]
    if not isinstance(value, list):
        raise TypeError("value must be a list")
    value = cast(list[object], value)

    records: list[RawRecord] = []
    for index, record in enumerate(value):
        if not isinstance(record, Mapping):
            raise TypeError("record must be a mapping")
        missing = [field for field in BCB_FIELD_MAP if field not in record]
        if missing:
            raise ValueError(f"record {index} is missing fields {missing}")
        normalized = {target: record[source] for source, target in BCB_FIELD_MAP.items()}
        records.append(cast(RawRecord, normalized))
    return records


def _build_default_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=0.1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def fetch_period(start: date, end: date, *, session: HttpClient | None = None) -> list[RawRecord]:
    url = build_period_url(start, end)
    client: HttpClient = session if session is not None else _build_default_session()
    response = client.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return extract_records(response.json())


def save_bronze_csv(records: Iterable[Mapping[str, object]], destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=EXPECTED_FIELDS)
        writer.writeheader()
        for record in records:
            writer.writerow({field: record.get(field) for field in EXPECTED_FIELDS})

    return destination


def ingest_period(
    start: date, end: date, *, output_dir: Path = BRONZE_DIR, session: HttpClient | None = None
) -> Path:
    records = fetch_period(start, end, session=session)
    filename = f"usd_brl_{start.isoformat()}_{end.isoformat()}.csv"
    destination = Path(output_dir) / filename
    return save_bronze_csv(records, destination)
