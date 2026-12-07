import json
from datetime import date
from pathlib import Path
from unittest.mock import Mock
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import handler
import remaining


def invoke_filter():
    return handler.lambda_handler({"routeKey": "GET /v1/kpis/filter-options", "rawQueryString": ""}, None)


def test_published_coverage_uses_cutoff(monkeypatch):
    monkeypatch.setenv("SALES_DATA_VERIFIED", "true")
    cur = Mock()
    cur.fetchone.side_effect = [{"fecha_corte": date(2026, 9, 30)}, {"first_date": 20250101, "last_date": 20261001}]
    assert handler.get_sales_coverage(cur) == (date(2025, 1, 1), date(2026, 9, 30))


def test_filter_options_published_coverage(monkeypatch):
    monkeypatch.setenv("CATALOG_DATA_VERIFIED", "true")
    monkeypatch.setenv("SALES_DATA_VERIFIED", "true")
    coverage = {"startDate": "2025-01-01", "endDate": "2026-09-30"}
    run = Mock(return_value=(coverage, [[{"kind": "departments", "id": "15", "name": "Boyaca"}]]))
    monkeypatch.setattr(remaining, "run", run)
    response = invoke_filter()
    assert response["statusCode"] == 200
    assert json.loads(response["body"])["data"]["salesCoverage"] == coverage
    run.assert_called_once_with({}, "filter_options", include_coverage=True)


def test_filter_options_unverified_sales(monkeypatch):
    monkeypatch.setenv("CATALOG_DATA_VERIFIED", "true")
    monkeypatch.delenv("SALES_DATA_VERIFIED", raising=False)
    monkeypatch.setattr(remaining, "run", Mock(return_value=[[]]))
    response = invoke_filter()
    assert response["statusCode"] == 200
    assert json.loads(response["body"])["data"]["salesCoverage"] is None


def test_products_query_filename(monkeypatch):
    monkeypatch.setenv("BRAND_DATA_VERIFIED", "true")
    monkeypatch.setattr(remaining, "validate_sales_filters", lambda *args: {"limit": "5"})
    def run(params, *names):
        assert all((remaining.Q / (name + ".sql")).is_file() for name in names)
        return [], [], [{"share": None}]
    monkeypatch.setattr(remaining, "run", run)
    response = remaining.products({})
    assert response["statusCode"] == 200
