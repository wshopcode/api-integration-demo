from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import update

from syncer.db import SyncRun, SyncState

TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S.%f+00:00"


def get_last_synced_at(session, object_type: str) -> Optional[str]:
    state = session.get(SyncState, object_type)
    if state is None or state.last_synced_at is None:
        return None
    ts = state.last_synced_at
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.strftime(TIMESTAMP_FORMAT)


def start_run(session, object_type: str) -> int:
    run = SyncRun(object_type=object_type, started_at=datetime.now(timezone.utc), status="running")
    session.add(run)
    session.flush()
    return run.id


def finish_run(session, run_id: int, status: str, counts: dict) -> None:
    session.execute(
        update(SyncRun)
        .where(SyncRun.id == run_id)
        .values(
            finished_at=datetime.now(timezone.utc),
            status=status,
            records_fetched=counts.get("fetched", 0),
            records_upserted=counts.get("upserted", 0),
            records_soft_deleted=counts.get("soft_deleted", 0),
            records_flagged=counts.get("flagged", 0),
        )
    )


def update_sync_state(session, object_type: str, run_id: int, run_started_at: datetime) -> None:
    """Advances the watermark to the sync run's *start* time, not the max
    timestamp among fetched records. A record modified while this run was
    still paginating could otherwise be permanently skipped -- re-fetching
    a record already picked up this run is harmless (upsert is idempotent),
    silently missing one is not."""
    state = session.get(SyncState, object_type)
    if state is None:
        state = SyncState(object_type=object_type)
        session.add(state)
    state.last_synced_at = run_started_at
    state.last_sync_run_id = run_id
