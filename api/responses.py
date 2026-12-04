import json
from datetime import date, datetime
from decimal import Decimal


def serialize_value(value):
    if isinstance(value, Decimal):
        return float(value)

    if isinstance(value, (date, datetime)):
        return value.isoformat()

    raise TypeError(
        f"Unsupported type: {type(value).__name__}"
    )


def response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Cache-Control": "no-store"
        },
        "body": json.dumps(
            body,
            default=serialize_value,
            ensure_ascii=False,
            allow_nan=False
        )
    }


def success(data):
    return response(200, {
        "data": data
    })


def error(status_code, code, message):
    return response(status_code, {
        "error": {
            "code": code,
            "message": message
        }
    })