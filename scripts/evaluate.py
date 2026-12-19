"""Phase 7 — run the evaluation suite and write a report (Step 30)."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from claims_intake.eval import evaluate  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    rep = evaluate().to_dict()
    print("=== Evaluation report (directional, vs starter labels) ===")
    print(f"  notes evaluated        : {rep['n']}")
    print(f"  category agreement     : {rep['category_agreement']:.1%}")
    print(f"  manual-review agreement: {rep['manual_review_agreement']:.1%}")
    print(f"  queue agreement        : {rep['queue_agreement']:.1%}")
    print("  extraction coverage    :")
    for k, v in rep["extraction_coverage"].items():
        print(f"      {k:<20} {v:.1%}")
    print("  edge cases caught      :")
    for k, v in rep["edge_cases"].items():
        print(f"      {k:<24} {'YES' if v else 'no'}")
    out = ROOT / "data" / "outputs" / "evaluation_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=2))
    print(f"\nWritten: {out}")


if __name__ == "__main__":
    main()
