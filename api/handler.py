import logging
import os
from datetime import date
from pathlib import Path
from calendar import monthrange
from remaining import EXTRA_ROUTES
import psycopg
from botocore.exceptions import BotoCoreError, ClientError

from database import get_connection
from validators import (
    validate_sales_filters,
    validate_catalog_filters,
    validate_ranking_filters
)
from responses import success, error


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

QUERIES_DIR = Path(__file__).parent / "queries"


class DataUnavailable(Exception):
    pass


def get_sales_coverage(cursor):
    if os.getenv("SALES_DATA_VERIFIED") != "true":
        raise DataUnavailable()

    cursor.execute("""
        SELECT
            fecha_corte
        FROM dw.control_publicacion
        WHERE singleton = true
    """)

    publication = cursor.fetchone()

    if not publication:
        raise DataUnavailable()

    cursor.execute("""
        SELECT
            MIN(fecha_sk) AS first_date,
            MAX(fecha_sk) AS last_date
        FROM dw.agg_tickets_hora_canal
    """)

    coverage = cursor.fetchone()

    if (
        not coverage
        or coverage["first_date"] is None
        or coverage["last_date"] is None
    ):
        raise DataUnavailable()

    try:
        first = str(coverage["first_date"])
        last = str(coverage["last_date"])

        coverage_start = date.fromisoformat(
            f"{first[:4]}-{first[4:6]}-{first[6:]}"
        )

        coverage_end = date.fromisoformat(
            f"{last[:4]}-{last[4:6]}-{last[6:]}"
        )

        coverage_end = min(
            coverage_end,
            publication["fecha_corte"]
        )

    except (ValueError, TypeError):
        raise DataUnavailable()

    if coverage_start > coverage_end:
        raise DataUnavailable()

    return coverage_start, coverage_end


def validate_data_readiness(params, cursor):
    coverage_start, coverage_end = get_sales_coverage(cursor)

    if (
        params["startDate"] < coverage_start
        or params["endDate"] > coverage_end
    ):
        raise DataUnavailable()

def fetch_sales_summary(params):
    query = (
        QUERIES_DIR / "sales_summary.sql"
    ).read_text(encoding="utf-8")

    with get_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute(
                "SET LOCAL statement_timeout = '5s'"
            )

            validate_data_readiness(params, cursor)
            validate_catalog_filters(cursor, params)

            cursor.execute(query, params)

            result = cursor.fetchone()

    result["invoiceCount"] = int(
        result["invoiceCount"]
    )

    return result


def get_sales_summary(event):
    params = validate_sales_filters(event)

    data = fetch_sales_summary(params)

    return success(data)

def get_target_month(params):
    start = params["startDate"]
    end = params["endDate"]

    last_day = monthrange(
        start.year,
        start.month
    )[1]

    is_full_month = (
        start.day == 1
        and start.year == end.year
        and start.month == end.month
        and end.day == last_day
    )

    if is_full_month and params["channelId"] is None:
        return start

    return None


def fetch_store_ranking(params):
    query = (
        QUERIES_DIR / "store_ranking.sql"
    ).read_text(encoding="utf-8")

    with get_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute(
                "SET LOCAL statement_timeout = '5s'"
            )

            validate_data_readiness(params, cursor)

            validate_catalog_filters(cursor, params)

            cursor.execute(query, params)

            results = cursor.fetchall()

    for store in results:
        store["invoiceCount"] = int(
            store["invoiceCount"]
        )

    return results


def get_store_ranking(event):
    params = validate_ranking_filters(event)

    params["targetMonth"] = get_target_month(params)

    if params["targetMonth"] is not None:
        if os.getenv("TARGET_DATA_VERIFIED") != "true":
            raise DataUnavailable()

    data = fetch_store_ranking(params)

    return success(data)


ROUTES = {
    "GET /v1/kpis/sales-summary": get_sales_summary,
    "GET /v1/kpis/store-ranking": get_store_ranking,
    **EXTRA_ROUTES
}


def lambda_handler(event, context):
    try:
        route_key = event.get("routeKey")

        route_handler = ROUTES.get(route_key)

        if route_handler is None:
            return error(
                404,
                "NOT_FOUND",
                "Endpoint not found"
            )

        return route_handler(event)

    except ValueError as exc:
        return error(
            400,
            "INVALID_REQUEST",
            str(exc)
        )

    except (
        DataUnavailable,
        psycopg.Error,
        BotoCoreError,
        ClientError,
        KeyError
    ) as exc:
        logger.warning(
            "Service unavailable: %s",
            type(exc).__name__
        )

        return error(
            503,
            "SERVICE_UNAVAILABLE",
            "Required data or service is unavailable"
        )

    except Exception as exc:
        logger.error(
            "Unexpected error: %s",
            type(exc).__name__
        )

        return error(
            500,
            "INTERNAL_ERROR",
            "An unexpected error occurred"
        )
