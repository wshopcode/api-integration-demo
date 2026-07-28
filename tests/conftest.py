import pytest

from syncer.mapper import reset_warned_fields


@pytest.fixture(autouse=True)
def _reset_mapper_warning_cache():
    reset_warned_fields()
    yield
