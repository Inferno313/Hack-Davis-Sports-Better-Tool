import os

import pytest

os.environ.setdefault("DAYBREAK_MOCK", "true")
os.environ.setdefault("DAYBREAK_DB_PATH", "./data/test-daybreak.sqlite3")


@pytest.fixture(autouse=True)
def _reset_settings_cache():
    from daybreak.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
