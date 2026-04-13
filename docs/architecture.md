# Architecture

## System Overview

Turnkey is a multi-agent AI operations platform. It consists of:

1. **Agent Layer** — 7 specialized AI agents, each with a defined role and skill set
2. **Adapter Layer** — Pluggable integrations for CRM, pipeline, email, calendar, and chat
3. **Intelligence Layer** — Automated friction scoring, daily passes, and delegation
4. **Data Layer** — SQLite databases for operational and business state
5. **Event Bus** — JSONL-based cross-agent coordination
6. **Skill System** — Domain-specific workflows loaded from SKILL.md files

## Data Flow

```
User Message (Discord/Slack)
    ↓
Chat Adapter → Agent Router (Chief of Staff)
    ↓
Route to specialist agent based on intent
    ↓
Agent reads context from:
  - Workspace memory (_workflow.md, INTELLIGENCE.md)
  - Database (deal_cache, tracking)
  - Adapter queries (CRM, pipeline)
    ↓
Agent takes action via:
  - Adapter writes (update CRM, create task)
  - Database writes (log communication, update status)
  - Event bus (emit event for other agents)
  - Chat response (reply in channel)
```

## Database Schema

### turnkey.db (Operational State)
- `deal_cache` — Snapshot of pipeline deals for fast lookup
- `contact_cache` — People associated with deals
- `processed_emails` — Email deduplication
- `email_deal_map` — Links emails to deals
- `lead_cache` — Hot/active leads from CRM
- `event_registry` — Event deduplication
- `session_state` — Agent session tracking
- `deal_roster` — Active deal contact roster

### tracking.db (Business State)
- `deal_status` — Current state per deal (stage, friction, blockers)
- `deal_tasks` — Structured tasks with pipeline sync
- `deal_deadlines` — Key dates (inspection, appraisal, closing)
- `action_items` — Non-deal tasks
- `communications` — Communication log
- `sphere_touches` — Relationship tracking

## Intelligence Layer

The intelligence layer is the brain of the operation. It runs on a schedule
(cron-driven) and produces actionable insights.

### Scoring Algorithm

Friction score = weighted sum of 6 factors, normalized to 1-10:

| Factor | Weight | What It Measures |
|--------|--------|-----------------|
| Deadline proximity | 2.0 | Days until nearest deadline |
| Blockers | 2.0 | Known blockers on the deal |
| Stagnation | 1.5 | Days since any activity |
| Overdue tasks | 2.0 | Tasks past their due date |
| Communication gap | 1.0 | Days since last communication |
| Missing data | 0.5 | Empty required fields/contacts |

### Delegation Logic

High-friction factors map to agent specialties:
- Deadline/overdue/blockers → Transaction Engine
- Communication gap/stagnation → Growth Engine
- Missing data → Analyst

## Event Bus

Events are JSONL records appended to `data/events.jsonl`:

```json
{"ts":"2026-04-12T15:30:00Z","type":"deal.stage_changed","source":"lifecycle","data":{"deal_id":"D001","from_stage":"contract","to_stage":"inspection"}}
```

Events enable loose coupling between agents and scripts. An agent doesn't need
to know about every script that cares about deal stage changes — it just emits
the event, and interested parties read it.

## Adapter Pattern

Every external service goes through an adapter interface:

```
turnkey/adapters/
├── crm/
│   ├── base.py      ← CRMAdapter ABC
│   ├── lofty.py     ← Full implementation
│   └── ...          ← Your adapter here
├── pipeline/
│   ├── base.py      ← PipelineAdapter ABC
│   ├── monday.py    ← Full implementation
│   └── ...
├── email/
│   ├── base.py      ← EmailAdapter ABC (draft-only!)
│   └── gmail.py
├── calendar/
│   └── ...
└── chat/
    └── ...
```

The rest of the system never imports a specific adapter — it works through the
base class interface. Config determines which implementation gets loaded.

## Skill System

Skills are SKILL.md files that define agent instructions for specific workflows.
They're loaded at runtime and injected into the agent's context when triggered.

A skill file is just markdown with structured sections:
- **Trigger** — When to activate
- **Hard Gate** — Required inputs (must be present before proceeding)
- **Process** — Step-by-step instructions
- **Output** — Expected output format
- **Rules** — Constraints and safety guardrails
