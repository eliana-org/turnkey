"""Intelligence engine — orchestrates daily passes with LLM synthesis.

The engine runs 4 daily passes:
1. **Morning** — Full deal sweep, today's priorities, delegation assignments
2. **Midday** — Check progress on morning delegations, new friction detection
3. **End of Day** — Day summary, rolling items, KPI snapshot
4. **Weekly** — Week recap, pipeline health, trend analysis

Each pass:
1. Gathers data from databases (deterministic, no LLM)
2. Calculates friction scores (deterministic)
3. Sends structured data to LLM for synthesis and delegation recommendations
4. Writes INTELLIGENCE.md to the workspace
5. Posts formatted results to chat
6. Emits events to the event bus

The engine is LLM-provider-agnostic — it calls whatever provider is configured
in turnkey.yaml.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from turnkey.intelligence.scoring import (
    DealSnapshot,
    FrictionResult,
    FrictionWeights,
    calculate_friction_score,
    gather_deal_snapshots_from_db,
)
from turnkey.event_bus import emit

logger = logging.getLogger("turnkey.intelligence")


# ── Pass Prompts ────────────────────────────────────────────────────────

MORNING_SYSTEM = """You are the intelligence layer for a real estate operations platform.
You receive structured deal data with friction scores and must produce:
1. A prioritized list of deals needing attention (highest friction first)
2. Specific delegation recommendations (which agent should handle what)
3. A brief summary of today's priorities

Be direct. No fluff. Focus on what needs action NOW."""

MORNING_USER = """## Today's Deal Intelligence

Date: {date}
Active Deals: {deal_count}
High Friction (7+): {high_friction_count}

### Deal Status
{deal_summaries}

### Overdue Tasks
{overdue_summary}

### Upcoming Deadlines (Next 7 Days)
{deadline_summary}

---
Produce:
1. PRIORITIES: Top 3-5 items needing attention today
2. DELEGATIONS: Which agent should handle each (transaction, growth, analyst, content_creator, operations)
3. SUMMARY: 2-3 sentence overview of pipeline health"""

MIDDAY_SYSTEM = """You are checking progress on morning delegations and scanning for new friction.
Focus on: what changed since morning, what's stuck, what needs escalation."""

EOD_SYSTEM = """You are producing an end-of-day summary.
Focus on: what was accomplished, what's rolling to tomorrow, any KPI changes."""

WEEKLY_SYSTEM = """You are producing a weekly intelligence summary.
Focus on: pipeline trends, win/loss patterns, team performance, strategic recommendations."""


# ── Delegation Mapping ──────────────────────────────────────────────────

DELEGATION_MAP: dict[str, list[str]] = {
    "transaction": ["deadline", "overdue_tasks", "blockers"],
    "growth": ["communication_gap", "stagnation"],
    "analyst": ["missing_data"],
    "content_creator": [],
    "operations": [],
}


def recommend_delegation(result: FrictionResult) -> str | None:
    """Recommend which agent should handle a deal's friction.

    Returns agent ID or None if no delegation needed.
    """
    if result.score < 4:
        return None

    # Find the highest-weighted factor and map it to an agent
    if not result.factors:
        return None

    top_factor = max(result.factors, key=result.factors.get)
    for agent, factors in DELEGATION_MAP.items():
        if top_factor in factors:
            return agent

    return "transaction"  # Default to transaction engine


# ── Intelligence Engine ─────────────────────────────────────────────────

class IntelligenceEngine:
    """Orchestrates intelligence passes.

    Args:
        llm_fn: Callable that takes (system_prompt, user_prompt) and returns LLM response text.
                 This keeps the engine LLM-agnostic.
        workspace_dir: Path to write INTELLIGENCE.md.
        chat_fn: Optional callable to post results to chat. Takes (channel_id, content).
        tracking_db: Path to tracking database.
        main_db: Path to main database.
        weights: Optional custom friction scoring weights.
    """

    def __init__(
        self,
        llm_fn: Any = None,
        workspace_dir: str = "./workspaces/chief_of_staff",
        chat_fn: Any = None,
        tracking_db: str = "./data/tracking.db",
        main_db: str = "./data/turnkey.db",
        weights: FrictionWeights | None = None,
        escalation_threshold: int = 8,
    ) -> None:
        self._llm_fn = llm_fn
        self._workspace_dir = Path(workspace_dir)
        self._chat_fn = chat_fn
        self._tracking_db = tracking_db
        self._main_db = main_db
        self._weights = weights or FrictionWeights()
        self._escalation_threshold = escalation_threshold
        self._state_path = Path("./data/intelligence_state.json")

    def run_pass(self, pass_type: str = "morning") -> dict[str, Any]:
        """Run an intelligence pass.

        Args:
            pass_type: One of 'morning', 'midday', 'eod', 'weekly'.

        Returns:
            Dict with 'deals', 'delegations', 'summary', and 'scores'.
        """
        logger.info(f"Running {pass_type} intelligence pass")

        # Step 1: Gather data
        snapshots = gather_deal_snapshots_from_db(self._tracking_db, self._main_db)

        # Step 2: Score all deals
        scored: list[tuple[DealSnapshot, FrictionResult]] = []
        for snap in snapshots:
            result = calculate_friction_score(snap, self._weights)
            scored.append((snap, result))

        # Sort by friction (highest first)
        scored.sort(key=lambda x: x[1].score, reverse=True)

        # Step 3: Generate delegations
        delegations: list[dict[str, str]] = []
        for snap, result in scored:
            agent = recommend_delegation(result)
            if agent:
                delegations.append({
                    "deal_id": snap.deal_id,
                    "address": snap.address,
                    "agent": agent,
                    "score": result.score,
                    "reason": result.top_factors[0] if result.top_factors else "High friction",
                })

        # Step 4: LLM synthesis (if available)
        llm_output = ""
        if self._llm_fn:
            system_prompt = {
                "morning": MORNING_SYSTEM,
                "midday": MIDDAY_SYSTEM,
                "eod": EOD_SYSTEM,
                "weekly": WEEKLY_SYSTEM,
            }.get(pass_type, MORNING_SYSTEM)

            user_prompt = self._format_pass_data(pass_type, scored, delegations)
            try:
                llm_output = self._llm_fn(system_prompt, user_prompt)
            except Exception as e:
                logger.warning(f"LLM synthesis failed: {e}. Using deterministic fallback.")
                llm_output = self._deterministic_summary(scored, delegations)
        else:
            llm_output = self._deterministic_summary(scored, delegations)

        # Step 5: Write INTELLIGENCE.md
        self._write_intelligence_md(pass_type, scored, delegations, llm_output)

        # Step 6: Emit events
        for d in delegations:
            emit(
                event_type=f"intelligence.delegation.{d['agent']}",
                source="intelligence",
                data=d,
            )

        emit(
            event_type=f"intelligence.pass.{pass_type}",
            source="intelligence",
            data={
                "deal_count": len(snapshots),
                "high_friction": sum(1 for _, r in scored if r.score >= 7),
                "delegations": len(delegations),
            },
        )

        # Step 7: Save state
        self._save_state(pass_type, scored, delegations)

        result_data = {
            "pass_type": pass_type,
            "deals": len(snapshots),
            "scores": [
                {"deal_id": s.deal_id, "address": s.address, "score": r.score, "color": r.color}
                for s, r in scored
            ],
            "delegations": delegations,
            "summary": llm_output,
        }

        logger.info(
            f"{pass_type} pass complete: {len(snapshots)} deals, "
            f"{sum(1 for _, r in scored if r.score >= 7)} high friction, "
            f"{len(delegations)} delegations"
        )

        return result_data

    def _format_pass_data(
        self,
        pass_type: str,
        scored: list[tuple[DealSnapshot, FrictionResult]],
        delegations: list[dict[str, str]],
    ) -> str:
        """Format deal data for LLM consumption."""
        deal_summaries = []
        for snap, result in scored:
            factors_str = " | ".join(result.top_factors) if result.top_factors else "On track"
            deal_summaries.append(
                f"- [{result.color.upper()}] {snap.address or snap.deal_id} "
                f"(Score: {result.score}/10, Stage: {snap.stage}) — {factors_str}"
            )

        overdue = [
            f"- {s.address}: {s.overdue_tasks} overdue"
            for s, _ in scored if s.overdue_tasks > 0
        ]

        deadlines = [
            f"- {s.address}: deadline in {s.nearest_deadline_days} days"
            for s, _ in scored
            if s.nearest_deadline_days is not None and 0 <= s.nearest_deadline_days <= 7
        ]

        high_friction = sum(1 for _, r in scored if r.score >= 7)

        return MORNING_USER.format(
            date=datetime.now().strftime("%Y-%m-%d"),
            deal_count=len(scored),
            high_friction_count=high_friction,
            deal_summaries="\n".join(deal_summaries) or "No active deals",
            overdue_summary="\n".join(overdue) or "None",
            deadline_summary="\n".join(deadlines) or "None in next 7 days",
        )

    def _deterministic_summary(
        self,
        scored: list[tuple[DealSnapshot, FrictionResult]],
        delegations: list[dict[str, str]],
    ) -> str:
        """Generate a deterministic summary without LLM."""
        lines = [f"# Intelligence Report — {datetime.now().strftime('%Y-%m-%d %H:%M')}"]
        lines.append(f"\nActive deals: {len(scored)}")

        high = [(s, r) for s, r in scored if r.score >= 7]
        if high:
            lines.append(f"\n## High Friction ({len(high)} deals)")
            for snap, result in high:
                lines.append(f"- **{snap.address or snap.deal_id}** — Score: {result.score}/10")
                for f in result.top_factors:
                    lines.append(f"  - {f}")

        if delegations:
            lines.append(f"\n## Delegations ({len(delegations)})")
            for d in delegations:
                lines.append(f"- {d['address']}: → {d['agent']} ({d['reason']})")

        return "\n".join(lines)

    def _write_intelligence_md(
        self,
        pass_type: str,
        scored: list[tuple[DealSnapshot, FrictionResult]],
        delegations: list[dict[str, str]],
        llm_output: str,
    ) -> None:
        """Write INTELLIGENCE.md to the workspace."""
        self._workspace_dir.mkdir(parents=True, exist_ok=True)
        path = self._workspace_dir / "INTELLIGENCE.md"

        content = f"""# Intelligence Layer — {pass_type.title()} Pass
Updated: {datetime.now(timezone.utc).isoformat()}

## Pipeline Summary
- Active deals: {len(scored)}
- High friction (7+): {sum(1 for _, r in scored if r.score >= 7)}
- Delegations: {len(delegations)}

## Friction Scores
| Deal | Score | Color | Top Factor |
|------|-------|-------|------------|
"""
        for snap, result in scored:
            factor = result.top_factors[0] if result.top_factors else "—"
            content += f"| {snap.address or snap.deal_id} | {result.score}/10 | {result.color} | {factor} |\n"

        if delegations:
            content += "\n## Active Delegations\n"
            for d in delegations:
                content += f"- **{d['address']}** → {d['agent']} — {d['reason']}\n"

        content += f"\n## Analysis\n{llm_output}\n"

        path.write_text(content)
        logger.debug(f"Wrote {path}")

    def _save_state(
        self,
        pass_type: str,
        scored: list[tuple[DealSnapshot, FrictionResult]],
        delegations: list[dict[str, str]],
    ) -> None:
        """Persist intelligence state for cross-pass continuity."""
        self._state_path.parent.mkdir(parents=True, exist_ok=True)

        state = {}
        if self._state_path.exists():
            try:
                state = json.loads(self._state_path.read_text())
            except json.JSONDecodeError:
                state = {}

        state[f"last_{pass_type}"] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "deal_count": len(scored),
            "high_friction": sum(1 for _, r in scored if r.score >= 7),
            "delegations": len(delegations),
            "scores": {s.deal_id: r.score for s, r in scored},
        }

        self._state_path.write_text(json.dumps(state, indent=2))
