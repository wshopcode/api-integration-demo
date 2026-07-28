import requests

from syncer.config import load_field_mapping
from syncer.crm_client import CrmClient
from syncer.db import make_session_factory
from syncer.sync import run_sync


def test_backoff_recovers_from_forced_429(mock_crm, db_engine):
    requests.post(f"{mock_crm}/admin/seed", json={
        "n_contacts": 5, "seed": 42, "blank_email_count": 0,
    }).raise_for_status()
    requests.post(f"{mock_crm}/admin/rate-limit", json={"force_block": 2}).raise_for_status()

    mapping = load_field_mapping()
    client = CrmClient(base_url=mock_crm, client_id="demo-client", client_secret="demo-secret",
                        rate_limit_per_min=1000, max_retries=5)
    session_factory = make_session_factory(db_engine)

    results = run_sync(session_factory, client, mapping, full=True)

    assert results["contacts"]["fetched"] == 5
    # 2 forced 429 retries on /contacts, plus one successful list call per
    # object type (contacts/companies/deals) -- request count reflects HTTP
    # calls made, not records fetched, so this is 2 + 3, not "5 records + 2".
    assert client.request_count >= 5
