"""Deterministic friction scoring for active deals.

Each deal gets a friction score from 1-10 based on weighted factors:

1. **Deadline proximity** — How close is the nearest deadline?
2. **Blockers** — Are there known blockers on the deal?
3. **Stagnation** — How many days since last activity?
4. **Overdue tasks** — How many tasks are past due?
5. **Communication gaps** — Days since last communication?
6. **Missing data** — Are key contacts or fields empty?

Scoring is deterministic — no LLM involved. Same inputs always produce the same
score. This makes it auditable, fast, and free.

The LLM layer (in engine.py) uses these scores as input for synthesis and
delegation recommendations.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any


@dataclass
class FrictionWeights:
    """Configurable weights for friction scoring factors."""
    deadline: float = 2.0
    blockers: float = 2.0
    stagnation: float = 1.5
    overdue_tasks: float = 2.0
    communication_gap: float = 1.0
    missing_data: float = 0.5


@dataclass
class DealSnapshot:
    """Snapshot of deal state for scoring."""
    deal_id: str
    address: str = ""
    stage: str = ""
    days_in_stage: int = 0
    nearest_deadline_days: int | None = None  # None = no deadline set
    blocker_count: int = 0
    blockers: list[str] | None = None
    total_tasks: int = 0
    completed_tasks: int = 0
    overdue_tasks: int = 0
    days_since_last_activity: int = 0
    days_since_last_comm: int = 0
    missing_contacts: list[str] | None = None  # Roles without contacts
    missing_fields: list[str] | None = None    # Required fields that are empty


@dataclass
class FrictionResult:
    """Result of friction scoring."""
    deal_id: str
    score: int                 # 1-10
    factors: dict[str, float]  # Individual factor scores
    top_factors: list[str]     # Human-readable explanations of top contributors
    color: str                 # green, yellow, orange, red


def calculate_friction_score(
    deal: DealSnapshot,
    weights: FrictionWeights | None = None,
) -> FrictionResult:
    """Calculate a 1-10 friction score for a deal.

    Scoring is additive: each factor contributes a weighted amount to the raw
    score, which is then clamped to 1-10.

    Args:
        deal: Current deal state snapshot.
        weights: Optional custom weights. Defaults to standard weights.

    Returns:
        FrictionResult with score, contributing factors, and color code.
    """
    w = weights or FrictionWeights()
    factors: dict[str, float] = {}
    explanations: list[tuple[float, str]] = []

    # Factor 1: Deadline proximity
    if deal.nearest_deadline_days is not None:
        if deal.nearest_deadline_days <= 0:
            f = 1.0  # Past due
            explanations.append((f * w.deadline, f"Deadline is {abs(deal.nearest_deadline_days)} days overdue"))
        elif deal.nearest_deadline_days <= 2:
            f = 0.8
            explanations.append((f * w.deadline, f"Deadline in {deal.nearest_deadline_days} day(s)"))
        elif deal.nearest_deadline_days <= 5:
            f = 0.5
            explanations.append((f * w.deadline, f"Deadline in {deal.nearest_deadline_days} days"))
        elif deal.nearest_deadline_days <= 10:
            f = 0.2
        else:
            f = 0.0
        factors["deadline"] = f * w.deadline

    # Factor 2: Blockers
    if deal.blocker_count > 0:
        f = min(deal.blocker_count / 3, 1.0)
        factors["blockers"] = f * w.blockers
        blocker_text = deal.blockers[0] if deal.blockers else f"{deal.blocker_count} blocker(s)"
        explanations.append((f * w.blockers, f"Blocked: {blocker_text}"))

    # Factor 3: Stagnation (days without activity)
    if deal.days_since_last_activity > 3:
        if deal.days_since_last_activity > 14:
            f = 1.0
        elif deal.days_since_last_activity > 7:
            f = 0.7
        else:
            f = 0.3
        factors["stagnation"] = f * w.stagnation
        explanations.append((f * w.stagnation, f"No activity for {deal.days_since_last_activity} days"))

    # Factor 4: Overdue tasks
    if deal.overdue_tasks > 0:
        f = min(deal.overdue_tasks / 5, 1.0)
        factors["overdue_tasks"] = f * w.overdue_tasks
        explanations.append((f * w.overdue_tasks, f"{deal.overdue_tasks} overdue task(s)"))

    # Factor 5: Communication gap
    if deal.days_since_last_comm > 5:
        if deal.days_since_last_comm > 14:
            f = 1.0
        elif deal.days_since_last_comm > 7:
            f = 0.6
        else:
            f = 0.3
        factors["communication_gap"] = f * w.communication_gap
        explanations.append((f * w.communication_gap, f"No communication for {deal.days_since_last_comm} days"))

    # Factor 6: Missing data
    missing_count = len(deal.missing_contacts or []) + len(deal.missing_fields or [])
    if missing_count > 0:
        f = min(missing_count / 5, 1.0)
        factors["missing_data"] = f * w.missing_data
        missing_items = (deal.missing_contacts or []) + (deal.missing_fields or [])
        explanations.append((f * w.missing_data, f"Missing: {', '.join(missing_items[:3])}"))

    # Calculate raw score and clamp to 1-10
    raw = sum(factors.values())
    max_possible = w.deadline + w.blockers + w.stagnation + w.overdue_tasks + w.communication_gap + w.missing_data
    normalized = (raw / max_possible) * 10 if max_possible > 0 else 1
    score = max(1, min(10, round(normalized)))

    # Sort explanations by contribution (highest first)
    explanations.sort(key=lambda x: x[0], reverse=True)
    top_factors = [text for _, text in explanations[:3]]

    # Color coding
    if score <= 3:
        color = "green"
    elif score <= 6:
        color = "yellow"
    elif score <= 8:
        color = "orange"
    else:
        color = "red"

    return FrictionResult(
        deal_id=deal.deal_id,
        score=score,
        factors=factors,
        top_factors=top_factors,
        color=color,
    )


def gather_deal_snapshots_from_db(
    tracking_db_path: str = "./data/tracking.db",
    main_db_path: str = "./data/turnkey.db",
) -> list[DealSnapshot]:
    """Gather DealSnapshot objects from the local databases.

    This is the data collection step that feeds into scoring.
    """
    import sqlite3

    snapshots = []
    today = date.today()

    tracking = sqlite3.connect(tracking_db_path)
    tracking.row_factory = sqlite3.Row

    try:
        # Get active deals from deal_status
        deals = tracking.execute("""
            SELECT deal_id, address, stage, status, friction_score, last_activity, blockers
            FROM deal_status WHERE status = 'active'
        """).fetchall()

        for deal in deals:
            deal_id = deal["deal_id"]

            # Days since last activity
            days_since_activity = 0
            if deal["last_activity"]:
                try:
                    last = datetime.fromisoformat(deal["last_activity"]).date()
                    days_since_activity = (today - last).days
                except ValueError:
                    pass

            # Count tasks
            task_rows = tracking.execute("""
                SELECT status, due_date FROM deal_tasks WHERE deal_id = ?
            """, (deal_id,)).fetchall()

            total_tasks = len(task_rows)
            completed_tasks = sum(1 for t in task_rows if t["status"] in ("done", "completed"))
            overdue_tasks = 0
            for t in task_rows:
                if t["due_date"] and t["status"] not in ("done", "completed", "skipped"):
                    try:
                        due = date.fromisoformat(t["due_date"])
                        if due < today:
                            overdue_tasks += 1
                    except ValueError:
                        pass

            # Nearest deadline
            deadlines = tracking.execute("""
                SELECT due_date FROM deal_deadlines
                WHERE deal_id = ? AND status = 'pending'
                ORDER BY due_date ASC LIMIT 1
            """, (deal_id,)).fetchone()

            nearest_deadline_days = None
            if deadlines and deadlines["due_date"]:
                try:
                    dl = date.fromisoformat(deadlines["due_date"])
                    nearest_deadline_days = (dl - today).days
                except ValueError:
                    pass

            # Days since last communication
            last_comm = tracking.execute("""
                SELECT MAX(logged_at) as last FROM communications WHERE deal_id = ?
            """, (deal_id,)).fetchone()

            days_since_comm = 0
            if last_comm and last_comm["last"]:
                try:
                    lc = datetime.fromisoformat(last_comm["last"]).date()
                    days_since_comm = (today - lc).days
                except ValueError:
                    pass

            # Blockers
            blocker_list = []
            if deal["blockers"]:
                try:
                    import json
                    blocker_list = json.loads(deal["blockers"])
                except (json.JSONDecodeError, TypeError):
                    blocker_list = [deal["blockers"]]

            snapshots.append(DealSnapshot(
                deal_id=deal_id,
                address=deal["address"] or "",
                stage=deal["stage"] or "",
                days_in_stage=days_since_activity,  # Approximation
                nearest_deadline_days=nearest_deadline_days,
                blocker_count=len(blocker_list),
                blockers=blocker_list,
                total_tasks=total_tasks,
                completed_tasks=completed_tasks,
                overdue_tasks=overdue_tasks,
                days_since_last_activity=days_since_activity,
                days_since_last_comm=days_since_comm,
            ))

    finally:
        tracking.close()

    return snapshots
