import requests

from syncer.config import load_field_mapping
from syncer.crm_client import CrmClient
from syncer.db import ChangeLog, Company, Contact, ReviewQueueEntry, make_session_factory
from syncer.sync import run_sync


def _seed(base_url, n_contacts=30, blank_email_count=2):
    resp = requests.post(f"{base_url}/admin/seed", json={
        "n_contacts": n_contacts, "seed": 42, "blank_email_count": blank_email_count,
    })
    resp.raise_for_status()


def _client(base_url):
    return CrmClient(base_url=base_url, client_id="demo-client", client_secret="demo-secret",
                      rate_limit_per_min=1000)


def test_full_sync_upserts_and_flags_incomplete_records(mock_crm, db_engine):
    _seed(mock_crm, n_contacts=30, blank_email_count=2)
    mapping = load_field_mapping()
    session_factory = make_session_factory(db_engine)

    results = run_sync(session_factory, _client(mock_crm), mapping, full=True)

    assert results["contacts"]["fetched"] == 30
    assert results["contacts"]["flagged"] == 2
    assert results["contacts"]["upserted"] == 28

    with session_factory() as session:
        assert session.query(Contact).count() == 28
        assert session.query(ReviewQueueEntry).filter_by(status="open").count() == 2
        assert session.query(ChangeLog).count() > 0


def test_incremental_sync_only_picks_up_changes(mock_crm, db_engine):
    _seed(mock_crm, n_contacts=10, blank_email_count=0)
    mapping = load_field_mapping()
    session_factory = make_session_factory(db_engine)
    client = _client(mock_crm)

    run_sync(session_factory, client, mapping, full=True)

    # Nothing changed since the full sync -- incremental run should fetch nothing
    idle_results = run_sync(session_factory, client, mapping, full=False)
    assert idle_results["contacts"]["fetched"] == 0
    assert idle_results["companies"]["fetched"] == 0
    assert idle_results["deals"]["fetched"] == 0

    contacts = requests.get(f"{mock_crm}/admin/list/contacts").json()
    target = contacts[0]
    requests.post(f"{mock_crm}/admin/update/contacts/{target['id']}", json={"lastName": "Changed"}).raise_for_status()

    companies = requests.get(f"{mock_crm}/admin/list/companies").json()
    requests.post(f"{mock_crm}/admin/delete/companies/{companies[0]['id']}").raise_for_status()

    changed_results = run_sync(session_factory, client, mapping, full=False)
    assert changed_results["contacts"]["fetched"] == 1
    assert changed_results["companies"]["fetched"] == 1
    assert changed_results["companies"]["soft_deleted"] == 1

    with session_factory() as session:
        updated = session.get(Contact, target["id"])
        assert updated.last_name == "Changed"

        deleted = session.get(Company, companies[0]["id"])
        assert deleted.is_deleted is True
        assert deleted.deleted_at is not None


def test_unmapped_field_does_not_break_sync(mock_crm, db_engine):
    _seed(mock_crm, n_contacts=5, blank_email_count=0)
    mapping = load_field_mapping()
    session_factory = make_session_factory(db_engine)
    client = _client(mock_crm)
    run_sync(session_factory, client, mapping, full=True)

    contacts = requests.get(f"{mock_crm}/admin/list/contacts").json()
    target = contacts[0]
    requests.post(f"{mock_crm}/admin/update/contacts/{target['id']}", json={
        "loyaltyTier": "gold",
    }).raise_for_status()

    results = run_sync(session_factory, client, mapping, full=False)
    assert results["contacts"]["fetched"] == 1
    assert results["contacts"]["upserted"] == 1  # unmapped field ignored, record still synced
