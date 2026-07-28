from syncer.validator import find_missing_required_fields

MAPPING = {
    "contacts": {
        "fields": {
            "id": {"column": "crm_id", "type": "str", "required": True},
            "email": {"column": "email", "type": "str", "required": True},
            "firstName": {"column": "first_name", "type": "str"},
        }
    }
}


def test_flags_blank_required_field():
    mapped = {"crm_id": "c_1", "email": "", "first_name": "Amy"}
    assert find_missing_required_fields("contacts", mapped, MAPPING) == ["email"]


def test_flags_absent_required_field():
    mapped = {"crm_id": "c_1", "first_name": "Amy"}
    assert find_missing_required_fields("contacts", mapped, MAPPING) == ["email"]


def test_no_missing_when_all_required_present():
    mapped = {"crm_id": "c_1", "email": "a@example.com"}
    assert find_missing_required_fields("contacts", mapped, MAPPING) == []
