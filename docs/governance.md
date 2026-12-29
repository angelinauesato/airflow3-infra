# Governance

Three pillars back every change in this repository: a **data contract**, clear
**ownership**, and **tests as documentation**.

## 1. Pillars

- **Data contract** — `docs/data-contract.md` defines the dataset, its source,
  schema, quality rules, criticality and the code/test that enforce each rule.
- **Ownership** — `CODEOWNERS` names the team that reviews every change. Today a
  single team owns the whole repository; split the file by area when more teams
  join (e.g. quality, infrastructure, analytics).
- **Tests as documentation** — the pytest suite is the executable specification.
  A rule is only considered enforced when a test names the expected behaviour, so
  the test list doubles as the documentation of what the pipeline guarantees.

## 2. Quality gate

The pipeline has two gates.

### Source gate (bronze → silver)

`ptax_pipeline.quality.source_check.run_source_gate` runs four checks on the raw
records before any transformation: schema, volume, completeness and freshness.
`build_silver` calls it first, so malformed source data never reaches the silver
layer. A failing check raises `QualityGateError` carrying every failed
`CheckResult`.

### Expectation gate (silver → gold)

`ptax_pipeline.quality.expectations.validate_silver` runs the Great Expectations
suite against the silver pandas frame and returns a `ValidationReport`.
`enforce_gate` (in `quality/criticality.py`) raises `CriticalityQualityError`
when the report contains at least one failing `blocker`.

### Criticality: what blocks and what only warns

| Severity | Effect | Examples |
| --- | --- | --- |
| `blocker` | Stops the pipeline (`QualityGateError` / `CriticalityQualityError`) | wrong schema, missing/blank fields, duplicate dates, `sell_rate < buy_rate`, stale data |
| `warning` | Recorded and reported, does not stop the pipeline | `spread` outside `0..0.1`, `buy_rate`/`sell_rate` outside `1..10` (Spark check) |
| `info` | Informational only | — |

Severity is data-driven: expectations carry it in their metadata (`meta={"severity": ...}`),
so a rule can be promoted or demoted without touching the engine.

### Where the result is recorded

Each run appends a JSON line with the report and metrics to
`data/quality_results/ptax.jsonl` and emits alerts through the console alerter
(`ptax_pipeline.observability`); `ptax_pipeline.metrics` adds metric-level alerts
such as drift and the sell-rate-average range (both warnings, never blocking). The Airflow DAG (`dags/ptax_quality/ptax_quality_dag.py`) runs the
same gate in the `validate_quality` task.

### Prioritising what is critical for the business

Blockers are reserved for rules whose failure would corrupt a decision or a
downstream number: the schema, the identity of a row (`quote_date`), and the
relationship between buy and sell. Anything that is useful to know but does not
invalidate the data (a `spread` above the usual range, a rate outside the
expected band) is a warning. When in doubt, start as a warning, measure it in
`ptax.jsonl`, and promote it to a blocker once the expected behaviour is clear.

## 3. Branch protection (`master`)

- Direct pushes to `master` are disabled; every change goes through a pull
  request.
- The CI workflow (`.github/workflows/ci.yml`) must pass before a pull request
  can be merged: `ruff` lint, `mypy` type check, `pytest` with coverage and the
  dry run to Silver; the branch must also be up to date with `master` (strict).
- Review requirement: this is a solo repository, so the required approving
  reviews count is 0 — the green CI check is the gate. `CODEOWNERS` still records
  who is responsible for the code and the review requirement can be turned back
  on when a second maintainer joins.
- Force pushes and branch deletion are blocked.
- The quality gate is part of the test suite, so a rule that is violated is a
  red check, not a comment in code review.

## 4. Continuous integration

`.github/workflows/ci.yml` runs on every push to `master`/`main` and on every
pull request:

1. Set up Python 3.12 and install the test dependencies.
2. `ruff check .` — lint.
3. `mypy .` — type check (`src` and `tests`).
4. `pytest --cov=ptax_pipeline` — unit, integration and DAG tests with coverage
   (tests that need Airflow, PySpark or Great Expectations skip automatically when
   the dependency is not installed, via `pytest.importorskip`).
5. `python scripts/dry_run_silver.py` — dry run of the pipeline up to the Silver
   layer (source quality gate + bronze → silver transform) on synthetic records,
   with no network access.

The checks in the pull request are the contract of the repository: lint, types,
tests, coverage.
