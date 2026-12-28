"""Write every day's totals as one checkout of the code computes them.

Run it once per checkout, each on its own COPY of the database, and compare the
two files. With no corrections or rules they must be identical:

    python tools/compare_days.py --repo PATH --db copy1.db --out old.json
    python tools/compare_days.py --repo .    --db copy2.db --out new.json
"""
import argparse
import json
import os
import sys
import tempfile
from collections import defaultdict
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--db", required=True, help="a copy; it is migrated in place")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    db, out = Path(args.db).resolve(), Path(args.out).resolve()
    if not db.is_file():
        ap.error(f"no database at {db}")

    # The checkout being measured must not write to its own data folder.
    os.environ["AI_TODO_DATA_DIR"] = tempfile.mkdtemp(prefix="compare-days-")
    sys.path[0] = str(Path(args.repo).resolve())
    import config
    config.DATA_DIR = Path(os.environ["AI_TODO_DATA_DIR"])  # older code ignores the variable
    import database
    database.DB_PATH = db
    database.init_db()
    import summarizer
    from classifier import AUTHORING_CATEGORIES  # noqa: F401 (fails early on a wrong --repo)

    def is_work(key):
        return key[3] if len(key) > 3 else key[2] not in summarizer.NON_WORK_CATEGORIES

    result = {}
    for day in database.get_days_with_data():
        agg = summarizer._aggregate(day)
        by_proj = defaultdict(float)
        for key, sec in agg["by_proj"].items():
            by_proj[" | ".join(key[:3])] += sec
        result[day] = {
            "total": agg["total"], "idle": agg["idle"],
            "by_app": agg["by_app"], "by_cat": agg["by_cat"], "by_proj": by_proj,
            "work": sum(s for k, s in agg["by_proj"].items() if is_work(k)),
            "context": summarizer._build_context(day)[0],
        }
    out.write_text(json.dumps(result, indent=1, sort_keys=True, ensure_ascii=False),
                   encoding="utf-8")
    print(f"{len(result)} days, {sum(d['total'] for d in result.values()):.0f} active seconds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
