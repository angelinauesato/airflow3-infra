from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TypedDict

import pandas as pd


class GoldRecord(TypedDict):
    year_month: str
    buy_rate_avg: float
    sell_rate_avg: float
    spread_avg: float
    sell_rate_min: float
    sell_rate_max: float
    bulletin_count: int


GOLD_FIELDS: tuple[str, ...] = (
    "year_month",
    "buy_rate_avg",
    "sell_rate_avg",
    "spread_avg",
    "sell_rate_min",
    "sell_rate_max",
    "bulletin_count",
)


def silver_to_frame(records: Sequence[Mapping[str, object]]) -> pd.DataFrame:
    df = pd.DataFrame(records)
    if df.empty:
        return df
    df["quote_date"] = pd.to_datetime(df["quote_date"])
    for col in ("buy_rate", "sell_rate", "spread"):
        df[col] = pd.to_numeric(df[col])
    return df


def build_gold(silver_records: Sequence[Mapping[str, object]]) -> list[GoldRecord]:
    df = silver_to_frame(silver_records)
    if df.empty:
        return []

    df["year_month"] = df["quote_date"].dt.strftime("%Y-%m")
    aggregated = (
        df.groupby("year_month")
        .agg(
            buy_rate_avg=("buy_rate", "mean"),
            sell_rate_avg=("sell_rate", "mean"),
            spread_avg=("spread", "mean"),
            sell_rate_min=("sell_rate", "min"),
            sell_rate_max=("sell_rate", "max"),
            bulletin_count=("quote_date", "size"),
        )
        .reset_index()
    )
    for col in ("buy_rate_avg", "sell_rate_avg", "spread_avg"):
        aggregated[col] = aggregated[col].round(6)

    return aggregated.to_dict("records")


def write_gold(records: Sequence[Mapping[str, object]], path: Path) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(records, columns=GOLD_FIELDS).to_csv(destination, index=False)
    return destination
