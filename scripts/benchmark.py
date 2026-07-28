"""Times a full sync against a large (--large seeded, 40k-contact) mock CRM
and reports real elapsed time and API request volume against the configured
rate limit. Run scripts/generate_crm_seed.py --large against a running mock
CRM first.
"""
import json
import time

from syncer.config import get_settings, load_field_mapping
from syncer.crm_client import CrmClient
from syncer.db import init_db, make_engine, make_session_factory
from syncer.sync import run_sync


def main() -> None:
    settings = get_settings()
    mapping = load_field_mapping()
    engine = make_engine(settings.database_url)
    init_db(engine)
    session_factory = make_session_factory(engine)
    client = CrmClient(
        base_url=settings.crm_base_url,
        client_id=settings.crm_client_id,
        client_secret=settings.crm_client_secret,
        rate_limit_per_min=settings.crm_rate_limit_per_min,
    )

    started = time.monotonic()
    results = run_sync(session_factory, client, mapping, full=True)
    elapsed = time.monotonic() - started

    total_fetched = sum(c["fetched"] for c in results.values())
    report = {
        "elapsed_seconds": round(elapsed, 2),
        "total_records_fetched": total_fetched,
        "api_requests_made": client.request_count,
        "configured_rate_limit_per_min": settings.crm_rate_limit_per_min,
        "actual_requests_per_min": round(client.request_count / (elapsed / 60), 1) if elapsed > 0 else None,
        "per_object_type": results,
    }
    print(json.dumps(report, indent=2))
    with open("benchmark_results.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
