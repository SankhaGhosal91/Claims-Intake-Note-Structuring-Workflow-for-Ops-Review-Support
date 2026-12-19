"""Run the full Phase-1 setup: init DB, load reference data, load dataset."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from claims_intake.db import init_db, table_counts       # noqa: E402
from claims_intake.reference import load_reference        # noqa: E402
from claims_intake.reference.dataset import load_dataset  # noqa: E402


def main() -> None:
    print("== Step 3: init database ==")
    init_db(reset=True)
    print("== Step 4: load reference data ==")
    load_reference()
    print("== Step 5: load synthetic dataset ==")
    load_dataset()
    print("\n== Final table counts ==")
    for name, count in table_counts().items():
        print(f"  {name:<28} {count:>6} rows")


if __name__ == "__main__":
    main()
