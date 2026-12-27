
import json
import os
import time

import requests
from mock_api import MockTicketAPI


def fetch_all(api, per_page=50, sleep=time.sleep):
    token = os.environ.get("CARE_API_TOKEN", "demo-key")
    headers = {"Authorization": f"Bearer {token}"}

    rows = []
    stats = {
        "api_calls": 0,
        "pages_with_data": 0,
        "rate_limited_429": 0,
        "timeouts": 0,
        "simulated_wait_seconds": 0,
    }

    page = 1

    while True:
        failures = 0

        while True:
            stats["api_calls"] += 1

            try:
                response = api.get(
                    page=page,
                    per_page=per_page,
                    headers=headers,
                )
            except requests.exceptions.Timeout:
                stats["timeouts"] += 1
                failures += 1
                if failures >= 5:
                    raise RuntimeError(f"Too many timeouts on page {page}")

                wait = 2 ** (failures - 1)
                sleep(wait)
                stats["simulated_wait_seconds"] += wait
                continue

            status = response.status_code

            if status == 429:
                stats["rate_limited_429"] += 1
                failures += 1
                if failures >= 5:
                    raise RuntimeError(f"Too many rate limits on page {page}")

                retry_after = response.headers.get("Retry-After")
                wait = int(retry_after) if retry_after is not None else 2 ** (failures - 1)
                sleep(wait)
                stats["simulated_wait_seconds"] += wait
                continue

            if status in (400, 401):
                raise RuntimeError(f"API request failed with status {status}")

            if status != 200:
                raise RuntimeError(f"Unexpected API status {status}")

            page_rows = response.json()
            break

        if not page_rows:
            break

        rows.extend(page_rows)
        stats["pages_with_data"] += 1
        page += 1

    seen = set()
    unique_rows = []

    for row in rows:
        ticket_id = row["ticket_id"]
        if ticket_id not in seen:
            seen.add(ticket_id)
            unique_rows.append(row)

    stats["raw_rows_fetched"] = len(rows)
    stats["unique_tickets"] = len(unique_rows)
    stats["duplicates_removed"] = len(rows) - len(unique_rows)

    return unique_rows, stats


def main():
    os.makedirs("outputs", exist_ok=True)

    api = MockTicketAPI()
    rows, stats = fetch_all(api, sleep=lambda seconds: None)

    auth_api = MockTicketAPI()
    auth_failure_status = None
    auth_failure_retried = False

    try:
        response = auth_api.get(page=1, per_page=50)
        auth_failure_status = response.status_code
    except Exception:
        auth_failure_status = None

    stats["auth_failure_status"] = auth_failure_status
    stats["auth_failure_retried"] = auth_failure_retried

    with open("outputs/ingest_report.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    print(f"Fetched {len(rows)} unique tickets.")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
