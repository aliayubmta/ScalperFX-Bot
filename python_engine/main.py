import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.api_server import main as run_api_server
from database.seed import ensure_seeded
from python_engine.news_analysis.news_intelligence import refresh_economic_news
from python_engine.strategies.mtf_scalping import scan_all_symbols_and_persist


def main() -> None:
    parser = argparse.ArgumentParser(description="AegisQuant MT5 Python Quantitative Engine")
    parser.add_argument("--scan-once", action="store_true", help="Run a single MTF & SMC scan across all instruments and print summary.")
    args = parser.parse_args()

    if args.scan_once:
        ensure_seeded()
        refresh_economic_news()
        results = scan_all_symbols_and_persist(auto_execute=False)
        print(json.dumps([{"symbol": r["symbol"], "direction": r["direction"], "score": r["confidence_score"], "status": r["status"]} for r in results], indent=2))
        return

    run_api_server()


if __name__ == "__main__":
    main()
