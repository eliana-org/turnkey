"""9-stage deal lifecycle state machine.

Every real estate deal flows through these stages:

    Listing → Marketing → Showings → Offer → Contract → Inspection → Appraisal → Closing → Post-Close

Each stage has:
- Entry criteria (what must be true to enter)
- Required tasks (auto-generated from templates)
- Exit conditions (what must be done to move forward)

The lifecycle manager tracks state transitions, generates tasks, opens deal
channels, and syncs with the pipeline adapter.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from turnkey.event_bus import emit


# ── Stage Definitions ───────────────────────────────────────────────────

STAGES = [
    "listing",
    "marketing",
    "showings",
    "offer",
    "contract",
    "inspection",
    "appraisal",
    "closing",
    "post_close",
]

STAGE_INDEX = {name: i for i, name in enumerate(STAGES)}


@dataclass
class DealState:
    """In-memory representation of a deal's lifecycle state."""
    deal_id: str
    address: str = ""
    deal_type: str = "buyer"   # buyer, seller, rental
    stage: str = "listing"
    status: str = "active"     # active, pending, closed, archived
    client_name: str = ""
    pipeline_item_id: str = ""
    crm_lead_id: str = ""
    chat_channel_id: str = ""
    created_at: str = ""
    data: dict[str, Any] = field(default_factory=dict)


class DealLifecycle:
    """Manages deal state transitions and associated side effects.

    Side effects of stage transitions:
    1. Update the pipeline adapter (move item to new group)
    2. Generate stage-specific tasks
    3. Post notification to deal chat channel
    4. Update local database
    5. Emit event to event bus
    """

    def __init__(self, tracking_db_path: str = "./data/tracking.db") -> None:
        self._db_path = tracking_db_path

    def activate_deal(
        self,
        deal_id: str,
        address: str,
        deal_type: str = "buyer",
        client_name: str = "",
        pipeline_item_id: str = "",
        crm_lead_id: str = "",
        chat_channel_id: str = "",
    ) -> DealState:
        """Create and activate a new deal.

        This is the entry point for all deals. It:
        1. Creates a deal_status record
        2. Emits a deal.activated event
        3. Returns the initial deal state
        """
        now = datetime.now(timezone.utc).isoformat()

        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute("""
                INSERT OR REPLACE INTO deal_status
                (deal_id, address, stage, status, last_activity, updated_at)
                VALUES (?, ?, 'listing', 'active', ?, ?)
            """, (deal_id, address, now, now))
            conn.commit()
        finally:
            conn.close()

        state = DealState(
            deal_id=deal_id,
            address=address,
            deal_type=deal_type,
            stage="listing",
            status="active",
            client_name=client_name,
            pipeline_item_id=pipeline_item_id,
            crm_lead_id=crm_lead_id,
            chat_channel_id=chat_channel_id,
            created_at=now,
        )

        emit("deal.activated", "lifecycle", {
            "deal_id": deal_id,
            "address": address,
            "deal_type": deal_type,
            "client": client_name,
        })

        return state

    def advance_stage(self, deal_id: str, new_stage: str) -> str:
        """Advance a deal to the next stage.

        Validates that the transition is forward (no skipping back without
        explicit override).

        Returns:
            The new stage name.

        Raises:
            ValueError: If the stage transition is invalid.
        """
        if new_stage not in STAGE_INDEX:
            raise ValueError(f"Invalid stage: {new_stage}. Valid stages: {STAGES}")

        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                "SELECT stage FROM deal_status WHERE deal_id = ?", (deal_id,)
            ).fetchone()

            if not row:
                raise ValueError(f"Deal {deal_id} not found")

            current_stage = row[0]
            current_idx = STAGE_INDEX.get(current_stage, -1)
            new_idx = STAGE_INDEX[new_stage]

            if new_idx <= current_idx:
                raise ValueError(
                    f"Cannot move from {current_stage} to {new_stage} "
                    f"(must advance forward). Use force_stage() to override."
                )

            now = datetime.now(timezone.utc).isoformat()
            conn.execute("""
                UPDATE deal_status
                SET stage = ?, last_activity = ?, updated_at = ?
                WHERE deal_id = ?
            """, (new_stage, now, now, deal_id))
            conn.commit()

        finally:
            conn.close()

        emit("deal.stage_changed", "lifecycle", {
            "deal_id": deal_id,
            "from_stage": current_stage,
            "to_stage": new_stage,
        })

        return new_stage

    def force_stage(self, deal_id: str, stage: str) -> str:
        """Force a deal to a specific stage (bypasses forward-only check).

        Use for corrections or re-listings.
        """
        if stage not in STAGE_INDEX:
            raise ValueError(f"Invalid stage: {stage}")

        conn = sqlite3.connect(self._db_path)
        now = datetime.now(timezone.utc).isoformat()
        try:
            conn.execute("""
                UPDATE deal_status
                SET stage = ?, last_activity = ?, updated_at = ?
                WHERE deal_id = ?
            """, (stage, now, now, deal_id))
            conn.commit()
        finally:
            conn.close()

        emit("deal.stage_forced", "lifecycle", {"deal_id": deal_id, "stage": stage})
        return stage

    def close_deal(self, deal_id: str, outcome: str = "closed") -> None:
        """Mark a deal as closed.

        Args:
            outcome: 'closed' (successful), 'fell_through', 'withdrawn', 'expired'
        """
        conn = sqlite3.connect(self._db_path)
        now = datetime.now(timezone.utc).isoformat()
        try:
            conn.execute("""
                UPDATE deal_status
                SET status = ?, stage = 'post_close', last_activity = ?, updated_at = ?
                WHERE deal_id = ?
            """, (outcome, now, now, deal_id))
            conn.commit()
        finally:
            conn.close()

        emit("deal.closed", "lifecycle", {"deal_id": deal_id, "outcome": outcome})

    def get_deal(self, deal_id: str) -> DealState | None:
        """Get a deal's current state."""
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT * FROM deal_status WHERE deal_id = ?", (deal_id,)
            ).fetchone()
            if not row:
                return None
            return DealState(
                deal_id=row["deal_id"],
                address=row["address"] or "",
                stage=row["stage"] or "listing",
                status=row["status"] or "active",
            )
        finally:
            conn.close()

    def get_active_deals(self) -> list[DealState]:
        """Get all active deals."""
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT * FROM deal_status WHERE status = 'active'"
            ).fetchall()
            return [
                DealState(
                    deal_id=row["deal_id"],
                    address=row["address"] or "",
                    stage=row["stage"] or "listing",
                    status=row["status"] or "active",
                )
                for row in rows
            ]
        finally:
            conn.close()

    def create_task(
        self,
        deal_id: str,
        task_id: str,
        title: str,
        assigned_to: str = "",
        due_date: str = "",
    ) -> None:
        """Create a deal task in the tracking database."""
        conn = sqlite3.connect(self._db_path)
        now = datetime.now(timezone.utc).isoformat()
        try:
            conn.execute("""
                INSERT OR IGNORE INTO deal_tasks
                (task_id, deal_id, title, status, assigned_to, due_date, created_at)
                VALUES (?, ?, ?, 'pending', ?, ?, ?)
            """, (task_id, deal_id, title, assigned_to, due_date or None, now))
            conn.commit()
        finally:
            conn.close()

    def complete_task(self, task_id: str) -> None:
        """Mark a deal task as completed."""
        conn = sqlite3.connect(self._db_path)
        now = datetime.now(timezone.utc).isoformat()
        try:
            conn.execute("""
                UPDATE deal_tasks SET status = 'done', completed_at = ? WHERE task_id = ?
            """, (now, task_id))
            conn.commit()
        finally:
            conn.close()

        emit("task.completed", "lifecycle", {"task_id": task_id})

    def log_communication(
        self,
        deal_id: str,
        channel: str,
        direction: str,
        summary: str,
        participants: list[str] | None = None,
    ) -> None:
        """Log a communication against a deal."""
        import uuid
        conn = sqlite3.connect(self._db_path)
        now = datetime.now(timezone.utc).isoformat()
        try:
            conn.execute("""
                INSERT INTO communications
                (comm_id, deal_id, channel, direction, summary, participants, logged_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                str(uuid.uuid4())[:8],
                deal_id, channel, direction, summary,
                json.dumps(participants or []), now,
            ))
            conn.commit()
        finally:
            conn.close()
