"""Phase 2 — ingest a file or a folder of files into the database.

Usage:
    python scripts/ingest.py data/raw/sample_attachments
    python scripts/ingest.py path/to/one_file.pdf
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from claims_intake.ingestion import ingest_path, start_run, finish_run  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="Ingest documents into the claims database.")
    ap.add_argument("path", help="a file or a directory of files")
    args = ap.parse_args()

    run_id = start_run()
    results = ingest_path(args.path, run_id=run_id)
    finish_run(run_id)

    by_status = {}
    for r in results:
        by_status.setdefault(r.status, []).append(r)

    print(f"Run {run_id[:8]} — {len(results)} record(s) processed\n")
    for status in ("ingested", "duplicate", "quarantined"):
        rows = by_status.get(status, [])
        if not rows:
            continue
        print(f"{status.upper()} ({len(rows)}):")
        for r in rows:
            ocr = " [OCR]" if r.ocr_used else ""
            nid = r.claim_note_id or "-"
            print(f"  {Path(r.source_path).name:<40} {r.kind:<6} {nid:<16}{ocr} {r.detail}")
        print()


if __name__ == "__main__":
    main()
