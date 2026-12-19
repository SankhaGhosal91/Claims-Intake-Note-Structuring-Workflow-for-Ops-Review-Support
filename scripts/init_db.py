"""Step 3 — initialize the SQLite database from schema.sql.

Usage:
    python scripts/init_db.py            # create if absent
    python scripts/init_db.py --reset    # drop & recreate (clean rebuild)
"""
import argparse
import sys
from pathlib import Path

# allow running as a plain script without installing the package
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from claims_intake.db import init_db, table_counts  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="Initialize the claims intake database.")
    ap.add_argument("--reset", action="store_true", help="drop and recreate the database")
    args = ap.parse_args()

    path = init_db(reset=args.reset)
    print(f"Database ready at: {path}")
    print("Tables:")
    for name, count in table_counts().items():
        print(f"  {name:<28} {count:>6} rows")


if __name__ == "__main__":
    main()
