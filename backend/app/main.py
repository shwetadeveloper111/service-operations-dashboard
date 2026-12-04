"""FastAPI routes and aggregation logic for the service usage dashboard."""

from collections import defaultdict
from datetime import date
from functools import lru_cache
import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware


DATA_PATH = Path(os.getenv("DATA_PATH", "/app/data/service-usage.json"))
app = FastAPI(title="Service Usage Dashboard", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@lru_cache(maxsize=1)
def load_rows() -> list[dict[str, Any]]:
    """Load sample rows, normalize service names, and remove exact duplicates."""
    if not DATA_PATH.exists():
        raise RuntimeError(f"Usage data file not found: {DATA_PATH}")
    try:
        raw_rows = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read usage data: {exc}") from exc
    if not isinstance(raw_rows, list):
        raise RuntimeError("Usage data must be a JSON array")

    cleaned: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for raw in raw_rows:
        if not isinstance(raw, dict):
            continue
        row = dict(raw)
        service = row.get("service")
        if isinstance(service, str):
            row["service"] = service.strip().lower()
        # The dataset is a fixed snapshot; a sorted representation identifies
        # genuinely repeated records without merging distinct regional readings.
        fingerprint = tuple(sorted((key, json.dumps(value, sort_keys=True)) for key, value in row.items()))
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        cleaned.append(row)
    return cleaned


def valid_cost(value: Any) -> bool:
    """Return whether a cost is numeric and non-negative."""
    return isinstance(value, (int, float)) and value >= 0


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report API readiness and the number of cleaned data rows."""
    try:
        row_count = len(load_rows())
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"status": "ok", "rows": str(row_count)}


@app.get("/api/services")
def services() -> dict[str, list[str]]:
    """Return the sorted, normalized service names available to filter."""
    try:
        names = sorted({row["service"] for row in load_rows() if isinstance(row.get("service"), str)})
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"services": names}


@app.get("/api/dashboard")
def dashboard(
    service: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    q: str | None = None,
) -> dict[str, Any]:
    """Return filtered KPI totals, daily rows, and any recent reliability insight.

    Args:
        service: Optional service name, or ``all`` for every service.
        start_date: Optional inclusive lower date bound in YYYY-MM-DD format.
        end_date: Optional inclusive upper date bound in YYYY-MM-DD format.
        q: Optional case-insensitive substring matched against service and region.
    """
    try:
        rows = load_rows()
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    selected = service.strip().lower() if service else None
    if selected == "all":
        selected = None
    if selected and not any(row.get("service") == selected for row in rows):
        raise HTTPException(status_code=404, detail="Unknown service")

    try:
        start = date.fromisoformat(start_date) if start_date else None
        end = date.fromisoformat(end_date) if end_date else None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Dates must use YYYY-MM-DD format") from exc
    if start and end and start > end:
        raise HTTPException(status_code=400, detail="start_date must be on or before end_date")

    search = q.strip().lower() if q else ""
    filtered = []
    for row in rows:
        if selected and row.get("service") != selected:
            continue
        row_date = row.get("date")
        if start_date and (not isinstance(row_date, str) or row_date < start_date):
            continue
        if end_date and (not isinstance(row_date, str) or row_date > end_date):
            continue
        if search and search not in f"{row.get('service', '')} {row.get('region', '')}".lower():
            continue
        filtered.append(row)

    total_requests = sum(row.get("requests", 0) for row in filtered if isinstance(row.get("requests"), (int, float)))
    total_errors = sum(row.get("errors", 0) for row in filtered if isinstance(row.get("errors"), (int, float)))
    valid_cost_rows = [row for row in filtered if valid_cost(row.get("cost_usd"))]
    total_cost = sum(row["cost_usd"] for row in valid_cost_rows)

    by_day: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in filtered:
        row_day, name = row.get("date"), row.get("service")
        if isinstance(row_day, str) and isinstance(name, str):
            by_day[(row_day, name)].append(row)

    daily = []
    for (row_day, name), items in sorted(by_day.items()):
        requests = sum(item.get("requests", 0) for item in items if isinstance(item.get("requests"), (int, float)))
        errors = sum(item.get("errors", 0) for item in items if isinstance(item.get("errors"), (int, float)))
        latencies = [item["p95_ms"] for item in items if isinstance(item.get("p95_ms"), (int, float))]
        costs = [item["cost_usd"] for item in items if valid_cost(item.get("cost_usd"))]
        daily.append(
            {
                "date": row_day,
                "service": name,
                "requests": requests,
                "errors": errors,
                "errorRate": errors / requests if requests else None,
                # Across regions, show the highest reported regional p95.
                "p95Ms": max(latencies) if latencies else None,
                "costUsd": sum(costs),
                "excludedCostRows": sum(1 for item in items if isinstance(item.get("cost_usd"), (int, float)) and item["cost_usd"] < 0),
            }
        )

    dates = [entry["date"] for entry in daily]
    unique_dates = sorted(set(dates))
    insight = None
    if len(unique_dates) >= 14:
        previous_dates = set(unique_dates[-14:-7])
        recent_dates = set(unique_dates[-7:])
        service_days: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for entry in daily:
            service_days[entry["service"]].append(entry)

        candidates = []
        for name, entries in service_days.items():
            previous = [entry for entry in entries if entry["date"] in previous_dates]
            recent = [entry for entry in entries if entry["date"] in recent_dates]
            previous_requests = sum(entry["requests"] for entry in previous)
            recent_requests = sum(entry["requests"] for entry in recent)
            if not previous_requests or not recent_requests:
                continue
            previous_rate = sum(entry["errors"] for entry in previous) / previous_requests
            recent_rate = sum(entry["errors"] for entry in recent) / recent_requests
            change = recent_rate - previous_rate
            # Surface a callout only for a meaningful rise of at least 0.3 percentage points.
            if change >= 0.003 and recent_rate > previous_rate * 1.25:
                candidates.append((change, name, previous_rate, recent_rate))
        if candidates:
            change, name, previous_rate, recent_rate = max(candidates)
            insight = {
                "service": name,
                "previousErrorRate": previous_rate,
                "recentErrorRate": recent_rate,
                "changePercentagePoints": change * 100,
                "previousStart": unique_dates[-14],
                "previousEnd": unique_dates[-8],
                "recentStart": unique_dates[-7],
                "recentEnd": unique_dates[-1],
            }

    return {
        "selectedService": selected or "all",
        "periodStart": min(dates) if dates else None,
        "periodEnd": max(dates) if dates else None,
        "daysInPeriod": len(unique_dates),
        "metrics": {
            "requests": total_requests,
            "errors": total_errors,
            "errorRate": total_errors / total_requests if total_requests else None,
            "costUsd": total_cost,
            "excludedCostRows": sum(1 for row in filtered if isinstance(row.get("cost_usd"), (int, float)) and row["cost_usd"] < 0),
        },
        "insight": insight,
        "daily": daily,
    }
