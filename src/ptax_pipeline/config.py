from __future__ import annotations

from pathlib import Path

BCB_PTAX_BASE_URL = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata"

# The BCB Olinda API returns Portuguese keys; map them to English when the
# payload is extracted so the rest of the pipeline only uses English names.
BCB_FIELD_MAP: dict[str, str] = {
    "cotacaoCompra": "buy_price",
    "cotacaoVenda": "sell_price",
    "dataHoraCotacao": "quote_datetime",
}

EXPECTED_FIELDS: tuple[str, ...] = tuple(BCB_FIELD_MAP.values())

REQUEST_TIMEOUT = 30

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
BRONZE_DIR = DATA_DIR / "bronze"
SILVER_DIR = DATA_DIR / "silver"
GOLD_DIR = DATA_DIR / "gold"

FRESHNESS_SLA_DAYS = 7
MIN_EXPECTED_ROWS = 1

# Plausible band for the USD/BRL rate, used by the Spark range checks and the
# non-blocking sell-rate-average range warning.
USD_BRL_MIN = 1.0
USD_BRL_MAX = 10.0
