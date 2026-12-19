"""Step 5 — load the synthetic dataset pack into the database."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from claims_intake.reference.dataset import load_dataset  # noqa: E402


def main() -> None:
    counts = load_dataset()
    print("Dataset loaded:")
    for name, count in counts.items():
        print(f"  {name:<28} {count:>4}")


if __name__ == "__main__":
    main()
