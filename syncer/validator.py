def find_missing_required_fields(object_type: str, mapped: dict, mapping: dict) -> list[str]:
    """Returns the DB column names of any required field that's missing or
    blank on this mapped record (e.g. a contact with no email). Records
    with missing required fields are routed to review_queue instead of
    blocking the rest of the sync."""
    fields = mapping[object_type]["fields"]
    missing = []
    for spec in fields.values():
        if not spec.get("required"):
            continue
        value = mapped.get(spec["column"])
        if value is None or value == "":
            missing.append(spec["column"])
    return missing
