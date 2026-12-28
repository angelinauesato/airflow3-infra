from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import TypedDict


class SilverRecord(TypedDict):
    quote_date: date
    buy_rate: float
    sell_rate: float
    spread: float


SILVER_FIELDS: tuple[str, ...] = (
    "quote_date",
    "buy_rate",
    "sell_rate",
    "spread",
)


class TransformError(ValueError):
    "Transformation error"


def parse_decimal(value: object) -> float:
    if value is None:
        raise TransformError("Decimal value is None")
    if isinstance(value, bool):
        raise TransformError("Decimal value is bool")
    if isinstance(value, (int, float)):
        return float(value)

    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise TransformError("Decimal value is empty")
        text = text.replace(",", ".")
        try:
            return float(text)
        except ValueError as error:
            raise TransformError(f"Decimal value is invalid: {error}") from error

    raise TransformError("Decimal value is not a string or number")


def parse_quote_date(value: object) -> date:
    if value is None:
        raise TransformError("Quote date is None")
    if not isinstance(value, str):
        raise TransformError("Quote date is not a string")

    text = value.strip()
    if not text:
        raise TransformError("Quote date is empty")

    date_part = text.split(" ", 1)[0].split("T", 1)[0]
    try:
        return datetime.strptime(date_part, "%Y-%m-%d").date()
    except ValueError as error:
        raise TransformError(f"Quote date is invalid: {error}") from error


def transform_record(raw: Mapping[str, object]) -> SilverRecord:
    buy_rate = parse_decimal(raw.get("buy_price"))
    sell_rate = parse_decimal(raw.get("sell_price"))
    quote_date = parse_quote_date(raw.get("quote_datetime"))

    if sell_rate < buy_rate:
        raise TransformError("Sell rate is less than buy rate")

    return {
        "quote_date": quote_date,
        "buy_rate": buy_rate,
        "sell_rate": sell_rate,
        "spread": round(sell_rate - buy_rate, 6),
    }


def transform_records(raw: Sequence[Mapping[str, object]]) -> list[SilverRecord]:
    result: list[SilverRecord] = []
    for index, raw_record in enumerate(raw):
        try:
            result.append(transform_record(raw_record))
        except TransformError as error:
            raise TransformError(f"Record {index} is invalid: {error}") from error
    return result
