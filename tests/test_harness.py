from pathlib import Path

import applog
import config
import database


def test_repo_root_is_importable():
    assert config.APP_NAME == "Daily Activity Tracker"


def test_tests_never_use_the_live_data_folder():
    repo = Path(config.__file__).resolve().parent
    assert repo not in Path(config.DATA_DIR).resolve().parents
    assert Path(applog.LOG_PATH).parent == Path(config.DATA_DIR)


def test_each_test_gets_its_own_database(tmp_path):
    assert Path(database.DB_PATH).parent == tmp_path


def test_the_port_can_be_overridden():
    import os
    import subprocess
    import sys
    env = dict(os.environ, AI_TODO_PORT="8799")
    out = subprocess.run(
        [sys.executable, "-c", "import config; print(config.PORT, config.DASHBOARD_URL)"],
        capture_output=True, text=True, env=env,
        cwd=str(Path(config.__file__).resolve().parent))
    assert out.stdout.split() == ["8799", "http://127.0.0.1:8799"]
