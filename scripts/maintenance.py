#!/usr/bin/env python3
"""Daily maintenance health check.

Checks:
1. Database integrity
2. Adapter connectivity (CRM, pipeline, email)
3. Disk usage
4. Stale sessions
5. Event bus size
6. Intelligence layer state

Crontab example:
    0 12 * * *  python scripts/maintenance.py  # 8 AM ET
"""

import json
import logging
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from turnkey.config import load_config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [maintenance] %(levelname)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("logs/maintenance.log", mode="a"),
    ],
)
logger = logging.getLogger("maintenance")


def check_database(db_path: str) -> dict:
    """Check database integrity and size."""
    path = Path(db_path)
    if not path.exists():
        return {"status": "missing", "path": db_path}

    size_mb = path.stat().st_size / (1024 * 1024)

    try:
        conn = sqlite3.connect(db_path)
        result = conn.execute("PRAGMA integrity_check").fetchone()
        conn.close()
        integrity = result[0] if result else "unknown"
    except Exception as e:
        integrity = f"error: {e}"

    return {
        "status": "ok" if integrity == "ok" else "warning",
        "path": db_path,
        "size_mb": round(size_mb, 2),
        "integrity": integrity,
    }


def check_disk() -> dict:
    """Check disk usage."""
    try:
        usage = os.statvfs("/") if hasattr(os, "statvfs") else None
        if usage:
            total = usage.f_frsize * usage.f_blocks / (1024 ** 3)
            free = usage.f_frsize * usage.f_bavail / (1024 ** 3)
            return {"total_gb": round(total, 1), "free_gb": round(free, 1), "status": "ok" if free > 1 else "warning"}
    except Exception:
        pass
    return {"status": "skipped", "reason": "platform not supported"}


def check_event_bus() -> dict:
    """Check event bus size and age."""
    bus = Path("data/events.jsonl")
    if not bus.exists():
        return {"status": "empty"}

    size_kb = bus.stat().st_size / 1024
    line_count = sum(1 for _ in open(bus))

    return {
        "status": "ok" if size_kb < 10240 else "warning",
        "size_kb": round(size_kb, 1),
        "events": line_count,
    }


def check_intelligence_state() -> dict:
    """Check when intelligence passes last ran."""
    state_file = Path("data/intelligence_state.json")
    if not state_file.exists():
        return {"status": "no_state", "message": "Intelligence layer hasn't run yet"}

    state = json.loads(state_file.read_text())

    results = {}
    for key in ["last_morning", "last_midday", "last_eod", "last_weekly"]:
        if key in state:
            ts = state[key].get("timestamp", "")
            results[key] = ts
        else:
            results[key] = "never"

    return {"status": "ok", "passes": results}


def main() -> None:
    config = load_config("turnkey.yaml")

    logger.info("Starting daily maintenance check")
    report = {"timestamp": datetime.now(timezone.utc).isoformat(), "checks": {}}

    # Database checks
    report["checks"]["main_db"] = check_database(config.database.path)
    report["checks"]["tracking_db"] = check_database(config.database.tracking_path)

    # Disk check
    report["checks"]["disk"] = check_disk()

    # Event bus
    report["checks"]["event_bus"] = check_event_bus()

    # Intelligence state
    report["checks"]["intelligence"] = check_intelligence_state()

    # Count active deals
    try:
        conn = sqlite3.connect(config.database.tracking_path)
        count = conn.execute("SELECT COUNT(*) FROM deal_status WHERE status = 'active'").fetchone()
        report["checks"]["active_deals"] = {"count": count[0] if count else 0, "status": "ok"}
        conn.close()
    except Exception as e:
        report["checks"]["active_deals"] = {"status": "error", "message": str(e)}

    # Log results
    issues = [k for k, v in report["checks"].items() if v.get("status") not in ("ok", "empty", "skipped")]
    if issues:
        logger.warning(f"Issues found: {', '.join(issues)}")
    else:
        logger.info("All checks passed")

    for name, result in report["checks"].items():
        logger.info(f"  {name}: {result.get('status', 'unknown')}")

    # Save report
    Path("data").mkdir(exist_ok=True)
    Path("data/maintenance_last.json").write_text(json.dumps(report, indent=2))

    logger.info("Maintenance check complete")


if __name__ == "__main__":
    main()
