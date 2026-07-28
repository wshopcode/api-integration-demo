"""Mutates the running mock CRM's data between the initial full sync and the
incremental sync in the demo recording, so the second `syncer.cli sync` run
has something to actually pick up: updates, a soft delete, a new record, a
schema-drift field, blank-email records for the review queue, and a forced
rate-limit block to make the client's backoff visible on camera.
"""
import os
import random

import requests
from dotenv import load_dotenv

load_dotenv()

CRM_BASE_URL = os.environ.get("CRM_BASE_URL", "http://localhost:8089")


def _get(object_type: str) -> list[dict]:
    resp = requests.get(f"{CRM_BASE_URL}/admin/list/{object_type}")
    resp.raise_for_status()
    return resp.json()


def main() -> None:
    random.seed(7)

    contacts = _get("contacts")
    companies = _get("companies")

    with_email = [c for c in contacts if c["email"]]
    updated = random.sample(with_email, k=min(5, len(with_email)))
    for c in updated:
        requests.post(f"{CRM_BASE_URL}/admin/update/contacts/{c['id']}", json={
            "lastName": c["lastName"] + "-Updated",
        }).raise_for_status()
    print(f"Updated {len(updated)} contacts.")

    drifted = random.sample(with_email, k=min(2, len(with_email)))
    for c in drifted:
        requests.post(f"{CRM_BASE_URL}/admin/update/contacts/{c['id']}", json={
            "loyaltyTier": "gold",
        }).raise_for_status()
    print(f"Injected an unmapped 'loyaltyTier' field on {len(drifted)} contacts (schema-drift demo).")

    if companies:
        target = companies[0]
        requests.post(f"{CRM_BASE_URL}/admin/delete/companies/{target['id']}").raise_for_status()
        print(f"Soft-deleted company {target['id']} ({target['name']}).")

    if with_email and companies:
        resp = requests.post(f"{CRM_BASE_URL}/admin/create/deals", json={
            "dealName": "New expansion deal",
            "amount": 12500.00,
            "stage": "prospecting",
            "contactId": with_email[0]["id"],
            "companyId": companies[0]["id"],
        })
        resp.raise_for_status()
        print(f"Created new deal {resp.json()['id']}.")

    for i in range(2):
        requests.post(f"{CRM_BASE_URL}/admin/create/contacts", json={
            "email": "",
            "firstName": "NoEmail",
            "lastName": f"Contact{i}",
            "companyId": companies[0]["id"] if companies else None,
        }).raise_for_status()
    print("Added 2 new contacts with a blank email (review-queue demo).")

    requests.post(f"{CRM_BASE_URL}/admin/rate-limit", json={"force_block": 3}).raise_for_status()
    print("Forced the next 3 CRM requests to return 429 (rate-limit/backoff demo).")


if __name__ == "__main__":
    main()
