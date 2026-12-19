"""Step 4 — load canonical reference taxonomies into the database."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from claims_intake.reference import load_reference  # noqa: E402


def main() -> None:
    counts = load_reference()
    print("Reference data loaded:")
    for name, count in counts.items():
        print(f"  {name:<28} {count:>4} rows")


if __name__ == "__main__":
    main()
