from faker import Faker

from mock_crm.store import CrmStore

STAGES = ["prospecting", "negotiation", "closed_won", "closed_lost"]


def seed_store(store: CrmStore, n_contacts: int = 500, seed: int = 42,
                blank_email_count: int = 3) -> dict:
    """Populate the mock CRM with synthetic companies, contacts, and deals.

    Uses a fixed Faker seed so any clone of the repo reproduces the exact
    same dataset. Emails are built from name + row index rather than
    Faker's unique-email provider, which runs out of unique combinations
    long before a 40,000-record --large run finishes.
    """
    fake = Faker()
    Faker.seed(seed)

    n_companies = max(1, n_contacts // 8)
    company_ids = []
    for _ in range(n_companies):
        cid = store.next_id("companies")
        company_ids.append(cid)
        store.upsert("companies", {
            "id": cid,
            "name": fake.company(),
            "domain": fake.domain_name(),
            "industry": fake.job(),
            "isDeleted": False,
        })

    contact_ids = []
    for i in range(n_contacts):
        cid = store.next_id("contacts")
        contact_ids.append(cid)
        first = fake.first_name()
        last = fake.last_name()
        email = "" if i < blank_email_count else f"{first.lower()}.{last.lower()}.{i}@{fake.free_email_domain()}"
        store.upsert("contacts", {
            "id": cid,
            "email": email,
            "firstName": first,
            "lastName": last,
            "companyId": fake.random_element(company_ids),
            "isDeleted": False,
        })

    n_deals = max(1, n_contacts // 3)
    for _ in range(n_deals):
        did = store.next_id("deals")
        contact_id = fake.random_element(contact_ids)
        store.upsert("deals", {
            "id": did,
            "dealName": f"{fake.bs().title()} deal",
            "amount": round(fake.pyfloat(min_value=500, max_value=50000, right_digits=2), 2),
            "stage": fake.random_element(STAGES),
            "contactId": contact_id,
            "companyId": fake.random_element(company_ids),
            "isDeleted": False,
        })

    return {"companies": n_companies, "contacts": n_contacts, "deals": n_deals}
