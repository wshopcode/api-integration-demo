import json
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
FIELD_MAPPING_PATH = BASE_DIR / "config" / "field_mapping.json"


@dataclass
class Settings:
    database_url: str
    crm_base_url: str
    crm_client_id: str
    crm_client_secret: str
    crm_rate_limit_per_min: int


def get_settings() -> Settings:
    return Settings(
        database_url=os.environ.get(
            "DATABASE_URL", "postgresql+psycopg2://syncer:syncer_pass@localhost:5432/internal_db"
        ),
        crm_base_url=os.environ.get("CRM_BASE_URL", "http://localhost:8089"),
        crm_client_id=os.environ.get("CRM_CLIENT_ID", "demo-client"),
        crm_client_secret=os.environ.get("CRM_CLIENT_SECRET", "demo-secret"),
        crm_rate_limit_per_min=int(os.environ.get("CRM_RATE_LIMIT_PER_MIN", "1000")),
    )


def load_field_mapping(path: Path | None = None) -> dict:
    with open(path or FIELD_MAPPING_PATH, "r", encoding="utf-8") as f:
        return json.load(f)
