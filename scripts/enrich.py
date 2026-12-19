"""Phase 4 — add narrative, grounding, and confidence to processed notes.

Usage:
    python scripts/enrich.py               # enrich ALL processed notes
    python scripts/enrich.py --limit 5     # enrich only the first 5 (good for testing Gemini)
"""
import argparse
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from claims_intake.ai import enrich_all, get_backend  # noqa: E402
from claims_intake.processing import export_processed  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser(description="Enrich processed notes with the AI layer.")
    ap.add_argument("--limit", type=int, default=None, help="only enrich the first N notes")
    args = ap.parse_args()

    backend = get_backend()
    print(f"AI backend: {backend.name}" + (f"  (limit {args.limit})" if args.limit else ""))
    results = enrich_all(backend=backend, limit=args.limit)

    conf = Counter(r.confidence_level for r in results)
    manual = sum(1 for r in results if r.manual_review_required == "Yes")
    print(f"Enriched {len(results)} notes")
    print(f"  confidence: {dict(conf)}")
    print(f"  manual review required: {manual}")
    paths = export_processed(ROOT / "data" / "outputs")
    print(f"\nOutputs refreshed:\n  {paths['json']}\n  {paths['csv']}")


if __name__ == "__main__":
    main()
