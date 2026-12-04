"""Integration tests for the dashboard's public FastAPI endpoints."""

import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import main


class DashboardApiTests(unittest.TestCase):
    """Exercise API responses against a controlled synthetic fixture."""

    def setUp(self):
        """Create a temporary fixture file and direct the API to use it."""
        main.load_rows.cache_clear()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_file = Path(self.temp_dir.name) / "usage.json"
        self.path_patch = patch.object(main, "DATA_PATH", self.data_file)
        self.path_patch.start()
        self.client = TestClient(main.app)
        self.write_rows(self.fixture_rows())

    def tearDown(self):
        """Restore the configured dataset path and remove temporary data."""
        self.path_patch.stop()
        self.temp_dir.cleanup()
        main.load_rows.cache_clear()

    def fixture_rows(self):
        """Return two synthetic services across 14 days with testable edge cases."""
        rows = []
        first_day = date(2026, 11, 1)
        for offset in range(14):
            day = (first_day + timedelta(days=offset)).isoformat()
            catalog_rate = 0.01 if offset < 7 else 0.03
            catalog = {
                "date": day,
                "service": "Catalog" if offset == 0 else "catalog",
                "region": "us-west-2",
                "requests": 1_000,
                "errors": int(1_000 * catalog_rate),
                "p95_ms": 180,
                "cost_usd": -2.0 if offset == 2 else 2.5,
            }
            identity = {
                "date": day,
                "service": "identity",
                "region": "eu-west-2",
                "requests": 1_000,
                "errors": 1,
                "p95_ms": None if offset == 3 else 82,
                "cost_usd": 1.25,
            }
            rows.extend([catalog, identity])

        # This matches the first record after service-name normalization.
        rows.append({**rows[0], "service": "catalog"})
        return rows

    def write_rows(self, rows):
        """Write fixture records and clear the loader cache for the next request."""
        self.data_file.write_text(json.dumps(rows), encoding="utf-8")
        main.load_rows.cache_clear()

    def test_health_endpoint_reports_cleaned_row_count(self):
        """The health route returns readiness and excludes the duplicate row."""
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "rows": "28"})

    def test_services_endpoint_returns_normalized_names(self):
        """The service route returns normalized, unique, sorted service names."""
        response = self.client.get("/api/services")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"services": ["catalog", "identity"]})

    def test_dashboard_endpoint_returns_expected_kpis_and_insight(self):
        """The unfiltered route calculates totals and detects worsening reliability."""
        response = self.client.get("/api/dashboard")
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["metrics"]["requests"], 28_000)
        self.assertEqual(result["metrics"]["errors"], 294)
        self.assertAlmostEqual(result["metrics"]["errorRate"], 294 / 28_000)
        self.assertEqual(result["metrics"]["costUsd"], 50.0)
        self.assertEqual(result["metrics"]["excludedCostRows"], 1)
        self.assertEqual((result["periodStart"], result["periodEnd"], result["daysInPeriod"]), ("2026-11-01", "2026-11-14", 14))
        self.assertEqual(len(result["daily"]), 28)
        self.assertEqual(result["insight"]["service"], "catalog")
        self.assertAlmostEqual(result["insight"]["previousErrorRate"], 0.01)
        self.assertAlmostEqual(result["insight"]["recentErrorRate"], 0.03)
        missing_latency = next(row for row in result["daily"] if row["service"] == "identity" and row["date"] == "2026-11-04")
        self.assertIsNone(missing_latency["p95Ms"])

    def test_dashboard_service_filter_is_case_insensitive(self):
        """A service filter returns only the normalized matching service."""
        response = self.client.get("/api/dashboard", params={"service": "CATALOG"})
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["selectedService"], "catalog")
        self.assertEqual(result["metrics"]["requests"], 14_000)
        self.assertEqual(result["metrics"]["costUsd"], 32.5)
        self.assertEqual(len(result["daily"]), 14)

    def test_dashboard_date_and_region_search_filters(self):
        """Date bounds and case-insensitive region search apply together."""
        response = self.client.get(
            "/api/dashboard",
            params={"start_date": "2026-11-02", "end_date": "2026-11-04", "q": "US-WEST"},
        )
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["metrics"]["requests"], 3_000)
        self.assertEqual([row["service"] for row in result["daily"]], ["catalog"] * 3)
        self.assertEqual(result["periodStart"], "2026-11-02")
        self.assertEqual(result["periodEnd"], "2026-11-04")

    def test_dashboard_returns_empty_result_for_unmatched_search(self):
        """An unmatched query is a valid empty dashboard response."""
        response = self.client.get("/api/dashboard", params={"q": "no-such-region"})
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["metrics"]["requests"], 0)
        self.assertIsNone(result["periodStart"])
        self.assertIsNone(result["insight"])
        self.assertEqual(result["daily"], [])

    def test_dashboard_rejects_invalid_dates_and_reversed_ranges(self):
        """Invalid date strings and reversed bounds return clear client errors."""
        invalid = self.client.get("/api/dashboard", params={"start_date": "not-a-date"})
        reversed_range = self.client.get(
            "/api/dashboard", params={"start_date": "2026-11-08", "end_date": "2026-11-01"}
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(reversed_range.status_code, 400)

    def test_dashboard_rejects_unknown_service(self):
        """A service name absent from the data returns HTTP 404."""
        response = self.client.get("/api/dashboard", params={"service": "missing"})
        self.assertEqual(response.status_code, 404)

    def test_endpoints_report_missing_data_file(self):
        """The endpoints return server errors when the configured data is missing."""
        self.data_file.unlink()
        main.load_rows.cache_clear()
        self.assertEqual(self.client.get("/api/health").status_code, 503)
        self.assertEqual(self.client.get("/api/services").status_code, 500)
        self.assertEqual(self.client.get("/api/dashboard").status_code, 500)

    def test_generated_sample_data_is_synthetic_and_loadable(self):
        """The checked-in synthetic data keeps all APIs usable and the callout active."""
        sample_path = Path(__file__).resolve().parents[1] / "data" / "service-usage.json"
        with patch.object(main, "DATA_PATH", sample_path):
            main.load_rows.cache_clear()
            health = self.client.get("/api/health").json()
            available = self.client.get("/api/services").json()["services"]
            result = self.client.get("/api/dashboard").json()
        self.assertEqual(health, {"status": "ok", "rows": "240"})
        self.assertEqual(len(available), 8)
        self.assertEqual(result["daysInPeriod"], 30)
        self.assertEqual(len(result["daily"]), 240)
        self.assertEqual(result["insight"]["service"], "catalog")


if __name__ == "__main__":
    unittest.main()
