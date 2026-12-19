"""Phase 4 — semantic search over the notes (Step 20).

Usage:
    python scripts/search.py "water seepage in kitchen"
    python scripts/search.py --build            # (re)build the index only
"""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from claims_intake.ai import build_index, semantic_search  # noqa: E402
from claims_intake.ai.embeddings import get_embedder  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="Semantic search over claim notes.")
    ap.add_argument("query", nargs="?", default=None)
    ap.add_argument("--build", action="store_true", help="(re)build the index")
    ap.add_argument("-k", type=int, default=5)
    args = ap.parse_args()

    emb = get_embedder()
    if args.build or not args.query:
        n = build_index(embedder=emb)
        print(f"Indexed {n} chunks (embedder={emb.name}).")
        if not args.query:
            return
    else:
        # auto-build if the index is empty, so a query never silently returns nothing
        from claims_intake.db import get_connection
        with get_connection() as c:
            empty = c.execute("SELECT COUNT(*) n FROM note_chunks").fetchone()["n"] == 0
        if empty:
            n = build_index(embedder=emb)
            print(f"(index was empty — indexed {n} chunks)")
    print(f'\nTop {args.k} matches for: "{args.query}"\n')
    for h in semantic_search(args.query, k=args.k, embedder=emb):
        print(f"  {h.score:.3f}  {h.claim_note_id}  | {h.snippet}")


if __name__ == "__main__":
    main()
