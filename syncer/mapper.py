import logging
from datetime import datetime

logger = logging.getLogger(__name__)

_COERCERS = {
    "str": lambda v: str(v) if v is not None else None,
    "float": lambda v: float(v) if v is not None else None,
    "int": lambda v: int(v) if v is not None else None,
    "bool": lambda v: bool(v) if v is not None else None,
    "datetime": lambda v: datetime.fromisoformat(v) if v else None,
}

# Fields we've already warned about once, so a schema-drift field doesn't
# spam the log on every single record of a 40,000-row sync.
_warned_fields: set[tuple[str, str]] = set()


def map_record(object_type: str, raw: dict, mapping: dict) -> dict:
    """Translate one raw CRM record into DB-column keyword values, per
    config/field_mapping.json. A field the CRM sends that isn't in the
    config -- e.g. a new custom field a CRM admin just added -- is logged
    once as a warning and skipped. It never breaks the sync; the client
    updates the config once they want that field synced."""
    object_mapping = mapping[object_type]
    fields = object_mapping["fields"]
    ignore = set(object_mapping.get("ignore", []))

    mapped = {}
    for raw_field, value in raw.items():
        if raw_field in fields:
            spec = fields[raw_field]
            mapped[spec["column"]] = _COERCERS[spec["type"]](value)
        elif raw_field in ignore:
            continue
        else:
            key = (object_type, raw_field)
            if key not in _warned_fields:
                _warned_fields.add(key)
                logger.warning(
                    "Unmapped %s field %r -- add it to config/field_mapping.json "
                    "to start syncing it. Ignoring for now.",
                    object_type, raw_field,
                )
    return mapped


def reset_warned_fields() -> None:
    """Test hook. The unmapped-field warning is deduped per (object_type,
    field) for the life of a process so a real 40k-record sync doesn't spam
    its log -- but that same cache silently suppresses the warning in a
    later test if an earlier one already triggered it for the same field
    name, so tests need a way to clear it between cases."""
    _warned_fields.clear()
