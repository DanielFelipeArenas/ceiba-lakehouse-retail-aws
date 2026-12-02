import sys
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1])
)

from handler import lambda_handler

dates = "startDate=2026-06-01&endDate=2026-06-30"

tests = {
    "GET /v1/kpis/sales-summary": dates,
    "GET /v1/kpis/store-ranking": dates,
    "GET /v1/kpis/sales-mix": dates,
    "GET /v1/kpis/sales-targets": "month=2026-06",
    "GET /v1/kpis/sales-map": dates,
    "GET /v1/kpis/products": dates,
    "GET /v1/kpis/sales-by-time": dates,
    "GET /v1/stores/open-status": "",
    "GET /v1/kpis/filter-options": ""
}

passed = 0

for route, query in tests.items():

    event = {
        "routeKey": route,
        "rawQueryString": query
    }

    result = lambda_handler(event, None)
    status = result["statusCode"]

    if status == 503:
        print(f"[OK] {route} -> {status}")
        passed += 1
    else:
        print(f"[ERROR] {route} -> {status}")
        print(result["body"])

print(f"\nTests passed: {passed}/{len(tests)}")

sys.exit(0 if passed == len(tests) else 1)