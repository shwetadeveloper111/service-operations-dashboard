# Service Operations Dashboard

A React dashboard backed by a FastAPI service for reviewing daily usage across eight synthetic services.

## Run the app

Requires Docker with Docker Compose. From the repository root:

```bash
docker compose up --build
```

Open [http://localhost:8080](http://localhost:8080). The API is also available at [http://localhost:8000](http://localhost:8000), with interactive docs at `/docs`. Stop the app with `Ctrl+C`.

## Dashboard features

- Total requests, weighted error rate, and total spend for the selected data.
- Filters by service and date range.
- Search across service names and regions.
- Daily request volume chart and a daily service table with 10 rows per page.
- A callout when a service's weighted error rate rises by at least 0.3 percentage points and more than 25% between the latest seven days and the seven days before them. It is hidden when fewer than 14 days are selected or no service meets both thresholds.

The table's p95 latency is the highest available regional p95 for that service and day. Missing p95 values appear as a dash. Exact duplicate rows are counted once. Negative costs are excluded from spend totals and marked in the table.

## Sample data

`backend/data/service-usage.json` contains deterministic synthetic data generated for this project. It replaces the original take-home dataset and contains no employer-provided values. The sample intentionally includes a capitalization variant, an exact duplicate, two missing p95 values, one negative cost, and a rising error rate for `catalog` so the cleanup and insight behavior can be exercised.

To generate a fresh repeatable version of the sample file:

```bash
python backend/scripts/generate_sample_data.py
```

You can also edit `backend/data/service-usage.json` directly. Keep it as a JSON array of records with these fields:

| Field | Type | Notes |
| --- | --- | --- |
| `date` | string | ISO date, `YYYY-MM-DD` |
| `service` | string | Service name |
| `region` | string | Region name |
| `requests` | integer | Request count |
| `errors` | integer | Error count |
| `p95_ms` | integer or `null` | Regional p95 latency in milliseconds |
| `cost_usd` | number | Cost in USD |

The API image copies this file during its build. After editing or regenerating it, rebuild/restart with `docker compose up --build` for the running API to load the new data. Use only synthetic or otherwise approved data in this public repository; do not add secrets, personal data, or employer production metrics.

## API

- `GET /api/health` — readiness and cleaned row count.
- `GET /api/services` — normalized service names.
- `GET /api/dashboard` — KPIs, daily rows, and optional insight.

Dashboard query parameters are optional: `service`, inclusive `start_date`, inclusive `end_date`, and `q` (case-insensitive search over service and region). Example:

```text
/api/dashboard?service=catalog&start_date=2026-11-10&end_date=2026-11-30&q=us-west
```

## Run the backend tests

Use a Python 3.10+ virtual environment so dependencies stay separate from the system Python. Run the commands for your operating system from the repository root. Activation is not required.

**macOS and Linux** (use `python` instead of `python3` if that is your Python 3 command):

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m unittest discover -s backend/tests -v
```

**Windows** (PowerShell or Command Prompt):

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
```

The `.venv/` directory is ignored by Git. If your Python installation does not include the `venv` module, install the matching Python venv support for that installation, then rerun the commands.

Alternatively, with the app running in Docker Compose, use:

```bash
docker compose exec backend python -m unittest discover -s tests -v
```

The tests cover every API route, KPI aggregation, normalization and deduplication, missing data and negative cost handling, service/date/search filtering, invalid requests, and the worsening-service insight. They also confirm the checked-in synthetic dataset is loadable.
