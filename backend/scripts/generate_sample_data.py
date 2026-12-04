"""Generate the deterministic, synthetic service usage dataset used by the demo."""

from datetime import date, timedelta
import json
from pathlib import Path
import random
from typing import Any


OUTPUT_PATH = Path(__file__).resolve().parents[1] / "data" / "service-usage.json"
FIRST_DAY = date(2026, 11, 1)
DAY_COUNT = 30
RANDOM_SEED = 20261204
SERVICES = {
    "identity": {"region": "ap-south-1", "requests": 121_000, "error_rate": 0.0018, "p95_ms": 96, "cost_per_1k": 0.18},
    "checkout": {"region": "eu-west-2", "requests": 71_000, "error_rate": 0.0042, "p95_ms": 215, "cost_per_1k": 0.92},
    "catalog": {"region": "us-west-2", "requests": 177_000, "error_rate": 0.005, "p95_ms": 158, "cost_per_1k": 0.44},
    "ledger": {"region": "us-east-2", "requests": 54_000, "error_rate": 0.0016, "p95_ms": 137, "cost_per_1k": 0.62},
    "notifications": {"region": "eu-west-2", "requests": 292_000, "error_rate": 0.0031, "p95_ms": 72, "cost_per_1k": 0.11},
    "media-transform": {"region": "us-west-2", "requests": 46_000, "error_rate": 0.0085, "p95_ms": 438, "cost_per_1k": 0.76},
    "analytics": {"region": "ap-south-1", "requests": 29_000, "error_rate": 0.0062, "p95_ms": 612, "cost_per_1k": 0.53},
    "edge-router": {"region": "us-east-2", "requests": 519_000, "error_rate": 0.0011, "p95_ms": 51, "cost_per_1k": 0.08},
}


def generate_rows() -> list[dict[str, Any]]:
    """Build 30 days of reproducible sample usage with a few deliberate data quirks."""
    rng = random.Random(RANDOM_SEED)
    rows: list[dict[str, Any]] = []
    for day_offset in range(DAY_COUNT):
        day = (FIRST_DAY + timedelta(days=day_offset)).isoformat()
        for service, profile in SERVICES.items():
            requests = int(profile["requests"] * rng.uniform(0.78, 1.22))
            error_rate = profile["error_rate"]
            if service == "catalog" and day_offset >= 23:
                error_rate = 0.026
            errors = round(requests * error_rate * rng.uniform(0.92, 1.08))
            cost = round(requests * profile["cost_per_1k"] / 1_000, 2)
            p95_ms = max(20, profile["p95_ms"] + rng.randint(-18, 22))
            if (service, day_offset) in {("identity", 4), ("catalog", 18)}:
                p95_ms = None
            if service == "analytics" and day_offset == 7:
                cost = -7.25

            # Include a one-off capitalization variant; a matching lower-case
            # duplicate is appended below to exercise normalization and dedupe.
            service_label = "Catalog" if service == "catalog" and day_offset == 5 else service
            rows.append(
                {
                    "date": day,
                    "service": service_label,
                    "region": profile["region"],
                    "requests": requests,
                    "errors": errors,
                    "p95_ms": p95_ms,
                    "cost_usd": cost,
                }
            )

    case_variant = next(row for row in rows if row["service"] == "Catalog")
    rows.append({**case_variant, "service": "catalog"})
    return rows


def main() -> None:
    """Write the generated sample data to the backend's runtime data path."""
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(generate_rows(), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote synthetic usage data to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
