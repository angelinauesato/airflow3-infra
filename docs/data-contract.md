# Data Contract: `ptax_usd_brl`

## 1. Identification

| Property | Value |
| --- | --- |
| **Dataset** | `ptax_usd_brl` |
| **Source** | Banco Central do Brasil (BCB) — PTAX Olinda API |
| **Owner** | Data Quality Team (`@angelinauesato`) |
| **Frequency** | Business days — one PTAX bulletin per business day (no bulletin on weekends/holidays) |
| **Contract version** | 1.0 |
| **Layers** | bronze (raw CSV) → silver (validated daily quotes) → gold (monthly aggregates) |

The contract records what downstream consumers can expect from the dataset. When a
rule changes, bump the version in this file in the same pull request.

## 2. Source

- Endpoint: `https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata` (PTAX
  `CotacaoDolarPeriodo` resource, JSON).
- The API returns Portuguese keys (`cotacaoCompra`, `cotacaoVenda`,
  `dataHoraCotacao`); `ptax_pipeline.ingestion.extract_records` translates them to
  English (`buy_price`, `sell_price`, `quote_datetime`).
- Bronze files: `data/bronze/usd_brl_<start>_<end>.csv`.

## 3. Schema (Silver layer)

| Column | Type | Rule | Criticality |
| --- | --- | --- | --- |
| `quote_date` | `date` | Quote date parsed from `quote_datetime`; one row per day | `blocker` |
| `buy_rate` | `float` | Buy rate (BRL per USD); comma accepted as decimal separator | `blocker` |
| `sell_rate` | `float` | Sell rate (BRL per USD); must be greater than or equal to `buy_rate` | `blocker` |
| `spread` | `float` | `sell_rate - buy_rate`, rounded to 6 decimals; between `0` and `0.1` | `warning` |

A helper column `weekday` is added while validating the pandas frame and is not
part of the persisted silver CSV.

## 4. Source and freshness rules (bronze gate)

Checked by `run_source_gate` on the raw records before any transformation.

| Rule | Condition | Criticality | Constant |
| --- | --- | --- | --- |
| **Raw schema** | Fields equal `buy_price`, `sell_price`, `quote_datetime` (no missing, no unexpected) | `blocker` | `EXPECTED_FIELDS` |
| **Volume** | At least 1 record per load | `blocker` | `MIN_EXPECTED_ROWS = 1` |
| **Completeness** | No empty (`None`/blank) value in any required field | `blocker` | `EXPECTED_FIELDS` |
| **Freshness** | Most recent quote is at most 7 days older than the reference date | `blocker` | `FRESHNESS_SLA_DAYS = 7` |

The freshness SLA is linear in days and covers weekends and holidays: if the
newest bulletin is older than 7 days the gate fails.

## 5. Silver expectations (Great Expectations)

Checked by `validate_silver` on the pandas silver frame; `enforce_gate` raises
`CriticalityQualityError` when there is at least one failing `blocker`.

| Expectation | Column | Condition | Criticality |
| --- | --- | --- | --- |
| Column set | all | Columns match `quote_date, buy_rate, sell_rate, spread, weekday` | `blocker` |
| Not null | `quote_date`, `buy_rate`, `sell_rate` | No null values | `blocker` |
| Uniqueness | `quote_date` | One row per date | `blocker` |
| Relationship | `sell_rate`, `buy_rate` | `sell_rate >= buy_rate` | `blocker` |
| Range | `spread` | `0 <= spread <= 0.1` | `warning` |

The Spark variant (`validate_spark`) mirrors these checks and adds range warnings
for `buy_rate`/`sell_rate` outside `[1.0, 10.0]`.

## 6. Rule → implementation → test

| Rule | Implementation | Automated test |
| --- | --- | --- |
| Raw schema | `src/ptax_pipeline/quality/source_check.py::check_schema` | `tests/test_source_check.py::test_schema_ok_when_fields_match` |
| Volume (>= 1) | `src/ptax_pipeline/quality/source_check.py::check_volume` | `tests/test_source_check.py::test_volume_passes_at_boundary` |
| Completeness | `src/ptax_pipeline/quality/source_check.py::check_completeness` | `tests/test_source_check.py::test_completeness_detects_empty_cell` |
| Freshness (7 days) | `src/ptax_pipeline/quality/source_check.py::check_freshness` | `tests/test_source_check.py::test_freshness_fails_when_stale` |
| Gate aggregation | `src/ptax_pipeline/quality/source_check.py::run_source_gate` | `tests/test_source_check.py::test_run_source_gate_raises_on_failure` |
| Column set / not null / uniqueness / relationship / range | `src/ptax_pipeline/quality/expectations.py::build_expectations` | `tests/test_expectations.py` |
| Blocker vs warning gate | `src/ptax_pipeline/quality/criticality.py::enforce_gate` | `tests/test_criticality.py::test_enforce_gates_raises_on_blocking_failure` |
| Spark checks | `src/ptax_pipeline/quality/spark_validation.py::validate_spark` | `tests/test_spark_validation.py` |
| Silver construction | `src/ptax_pipeline/silver.py::build_silver` | `tests/test_silver.py::test_build_silver_applies_gate_and_transform` |
| Gold aggregates | `src/ptax_pipeline/gold.py::build_gold` | `tests/test_gold.py::test_build_gold_aggregates_records_by_month` |
| Sell rate range warning | `src/ptax_pipeline/metrics.py::build_metric_alerts` | `tests/test_metric_range.py` |
| Sell rate drift warning | `src/ptax_pipeline/metrics.py::build_metric_alerts` | `tests/test_metric_drift.py` |

## 7. Metric-level alerts (non-blocking)

Metric alerts are reported to operators and recorded in `ptax.jsonl`; they never
fail the pipeline and never change the gold CSV.

| Alert | Condition | Severity | Implementation |
| --- | --- | --- | --- |
| Sell rate range | `sell_rate_avg` outside `[USD_BRL_MIN, USD_BRL_MAX]` = `[1.0, 10.0]` | `warning` | `ptax_pipeline.metrics.build_metric_alerts` (`sell_rate_range`) |
| Sell rate drift | z-score of `sell_rate_avg` against the recorded runs above 3.0 with at least 5 previous runs | `warning` | `ptax_pipeline.metrics.build_metric_alerts` (`sell_rate_drift`) |

## 8. Change process

1. Open a pull request that changes the rule and this document together.
2. Bump the contract version when a rule is added, removed or tightened.
3. Update the matching row in section 6 so every rule still points at the code
   and the test that enforce it.
