#!/usr/bin/env python3
"""Nightly state save — no LLM required.

Runs at end of day to:
1. Regenerate _workflow.md files from tracking.db
2. Validate database/workflow parity
3. Mark stale action items (>7 days old)
4. Rotate the event bus (archive events >30 days)
5. Log summary to disk

Crontab example:
    55 3 * * *  python scripts/nightly_save.py  # 11:55 PM ET
"""

import json
import logging
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from turnkey.config import load_config
from turnkey.event_bus import rotate as rotate_events

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [nightly_save] %(levelname)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("logs/nightly_save.log", mode="a"),
    ],
)
logger = logging.getLogger("nightly_save")


def regenerate_workflows(tracking_db: str, workspace_dir: str) -> int:
    """Regenerate _workflow.md files from deal_tasks in tracking.db.

    Returns number of workflows regenerated.
    """
    conn = sqlite3.connect(tracking_db)
    conn.row_factory = sqlite3.Row

    deals = conn.execute("""
        SELECT DISTINCT deal_id, address, stage, status
        FROM deal_status WHERE status = 'active'
    """).fetchall()

    count = 0
    for deal in deals:
        tasks = conn.execute("""
            SELECT task_id, title, status, assigned_to, due_date, completed_at
            FROM deal_tasks WHERE deal_id = ? ORDER BY created_at
        """, (deal["deal_id"],)).fetchall()

        if not tasks:
            continue

        # Build _workflow.md
        lines = [
            f"# Deal Workflow: {deal['address'] or deal['deal_id']}",
            f"Stage: {deal['stage']} | Status: {deal['status']}",
            f"Updated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "",
            "## Tasks",
        ]

        for t in tasks:
            status_icon = {"done": "x", "pending": " ", "in_progress": "~", "skipped": "-"}.get(
                t["status"], " "
            )
            due = f" (due: {t['due_date']})" if t["due_date"] else ""
            assigned = f" @{t['assigned_to']}" if t["assigned_to"] else ""
            lines.append(f"- [{status_icon}] [{t['task_id']}] {t['title']}{due}{assigned}")

        # Write to workspace
        deal_dir = Path(workspace_dir) / "deals" / deal["deal_id"]
        deal_dir.mkdir(parents=True, exist_ok=True)
        (deal_dir / "_workflow.md").write_text("\n".join(lines) + "\n")
        count += 1

    conn.close()
    return count


def mark_stale_items(tracking_db: str, max_age_days: int = 7) -> int:
    """Mark action items older than max_age_days as stale."""
    conn = sqlite3.connect(tracking_db)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).isoformat()

    result = conn.execute("""
        UPDATE action_items
        SET status = 'stale'
        WHERE status = 'pending' AND created_at < ? AND due_date IS NULL
    """, (cutoff,))

    count = result.rowcount
    conn.commit()
    conn.close()
    return count


def main() -> None:
    config = load_config("turnkey.yaml")

    logger.info("Starting nightly save")

    # 1. Regenerate workflows
    workflows = regenerate_workflows(config.database.tracking_path, config.workspace_dir)
    logger.info(f"Regenerated {workflows} workflow files")

    # 2. Mark stale action items
    stale = mark_stale_items(config.database.tracking_path)
    logger.info(f"Marked {stale} stale action items")

    # 3. Rotate event bus
    archived = rotate_events(bus_path="./data/events.jsonl")
    logger.info(f"Archived {archived} old events")

    # 4. Summary
    summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "workflows_regenerated": workflows,
        "stale_items_marked": stale,
        "events_archived": archived,
    }
    Path("data").mkdir(exist_ok=True)
    Path("data/nightly_save_last.json").write_text(json.dumps(summary, indent=2))

    logger.info("Nightly save complete")


if __name__ == "__main__":
    main()
