"""Phase 5 — quality-control operations (Steps 23-26).

Usage:
    python scripts/qc.py duplicates [--threshold 0.8] [--semantic]
    python scripts/qc.py timeline CI-2026-0001        # show timeline + relationships
    python scripts/qc.py seal                          # seal all timelines
    python scripts/qc.py verify [CI-2026-0001]         # verify integrity (all or one)
    python scripts/qc.py quarantine                    # list open quarantine items
    python scripts/qc.py recover                        # process/enrich any gaps
"""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from claims_intake import qc  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="Quality-control operations.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("duplicates"); d.add_argument("--threshold", type=float, default=0.80)
    d.add_argument("--semantic", action="store_true")
    t = sub.add_parser("timeline"); t.add_argument("note_id")
    sub.add_parser("seal")
    v = sub.add_parser("verify"); v.add_argument("note_id", nargs="?", default=None)
    sub.add_parser("quarantine")
    sub.add_parser("recover")
    args = ap.parse_args()

    if args.cmd == "duplicates":
        pairs = qc.detect_duplicates(threshold=args.threshold,
                                     method="semantic" if args.semantic else "fuzzy")
        print(f"{len(pairs)} near-duplicate pair(s):")
        for p in pairs:
            print(f"  {p.claim_note_id} ~ {p.duplicate_of}  score={p.score}  ({p.detail})")

    elif args.cmd == "timeline":
        print(f"Timeline for {args.note_id}:")
        for e in qc.get_timeline(args.note_id):
            print(f"  {e.event_time}  {e.event_type:<20} {e.detail}")
        rel = qc.get_relationships(args.note_id)
        print("Relationships:")
        print(f"  duplicates of this: {rel.duplicates or '-'}")
        print(f"  this duplicates   : {rel.duplicate_of or '-'}")
        print(f"  same claimant     : {rel.same_claimant or '-'}")

    elif args.cmd == "seal":
        n = qc.seal_all(); print(f"Sealed {n} note timelines.")

    elif args.cmd == "verify":
        if args.note_id:
            ok, msg = qc.verify_integrity(args.note_id)
            print(f"{args.note_id}: {'OK' if ok else 'FAIL'} — {msg}")
        else:
            import sqlite3, sys as _s
            from claims_intake.db import get_connection
            with get_connection() as c:
                ids = [r["claim_note_id"] for r in c.execute("SELECT DISTINCT claim_note_id FROM timeline_seals")]
            bad = 0
            for nid in ids:
                ok, msg = qc.verify_integrity(nid)
                if not ok:
                    bad += 1; print(f"  {nid}: FAIL — {msg}")
            print(f"Verified {len(ids)} sealed timelines; {bad} tampered.")

    elif args.cmd == "quarantine":
        items = qc.list_quarantine(resolved=False)
        print(f"{len(items)} open quarantine item(s):")
        for it in items:
            print(f"  #{it.id}  {it.reason_code:<18} note={it.claim_note_id or '-':<16} {it.detail}")
        print("summary:", qc.quarantine_summary())

    elif args.cmd == "recover":
        rep = qc.recover()
        print(f"Recovery report:")
        print(f"  unprocessed found/fixed: {rep.unprocessed_found}/{rep.processed_now}")
        print(f"  unenriched  found/fixed: {rep.unenriched_found}/{rep.enriched_now}")
        if rep.failures:
            print("  failures:"); [print("   ", f) for f in rep.failures]


if __name__ == "__main__":
    main()
