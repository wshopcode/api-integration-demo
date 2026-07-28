import json
import logging
from datetime import datetime, timezone

from syncer import state as state_mod
from syncer.crm_client import CrmClient
from syncer.db import ChangeLog, ReviewQueueEntry
from syncer.mapper import map_record
from syncer.validator import find_missing_required_fields
from syncer.writer import upsert_record

logger = logging.getLogger(__name__)

OBJECT_TYPES = ("contacts", "companies", "deals")


def sync_object_type(session, client: CrmClient, object_type: str, mapping: dict, full: bool = False) -> dict:
    run_started_at = datetime.now(timezone.utc)
    # since=None on the very first run for an object type (no sync_state row
    # yet) naturally behaves as a full sync, so --full is only needed to
    # force a re-sync of everything on a later run.
    since = None if full else state_mod.get_last_synced_at(session, object_type)
    run_id = state_mod.start_run(session, object_type)
    session.commit()

    counts = {"fetched": 0, "upserted": 0, "soft_deleted": 0, "flagged": 0}
    try:
        for raw in client.fetch_since(object_type, since):
            counts["fetched"] += 1
            mapped = map_record(object_type, raw, mapping)

            missing = find_missing_required_fields(object_type, mapped, mapping)
            if missing:
                counts["flagged"] += 1
                session.add(ReviewQueueEntry(
                    object_type=object_type,
                    crm_id=raw.get("id", ""),
                    raw_payload=json.dumps(raw),
                    missing_fields=",".join(missing),
                    sync_run_id=run_id,
                ))
                continue

            upsert_record(session, object_type, mapped)
            action = "soft_delete" if mapped.get("is_deleted") else "upsert"
            counts["soft_deleted" if action == "soft_delete" else "upserted"] += 1
            session.add(ChangeLog(
                object_type=object_type,
                record_id=mapped["crm_id"],
                action=action,
                sync_run_id=run_id,
            ))

        state_mod.update_sync_state(session, object_type, run_id, run_started_at)
        state_mod.finish_run(session, run_id, "success", counts)
        session.commit()
    except Exception:
        session.rollback()
        state_mod.finish_run(session, run_id, "failed", counts)
        session.commit()
        raise

    return counts


def run_sync(session_factory, client: CrmClient, mapping: dict, full: bool = False) -> dict:
    results = {}
    for object_type in OBJECT_TYPES:
        with session_factory() as session:
            results[object_type] = sync_object_type(session, client, object_type, mapping, full=full)
    return results
