import logging

from syncer.mapper import map_record

MAPPING = {
    "contacts": {
        "fields": {
            "id": {"column": "crm_id", "type": "str", "required": True},
            "email": {"column": "email", "type": "str", "required": True},
            "isDeleted": {"column": "is_deleted", "type": "bool"},
        },
        "ignore": ["legacyScore"],
    }
}


def test_maps_known_fields_with_coercion():
    raw = {"id": "c_1", "email": "a@example.com", "isDeleted": False}
    mapped = map_record("contacts", raw, MAPPING)
    assert mapped == {"crm_id": "c_1", "email": "a@example.com", "is_deleted": False}


def test_ignored_field_is_skipped_silently(caplog):
    raw = {"id": "c_1", "email": "a@example.com", "isDeleted": False, "legacyScore": 42}
    with caplog.at_level(logging.WARNING):
        mapped = map_record("contacts", raw, MAPPING)
    assert "legacyScore" not in mapped
    assert not any("legacyScore" in r.message for r in caplog.records)


def test_unmapped_field_is_skipped_with_warning(caplog):
    raw = {"id": "c_1", "email": "a@example.com", "isDeleted": False, "loyaltyTier": "gold"}
    with caplog.at_level(logging.WARNING):
        mapped = map_record("contacts", raw, MAPPING)
    assert "loyaltyTier" not in mapped
    assert any("loyaltyTier" in r.message for r in caplog.records)
