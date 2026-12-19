"""Phase 3 — run deterministic processing over all notes and export outputs.

Usage:
    python scripts/process.py            # process all notes, write outputs
    python scripts/process.py --limit 5  # process the first 5 (quick check)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from claims_intake.processing import process_all, export_processed  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the deterministic processing pipeline.")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    results = process_all(limit=args.limit)
    manual = sum(1 for r in results if r.manual_review_required == "Yes")
    with_disc = sum(1 for r in results if r.discrepancies)
    print(f"Processed {len(results)} notes")
    print(f"  routed to manual review : {manual}")
    print(f"  with >=1 discrepancy    : {with_disc}")

    paths = export_processed(ROOT / "data" / "outputs")
    print(f"\nOutputs written:\n  {paths['json']}\n  {paths['csv']}")


if __name__ == "__main__":
    main()
