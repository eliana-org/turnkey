"""JSONL-based event bus for cross-agent coordination.

Events are appended atomically to a JSONL file. Agents read events by type,
source, or time range. The bus supports archival rotation to prevent unbounded
growth.

This is intentionally simple — no message broker, no pub/sub server. Just a
file that agents append to and read from. It works because real estate
operations don't need sub-second event delivery; they need reliable,
inspectable state.
"""

from __future__ import annotations

import json
import os
import shutil
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


_write_lock = threading.Lock()


def emit(
    event_type: str,
    source: str,
    data: dict[str, Any],
    *,
    bus_path: str | Path = "./data/events.jsonl",
) -> dict[str, Any]:
    """Append an event to the bus. Thread-safe via file lock.

    Args:
        event_type: Event classification (e.g., "deal.updated", "task.completed")
        source: Agent or script that emitted the event
        data: Arbitrary payload

    Returns:
        The full event record that was written.
    """
    bus_path = Path(bus_path)
    bus_path.parent.mkdir(parents=True, exist_ok=True)

    event = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "type": event_type,
        "source": source,
        "data": data,
    }

    line = json.dumps(event, separators=(",", ":")) + "\n"

    with _write_lock:
        with open(bus_path, "a", encoding="utf-8") as f:
            f.write(line)

    return event


def read(
    *,
    event_type: str | None = None,
    source: str | None = None,
    since: datetime | None = None,
    limit: int = 100,
    bus_path: str | Path = "./data/events.jsonl",
) -> list[dict[str, Any]]:
    """Read events from the bus with optional filters.

    Args:
        event_type: Filter by event type prefix (e.g., "deal." matches "deal.updated")
        source: Filter by source agent/script
        since: Only return events after this timestamp
        limit: Maximum number of events to return (newest first)

    Returns:
        List of matching events, newest first.
    """
    bus_path = Path(bus_path)
    if not bus_path.exists():
        return []

    events = []
    with open(bus_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            if event_type and not event.get("type", "").startswith(event_type):
                continue
            if source and event.get("source") != source:
                continue
            if since:
                event_ts = datetime.fromisoformat(event["ts"])
                if event_ts < since:
                    continue

            events.append(event)

    events.reverse()
    return events[:limit]


def rotate(
    *,
    max_age_days: int = 30,
    bus_path: str | Path = "./data/events.jsonl",
) -> int:
    """Archive events older than max_age_days.

    Moves the current bus file to events.jsonl.archive.{date} and creates a
    new bus file with only recent events.

    Returns:
        Number of archived events.
    """
    bus_path = Path(bus_path)
    if not bus_path.exists():
        return 0

    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    keep = []
    archived = 0

    with open(bus_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                event_ts = datetime.fromisoformat(event["ts"])
                if event_ts >= cutoff:
                    keep.append(line)
                else:
                    archived += 1
            except (json.JSONDecodeError, KeyError):
                keep.append(line)

    if archived > 0:
        archive_name = f"{bus_path}.archive.{datetime.now().strftime('%Y%m%d')}"
        shutil.copy2(bus_path, archive_name)

        with open(bus_path, "w", encoding="utf-8") as f:
            for line in keep:
                f.write(line + "\n")

    return archived
