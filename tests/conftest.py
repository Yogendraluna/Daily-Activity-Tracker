"""Make the repo root importable so tests can `import projects`, `import tracker`,
and keep every test away from the real data folder.

The app is a flat module layout with no package, so without this pytest cannot
resolve the imports when run from anywhere but the root. The data folder must be
redirected before `config` is first imported: the log file and the database path
are fixed at import time.
"""
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["AI_TODO_DATA_DIR"] = tempfile.mkdtemp(prefix="dat-tests-")
# A developer's own overrides must not change what the tests see.
for _name in ("AI_TODO_WORK_START", "AI_TODO_REPORT_TIME", "AI_TODO_IDLE_THRESHOLD",
              "AI_TODO_PORT", "AI_TODO_DEV", "LM_STUDIO_URL", "LM_STUDIO_MODEL"):
    os.environ.pop(_name, None)


@pytest.fixture(autouse=True)
def _own_database(tmp_path, monkeypatch):
    import database
    import settings
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "activity.db")
    settings.reset_cache()
