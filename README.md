# airflow3-infra — study lab (Airflow 3 + PySpark + Postgres + pgAdmin + MinIO)

[![CI](https://github.com/angelinauesato/airflow3-infra/actions/workflows/ci.yml/badge.svg)](https://github.com/angelinauesato/airflow3-infra/actions/workflows/ci.yml)

Docker stack for studying Airflow 3 and Data Engineering. The `dags/` directory
is organized **by course/topic**, and each course has its own subdirectory.

## Course

- [Engenharia de Dados: qualidade de dados e testes automatizados — Alura](https://www.alura.com.br/curso-online-engenharia-de-dados-qualidade-de-dados-e-testes-automatizados)

## Docs

- [`docs/data-contract.md`](docs/data-contract.md) — data contract: identification, silver schema, source/freshness rules, criticality and the rule → code → test map.
- [`docs/governance.md`](docs/governance.md) — governance: quality gate, blocker vs warning policy, ownership (`CODEOWNERS`), branch protection and what CI runs.
- [`CODEOWNERS`](CODEOWNERS) — reviewer for every path in the repository.

## Layout

```
airflow3-infra/
├── docker-compose.yaml          # Airflow 3 (api-server, scheduler, dag-processor),
│                                # Postgres, pgAdmin, MinIO (RustFS), Spark master/worker, pipeline
├── Dockerfile                   # Airflow base image with Java 21, PySpark, conda-forge PyArrow
├── requirements.txt             # shared Python dependencies (pip)
├── .env                         # passwords and keys (never commit)
├── .github/workflows/ci.yml     # CI: ruff, mypy, pytest with coverage
├── CODEOWNERS                   # reviewer for every path
├── docs/
│   ├── data-contract.md         # data contract and rule → code → test map
│   └── governance.md            # quality gate, ownership, branch protection
├── dags/
│   └── ptax_quality/            # course: Data Engineering — QA and automated tests
│       └── ptax_quality_dag.py
├── src/
│   └── ptax_pipeline/           # pipeline Python package (importable from the DAGs)
├── tests/                       # pytest suite (runs inside the `pipeline` container)
├── data/
│   ├── bronze/ silver/ gold/ quality_results/
├── logs/                        # Airflow logs
├── plugins/
├── scripts/
│   └── dry_run_silver.py        # CI dry run: gate + bronze → silver on synthetic records
└── pyproject.toml               # pytest (pythonpath=src) + ruff/mypy
```

## Bringing the stack up

```bash
# from the repository root
cp .env.example .env       # then edit .env with your own passwords/keys
docker compose up -d --build
docker compose ps          # wait until everything is Up (postgres/minio "healthy")
```

## Server stack

`docker-compose.server.yaml` is the server variant: Postgres always on (the shared
database for the study projects), Airflow 3 and Spark behind profiles, pgAdmin and
MinIO/RustFS optional, every port bound to `127.0.0.1`, and the Airflow image built
from `Dockerfile.server` (pip wheels, no conda-forge env):

```bash
docker compose -f docker-compose.server.yaml up -d                                   # postgres
docker compose -f docker-compose.server.yaml --profile airflow --profile spark up -d --build
docker compose -f docker-compose.server.yaml --profile tools up -d                   # + pgAdmin
docker compose -f docker-compose.server.yaml --profile s3 up -d                      # + MinIO/RustFS
```

It reuses the same `.env` and the same `postgres-db-volume`, so a server that ran
the full stack keeps its databases when switching. The desktop keeps using
`docker compose up -d --build` (full stack, `Dockerfile`).

### Services and ports

| Service         | URL                          |
| --------------- | ---------------------------- |
| Airflow UI      | http://localhost:8080        |
| Spark UI        | http://localhost:8081        |
| pgAdmin         | http://localhost:5050        |
| MinIO API       | http://localhost:9000        |
| MinIO Console   | http://localhost:9001        |

Airflow user: `admin` / password in `_AIRFLOW_WWW_USER_PASSWORD` in `.env`.

## Running the course tests

```bash
docker compose exec pipeline pytest
# single test:
docker compose exec pipeline pytest tests/test_dag.py
# run the DAG without waiting for the schedule:
docker compose exec airflow-scheduler airflow dags test ptax_quality_pipeline 2026-12-23
```

## dbt in the stack (study projects)

The Airflow image also carries `dbt-core` + `dbt-postgres` in an isolated venv
(`/opt/dbt-venv`, `dbt` on `PATH`). On the server, the `dbt` service (profile `dbt`)
mounts a sibling dbt project (default `../olist`) and points it at the stack's
Postgres:

```bash
docker compose -f docker-compose.server.yaml --profile dbt up -d
docker compose -f docker-compose.server.yaml --profile dbt exec dbt dbt build
```

Set `OLIST_REPO_PATH` to use another project directory. dbt v2 (Fusion) has no
Postgres adapter yet, so Postgres projects stay on dbt v1 (`dbt-core` 1.12 +
`dbt-postgres` 1.11).

## Adding a new course/topic

1. Create `dags/<pipeline-name>/` (e.g. `dags/ptax_quality/`) and put the DAG `.py`
   files in it. Name the folder after the pipeline (no spaces; prefer underscores),
   not the course; record the course/topic in this README.
2. Reusable Python packages go in `src/` (already on `PYTHONPATH` as
   `/opt/airflow/project/src`).
3. Tests go in `tests/`; run `docker compose exec pipeline pytest`.

Airflow scans `dags/` recursively, so any subdirectory works — no compose change
needed.

## Notes about this machine

- **AMD Phenom II CPU (no AVX/SSE4.2):** PyPI wheels of `numpy>=2` and
  `pyarrow` die with `Illegal instruction`. That is why the `Dockerfile` builds a
  conda-forge environment (`/opt/pyarrow-env`) with `pyarrow=14.0.2`,
  `numpy=1.26.4`, `pandas=2.1.4` and `scipy=1.13.1`, and the compose file puts
  that `site-packages` on `PYTHONPATH` and `/opt/pyarrow-env/lib` on
  `LD_LIBRARY_PATH`. Do not bump those to numpy 2.x without testing
  `import pyarrow`.
- **MinIO/RustFS:** `MINIO_ROOT_PASSWORD` in `.env` must be at least 8
  characters, otherwise the `minio` container exits on start.
- **Disk:** Docker Desktop's VM disk lives in `~/.docker/desktop/vms`. If the
  `/home` partition is small (as on the machine this was built on), the build
  can fill it up; consider moving the disk image to a larger disk
  (`DataFolder` in `~/.docker/desktop/settings-store.json`).
