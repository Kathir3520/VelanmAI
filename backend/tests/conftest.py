"""Tests use their own throw-away database (never the app's data/app.db), filled from the same data files."""
import os, tempfile
_tmp = tempfile.mkdtemp(prefix="farmtest_")
os.environ["DB_PATH"] = os.path.join(_tmp, "test.db")
os.environ["WARMUP_ON_START"] = "false"  # tests must not load the real models

import pytest  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _test_db():
    from backend.app.db import init_db
    from backend.scripts import import_all
    init_db()
    import_all.run(verbose=False)
    yield
