import itertools
import threading
from datetime import datetime, timezone


def utcnow_iso() -> str:
    # Fixed-width format (always 6-digit microseconds) so lexical string
    # comparison of timestamps agrees with chronological order -- datetime's
    # own .isoformat() silently drops the fractional part when microsecond
    # is 0, which would break the "since" filter's string comparison.
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")


class CrmStore:
    """Thread-safe in-memory backing store for the mock CRM."""

    OBJECT_TYPES = ("contacts", "companies", "deals")
    _SINGULAR = {"contacts": "contact", "companies": "company", "deals": "deal"}

    def __init__(self):
        self._lock = threading.Lock()
        self._records = {ot: {} for ot in self.OBJECT_TYPES}
        self._counters = {ot: itertools.count(1) for ot in self.OBJECT_TYPES}

    def reset(self):
        with self._lock:
            self._records = {ot: {} for ot in self.OBJECT_TYPES}
            self._counters = {ot: itertools.count(1) for ot in self.OBJECT_TYPES}

    def next_id(self, object_type: str) -> str:
        with self._lock:
            n = next(self._counters[object_type])
        return f"{self._SINGULAR[object_type]}_{n}"

    def upsert(self, object_type: str, record: dict) -> dict:
        with self._lock:
            record = dict(record)
            record["lastModifiedDate"] = utcnow_iso()
            self._records[object_type][record["id"]] = record
            return dict(record)

    def get(self, object_type: str, record_id: str) -> dict | None:
        with self._lock:
            record = self._records[object_type].get(record_id)
            return dict(record) if record else None

    def soft_delete(self, object_type: str, record_id: str) -> dict | None:
        with self._lock:
            record = self._records[object_type].get(record_id)
            if record is None:
                return None
            record["isDeleted"] = True
            record["lastModifiedDate"] = utcnow_iso()
            return dict(record)

    def update_fields(self, object_type: str, record_id: str, fields: dict) -> dict | None:
        with self._lock:
            record = self._records[object_type].get(record_id)
            if record is None:
                return None
            record.update(fields)
            record["lastModifiedDate"] = utcnow_iso()
            return dict(record)

    def query(self, object_type: str, since: str | None = None) -> list[dict]:
        with self._lock:
            records = [dict(r) for r in self._records[object_type].values()]
        if since:
            records = [r for r in records if r["lastModifiedDate"] > since]
        records.sort(key=lambda r: (r["lastModifiedDate"], r["id"]))
        return records

    def counts(self) -> dict:
        with self._lock:
            return {ot: len(v) for ot, v in self._records.items()}
