import re
from datetime import date
from urllib.parse import parse_qsl


SALES_FILTERS = (
    "departmentId",
    "zoneId",
    "storeFormat",
    "channelId"
)


def validate_date(value, field):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError(
            f"{field} must use YYYY-MM-DD format"
        )

    try:
        return date.fromisoformat(value)

    except ValueError:
        raise ValueError(f"Invalid {field}")


def validate_sales_filters(event, extra_parameters=()):
    allowed_parameters = {
        "startDate",
        "endDate",
        *SALES_FILTERS,
        *extra_parameters
    }

    raw_query = event.get("rawQueryString", "")

    pairs = parse_qsl(
        raw_query,
        keep_blank_values=True,
        strict_parsing=True
    )

    params = {}

    for key, value in pairs:
        if key not in allowed_parameters:
            raise ValueError(f"Unsupported parameter: {key}")

        if key in params:
            raise ValueError(f"Duplicated parameter: {key}")

        if not value.strip() or value.lower() == "all":
            raise ValueError(f"Invalid value for {key}")

        params[key] = value

    if "startDate" not in params or "endDate" not in params:
        raise ValueError(
            "startDate and endDate are required"
        )

    start_date = validate_date(
        params["startDate"],
        "startDate"
    )

    end_date = validate_date(
        params["endDate"],
        "endDate"
    )

    if start_date > end_date:
        raise ValueError(
            "startDate cannot be greater than endDate"
        )

    department = params.get("departmentId")

    if department is not None:
        if not re.fullmatch(r"[0-9]{2}", department):
            raise ValueError("Invalid departmentId")

    return {
        "startDate": start_date,
        "endDate": end_date,
        "departmentId": department,
        "zoneId": params.get("zoneId"),
        "storeFormat": params.get("storeFormat"),
        "channelId": params.get("channelId"),
        **{
            key: params.get(key)
            for key in extra_parameters
        }
    }


def validate_catalog_filters(cursor, params):
    catalog_queries = {
        "departmentId": """
            SELECT EXISTS (
                SELECT 1
                FROM dw.dim_tienda
                WHERE cod_municipio_dane ~ '^[0-9]{5}$'
                AND LEFT(cod_municipio_dane, 2) = %s
            ) AS valid
        """,
        "zoneId": """
            SELECT EXISTS (
                SELECT 1 FROM dw.dim_tienda
                WHERE cod_zona = %s
            ) AS valid
        """,
        "storeFormat": """
            SELECT EXISTS (
                SELECT 1 FROM dw.dim_tienda
                WHERE formato = %s
            ) AS valid
        """,
        "channelId": """
            SELECT EXISTS (
                SELECT 1 FROM dw.dim_canal
                WHERE cod_canal = %s
            ) AS valid
        """
    }

    for field, query in catalog_queries.items():
        value = params.get(field)

        if value is not None:
            cursor.execute(query, (value,))

            if not cursor.fetchone()["valid"]:
                raise ValueError(
                    f"Unknown catalog value: {field}"
                )

def validate_ranking_filters(event):
    params = validate_sales_filters(
        event,
        extra_parameters=("sortBy", "limit")
    )

    sort_by = params.get("sortBy") or "netSales"

    if sort_by not in ("netSales", "salesPerM2"):
        raise ValueError("Invalid sortBy")

    limit = params.get("limit")

    if limit is not None:
        if not re.fullmatch(r"[0-9]{1,4}", limit):
            raise ValueError("Invalid limit")

        limit = int(limit)

        if not 1 <= limit <= 1000:
            raise ValueError(
                "limit must be between 1 and 1000"
            )

    params["sortBy"] = sort_by
    params["limit"] = limit

    return params