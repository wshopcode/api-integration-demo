import argparse
import os

import requests
from dotenv import load_dotenv

load_dotenv()

CRM_BASE_URL = os.environ.get("CRM_BASE_URL", "http://localhost:8089")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the running mock CRM with synthetic data.")
    parser.add_argument("--large", action="store_true",
                         help="Seed 40,000 contacts (benchmark scale) instead of the default demo-sized 500")
    parser.add_argument("--n-contacts", type=int, default=None, help="Explicit contact count, overrides --large")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    n_contacts = args.n_contacts or (40_000 if args.large else 500)
    resp = requests.post(f"{CRM_BASE_URL}/admin/seed", json={"n_contacts": n_contacts, "seed": args.seed})
    resp.raise_for_status()
    print(f"Seeded mock CRM ({CRM_BASE_URL}): {resp.json()}")


if __name__ == "__main__":
    main()
