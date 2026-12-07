
import json
import os
import re
import sys

from datetime import date, datetime, time
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1])
)

import handler
import remaining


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
    return handler.lambda_handler(
        {
            "routeKey": route,
            "rawQueryString": query
        },
        None
    )


@pytest.fixture(autouse=True)
def reset_environment(monkeypatch):
    for name in list(os.environ):
        if name.endswith("_VERIFIED"):
            monkeypatch.delenv(name, raising=False)

    for name in (
        "SALES_COVERAGE_START",
        "SALES_COVERAGE_END",
        "SCHEDULE_SNAPSHOT_DATE",
        "STORE_ACTIVE_STATUS",
        "STORE_CLOSED_STATUS",
        "SCHEDULE_WEEKDAY_CONVENTION",
        "NEON_SECRET_ARN"
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def verified_sales(monkeypatch):
    monkeypatch.setenv(
        "SALES_DATA_VERIFIED", "true"
    )


@pytest.fixture
def verified_schedule(monkeypatch):
    monkeypatch.setenv(
        "SCHEDULE_DATA_VERIFIED", "true"
    )
    monkeypatch.setenv(
        "STORE_ACTIVE_STATUS", "A"
    )
    monkeypatch.setenv(
        "STORE_CLOSED_STATUS", "C"
    )
    monkeypatch.setenv(
        "SCHEDULE_WEEKDAY_CONVENTION", "iso"
    )


def make_coverage_cursor(cutoff, first, last):
    cursor = Mock()

    cursor.fetchone.side_effect = [
        {"fecha_corte": cutoff},
        {
            "first_date": first,
            "last_date": last
        }
    ]

    return cursor


def sales_period(start, end):
    return {
        "startDate": date.fromisoformat(start),
        "endDate": date.fromisoformat(end)
    }


def test_sales_data_not_verified():
    cursor = Mock()

    with pytest.raises(handler.DataUnavailable):
        handler.validate_data_readiness(
            sales_period("2026-06-01", "2026-06-30"),
            cursor
        )

    cursor.execute.assert_not_called()


@pytest.mark.parametrize(
    "cutoff,last,start,end,allowed",
    [
        (
            date(2026, 8, 31), 20260831,
            "2026-08-01", "2026-08-31", True
        ),
        (
            date(2026, 8, 31), 20260831,
            "2026-09-01", "2026-09-30", False
        ),
        (
            date(2026, 9, 30), 20260930,
            "2026-09-01", "2026-09-30", True
        ),
        (
            date(2026, 9, 30), 20260915,
            "2026-09-01", "2026-09-30", False
        ),
        (
            date(2026, 8, 31), 20260930,
            "2026-09-01", "2026-09-30", False
        ),
        (
            date(2026, 8, 31), 20260831,
            "2024-12-01", "2024-12-31", False
        )
    ]
)
def test_dynamic_coverage(
    verified_sales,
    cutoff,
    last,
    start,
    end,
    allowed
):
    cursor = make_coverage_cursor(
        cutoff, 20250101, last
    )

    params = sales_period(start, end)

    if allowed:
        handler.validate_data_readiness(params, cursor)
    else:
        with pytest.raises(handler.DataUnavailable):
            handler.validate_data_readiness(
                params, cursor
            )


def test_missing_publication(verified_sales):
    cursor = Mock()
    cursor.fetchone.return_value = None

    with pytest.raises(handler.DataUnavailable):
        handler.validate_data_readiness(
            sales_period("2026-06-01", "2026-06-30"),
            cursor
        )


def test_empty_sales(verified_sales):
    cursor = make_coverage_cursor(
        date(2026, 8, 31), None, None
    )

    with pytest.raises(handler.DataUnavailable):
        handler.validate_data_readiness(
            sales_period("2026-06-01", "2026-06-30"),
            cursor
        )


def test_sales_summary_success(
    monkeypatch, verified_sales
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
    assert json.loads(response["body"])["data"] == expected

    params = fetch_mock.call_args.args[0]

    assert params["departmentId"] == "05"
    assert params["startDate"] == date(2026, 6, 1)
    assert params["endDate"] == date(2026, 6, 30)


def test_sales_summary_without_sales(
    monkeypatch, verified_sales
):
    expected = {
        "currency": "COP",
        "hasData": False,
        "netSales": 0,
        "invoiceCount": 0,
        "averageTicket": None,
        "unitsPerTicket": None
    }

    monkeypatch.setattr(
        handler,
        "fetch_sales_summary",
        Mock(return_value=expected)
    )

    response = invoke(
        "GET /v1/kpis/sales-summary", DATES
    )

    assert response["statusCode"] == 200
    assert json.loads(response["body"])["data"] == expected


def test_invalid_date(monkeypatch):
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


@pytest.mark.parametrize(
    "route,query",
    list(ROUTES.items())
)
def test_unavailable_routes(monkeypatch, route, query):
    connection = Mock(
        side_effect=handler.DataUnavailable
    )

    monkeypatch.setattr(
        handler, "get_connection", connection
    )

    monkeypatch.setattr(
        remaining, "get_connection", connection
    )

    response = invoke(route, query)

    assert response["statusCode"] == 503


def test_filter_options_success(monkeypatch):
    monkeypatch.setenv(
        "CATALOG_DATA_VERIFIED", "true"
    )

    monkeypatch.setattr(
        remaining,
        "run",
        Mock(return_value=[[
            {
                "kind": "departments",
                "id": "05",
                "name": "Antioquia"
            },
            {
                "kind": "channels",
                "id": "TIE",
                "name": "Tienda"
            }
        ]])
    )

    response = invoke(
        "GET /v1/kpis/filter-options"
    )

    assert response["statusCode"] == 200

    data = json.loads(response["body"])["data"]

    assert data["departments"][0]["id"] == "05"
    assert data["channels"][0]["id"] == "TIE"


def schedule_row(
    day,
    opening,
    closing,
    state="A",
    all_day=False
):
    return {
        "storeId": "TEST001",
        "storeName": "Test Store",
        "departmentId": "15",
        "departmentName": "Boyaca",
        "zoneId": "Z01",
        "storeFormat": "SUPER",
        "estado": state,
        "fecha_apertura": date(2020, 1, 1),
        "fecha_cierre": None,
        "dia_semana": day,
        "hora_apertura": opening,
        "hora_cierre": closing,
        "es_24h": all_day
    }


class FixedDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(
            2026, 12, 6, 14, 0,
            tzinfo=remaining.BOGOTA
        )


@pytest.mark.parametrize(
    "opening,closing,state,all_day,expected",
    [
        (time(8), time(20), "A", False, "open"),
        (time(8), time(12), "A", False, "closed"),
        (None, None, "A", False, "closed"),
        (None, None, "A", True, "open"),
        (time(8), time(20), "C", False, "closed"),
        (time(8), time(20), "R", False, "unknown"),
        (None, time(20), "A", False, "unknown")
    ]
)
def test_open_status(
    monkeypatch,
    verified_schedule,
    opening,
    closing,
    state,
    all_day,
    expected
):
    monkeypatch.setattr(
        remaining, "datetime", FixedDateTime
    )

    rows = [
        schedule_row(6, time(8), time(20)),
        schedule_row(
            7, opening, closing,
            state, all_day
        )
    ]

    # Administrative attributes belong to the store,
    # not to individual schedule rows.
    for row in rows:
        row["estado"] = state

    monkeypatch.setattr(
        remaining,
        "run",
        Mock(return_value=(
            {"fecha_corte": date(2026, 8, 31)},
            [rows]
        ))
    )

    response = invoke(
        "GET /v1/stores/open-status"
    )

    assert response["statusCode"] == 200

    data = json.loads(response["body"])["data"]

    assert data["isEstimated"] is True
    assert data["scheduleSnapshotDate"] == "2026-08-31"
    assert data["stores"][0]["status"] == expected


def test_overnight_schedule(
    monkeypatch, verified_schedule
):
    class EarlyDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(
                2026, 12, 6, 1, 0,
                tzinfo=remaining.BOGOTA
            )

    monkeypatch.setattr(
        remaining, "datetime", EarlyDateTime
    )

    rows = [
        schedule_row(6, time(20), time(3)),
        schedule_row(7, None, None)
    ]

    monkeypatch.setattr(
        remaining,
        "run",
        Mock(return_value=(
            {"fecha_corte": date(2026, 8, 31)},
            [rows]
        ))
    )

    response = invoke(
        "GET /v1/stores/open-status"
    )

    assert response["statusCode"] == 200

    data = json.loads(response["body"])["data"]

    assert data["stores"][0]["status"] == "open"


def test_missing_schedule_configuration(
    monkeypatch, verified_schedule
):
    monkeypatch.delenv("STORE_ACTIVE_STATUS")

    response = invoke(
        "GET /v1/stores/open-status"
    )

    assert response["statusCode"] == 503


def test_sql_parameter_format():
    queries = (
        Path(__file__).resolve().parents[1]
        / "queries"
    )

    invalid = re.compile(
        r"%\([A-Za-z_][A-Za-z0-9_]*\)\s+s\b"
    )

    for query in queries.glob("*.sql"):
        content = query.read_text(encoding="utf-8")

        assert not invalid.search(content), (
            f"Invalid SQL parameter in {query.name}"
        )
