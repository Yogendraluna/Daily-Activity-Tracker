"""One-time move of an existing install's config.py values into its settings.

    python tools/import_settings.py --db data/activity.db
        --root "D:\\Work" --track-from 10:00 --report-time 18:30 --ai

Values come from the command line, so nobody's folders end up in the code. Only
settings that were never saved are written. Quit the app first: a running copy
keeps its settings in memory.
"""
import argparse
import os
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database  # noqa: E402
import settings  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--root", action="append", default=[],
                    help="a folder whose subfolders are projects (repeatable)")
    ap.add_argument("--ignore", action="append", default=[],
                    help="a folder never to watch (repeatable)")
    ap.add_argument("--game-folder", action="append", default=[],
                    help="a folder holding games (repeatable)")
    ap.add_argument("--leisure-app", action="append", default=[],
                    help="an exe that counts as leisure (repeatable)")
    ap.add_argument("--track-from", required=True, metavar="HH:MM")
    ap.add_argument("--report-time", required=True, metavar="HH:MM")
    ap.add_argument("--ai", action="store_true", help="AI reports on")
    args = ap.parse_args(argv)

    if not Path(args.db).is_file():
        ap.error(f"no database at {args.db}")
    database.DB_PATH = Path(args.db)
    database.init_db()

    values = {
        "project_roots": [{"path": p, "kind": "children"} for p in args.root],
        "ignored_folders": args.ignore,
        "extra_game_folders": args.game_folder,
        "extra_leisure_apps": args.leisure_app,
        "track_from": args.track_from,
        "report_time": args.report_time,
        "ai_enabled": args.ai,
        "setup_done": True,
    }
    for key, value in values.items():
        if settings.is_saved(key):
            print(f"{key}: kept {settings.get(key)!r}")
        else:
            print(f"{key}: {settings.set(key, value)!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
