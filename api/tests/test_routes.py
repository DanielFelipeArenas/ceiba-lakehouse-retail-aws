
import json
import os
import sys
from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1])
)

import handler


DATES = "startDate=2026-06-01&endDate=2026-06-30"

ROUTES = {
    "GET /v1/kpis/sales-summary": DATES,
    "GET /v1/kpis/store-ranking": DATES,
    "GET /v1/kpis/sales-mix": DATES,
    "GET /v1/kpis/sales-targets": "month=2026-06",
    "GET /v1/kpis/sales-map": DATES,
    "GET /v1/kpis/products": DATES,
    "GET /v1/kpis/sales-by-time": DATES,
    "GET /v1/stores/open-status": "",
    "GET /v1/kpis/filter-options": ""
}


def invoke(route, query=""):
    event = {
        "routeKey": route,
        "rawQueryString": query
    }

    return handler.lambda_handler(event, None)


@pytest.fixture(autouse=True)
def reset_environment(monkeypatch):
    for name in list(os.environ):
        if name.endswith("_VERIFIED"):
            monkeypatch.delenv(name, raising=False)

    monkeypatch.delenv(
        "SALES_COVERAGE_START",
        raising=False
    )

    monkeypatch.delenv(
        "SALES_COVERAGE_END",
        raising=False
    )

    monkeypatch.delenv(
        "NEON_SECRET_ARN",
        raising=False
    )


@pytest.fixture
def verified_sales(monkeypatch):
    monkeypatch.setenv(
        "SALES_DATA_VERIFIED", "true"
    )

    monkeypatch.setenv(
        "SALES_COVERAGE_START", "2026-06-01"
    )

    monkeypatch.setenv(
        "SALES_COVERAGE_END", "2026-06-30"
    )


@pytest.mark.parametrize(
    "route,query",
    list(ROUTES.items())
)
def test_routes_without_verified_data(route, query):
    response = invoke(route, query)

    assert response["statusCode"] == 503


def test_sales_summary_success(
    monkeypatch,
    verified_sales
):
    expected = {
        "currency": "COP",
        "hasData": True,
        "netSales": 1000000,
        "invoiceCount": 20,
        "averageTicket": 50000,
        "unitsPerTicket": 3
    }

    fetch_mock = Mock(return_value=expected)

    monkeypatch.setattr(
        handler,
        "fetch_sales_summary",
        fetch_mock
    )

    response = invoke(
        "GET /v1/kpis/sales-summary",
        DATES + "&departmentId=05"
    )

    assert response["statusCode"] == 200

    body = json.loads(response["body"])

    assert body["data"] == expected

    fetch_mock.assert_called_once()

    params = fetch_mock.call_args.args[0]

    assert params["departmentId"] == "05"
    assert params["startDate"] == date(2026, 6, 1)
    assert params["endDate"] == date(2026, 6, 30)


def test_sales_summary_without_sales(
    monkeypatch,
    verified_sales
):
    expected = {
        "currency": "COP",
        "hasData": False,
        "netSales": 0,
        "invoiceCount": 0,
        "averageTicket": None,
        "unitsPerTicket": None
    }

    fetch_mock = Mock(return_value=expected)

    monkeypatch.setattr(
        handler,
        "fetch_sales_summary",
        fetch_mock
    )

    response = invoke(
        "GET /v1/kpis/sales-summary",
        "startDate=2026-06-15&endDate=2026-06-15"
    )

    assert response["statusCode"] == 200

    body = json.loads(response["body"])

    assert body["data"] == expected

    fetch_mock.assert_called_once()


def test_sales_summary_invalid_date(
    monkeypatch,
    verified_sales
):
    fetch_mock = Mock()

    monkeypatch.setattr(
        handler,
        "fetch_sales_summary",
        fetch_mock
    )

    response = invoke(
        "GET /v1/kpis/sales-summary",
        "startDate=2026-06-31&endDate=2026-06-30"
    )

    assert response["statusCode"] == 400

    fetch_mock.assert_not_called()


def test_sales_summary_outside_coverage(
    monkeypatch,
    verified_sales
):
    fetch_mock = Mock()

    monkeypatch.setattr(
        handler,
        "fetch_sales_summary",
        fetch_mock
    )

    response = invoke(
        "GET /v1/kpis/sales-summary",
        "startDate=2026-07-01&endDate=2026-07-31"
    )

    assert response["statusCode"] == 503

    fetch_mock.assert_not_called()
