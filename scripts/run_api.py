"""Launch the FastAPI backend (Step 27).

Usage:
    python scripts/run_api.py                 # default 127.0.0.1:8000
    python scripts/run_api.py --port 8001      # pick a port if 8000 is busy
    python scripts/run_api.py --host 0.0.0.0 --port 8000   # expose on the network
"""
import argparse
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Run the Claims Intake API.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--reload", action="store_true")
    args = ap.parse_args()
    print(f"Starting API on http://{args.host}:{args.port}  (docs at /docs)")
    uvicorn.run("claims_intake.api:app", host=args.host, port=args.port, reload=args.reload)
