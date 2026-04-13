#!/usr/bin/env python3
"""Run an intelligence pass. Designed to be called from cron.

Usage:
    python scripts/intelligence_pass.py --morning
    python scripts/intelligence_pass.py --midday
    python scripts/intelligence_pass.py --eod
    python scripts/intelligence_pass.py --weekly

Crontab example (Eastern Time, UTC-4):
    30 11 * * 1-5  python scripts/intelligence_pass.py --morning
    0  17 * * 1-5  python scripts/intelligence_pass.py --midday
    45 20 * * 1-5  python scripts/intelligence_pass.py --eod
    0  20 * * 5    python scripts/intelligence_pass.py --weekly
"""

import argparse
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from turnkey.config import load_config
from turnkey.intelligence.engine import IntelligenceEngine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("logs/intelligence.log", mode="a"),
    ],
)
logger = logging.getLogger("intelligence_pass")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run an intelligence pass")
    parser.add_argument("--morning", action="store_true")
    parser.add_argument("--midday", action="store_true")
    parser.add_argument("--eod", action="store_true")
    parser.add_argument("--weekly", action="store_true")
    parser.add_argument("--config", default="turnkey.yaml")
    args = parser.parse_args()

    pass_type = "morning"
    if args.midday:
        pass_type = "midday"
    elif args.eod:
        pass_type = "eod"
    elif args.weekly:
        pass_type = "weekly"

    config = load_config(args.config)

    engine = IntelligenceEngine(
        tracking_db=config.database.tracking_path,
        main_db=config.database.path,
        escalation_threshold=config.intelligence.escalation_threshold,
    )

    try:
        result = engine.run_pass(pass_type)
        logger.info(
            f"{pass_type} pass: {result['deals']} deals, "
            f"{len(result['delegations'])} delegations"
        )
    except Exception:
        logger.exception(f"Intelligence pass failed: {pass_type}")
        sys.exit(1)


if __name__ == "__main__":
    main()
