from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import insert

from syncer.db import Company, Contact, Deal

_MODELS = {"contacts": Contact, "companies": Company, "deals": Deal}


def upsert_record(session, object_type: str, mapped: dict) -> None:
    """INSERT ... ON CONFLICT DO UPDATE on crm_id, so a new record and an
    updated one are handled by the same statement. A record whose mapped
    is_deleted is True lands here too -- the CRM's delete is just a normal
    field update from the sync's point of view, so it's still a soft
    delete (deleted_at set, row never physically removed)."""
    model = _MODELS[object_type]
    values = dict(mapped)
    values["synced_at"] = datetime.now(timezone.utc)
    if values.get("is_deleted"):
        values["deleted_at"] = datetime.now(timezone.utc)

    stmt = insert(model).values(**values)
    update_cols = {col: stmt.excluded[col] for col in values if col != "crm_id"}
    stmt = stmt.on_conflict_do_update(index_elements=["crm_id"], set_=update_cols)
    session.execute(stmt)
