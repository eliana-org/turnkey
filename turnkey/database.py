"""SQLite database initialization and schema management.

Two databases:
- turnkey.db:  Operational state (deal cache, contact cache, email tracking, lead cache)
- tracking.db: Business state (action items, deadlines, deal status, tasks, communications)

Both use WAL mode for concurrent read/write access. All tables use IF NOT EXISTS
for safe re-runs.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path


def init_main_db(path: str | Path = "./data/turnkey.db") -> sqlite3.Connection:
    """Initialize the main operational database."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")

    conn.executescript("""
        -- Deal cache: snapshot of pipeline deals for fast lookup
        CREATE TABLE IF NOT EXISTS deal_cache (
            deal_id         TEXT PRIMARY KEY,
            address         TEXT,
            client_name     TEXT,
            deal_type       TEXT,       -- buyer, seller, rental
            stage           TEXT,       -- current lifecycle stage
            status          TEXT,       -- active, pending, closed, archived
            pipeline_item_id TEXT,      -- ID in the pipeline tool (Monday, Notion, etc.)
            crm_lead_id     TEXT,       -- ID in the CRM (Lofty, FUB, etc.)
            chat_channel_id TEXT,       -- Deal-specific chat channel
            data            TEXT,       -- JSON blob for adapter-specific fields
            updated_at      TEXT DEFAULT (datetime('now'))
        );

        -- Contact cache: people associated with deals
        CREATE TABLE IF NOT EXISTS contact_cache (
            contact_id      TEXT PRIMARY KEY,
            name            TEXT,
            email           TEXT,
            phone           TEXT,
            role            TEXT,       -- buyer, seller, agent, lender, title, inspector, appraiser
            deal_id         TEXT,
            crm_id          TEXT,
            data            TEXT,
            updated_at      TEXT DEFAULT (datetime('now'))
        );

        -- Email tracking: which emails have been processed
        CREATE TABLE IF NOT EXISTS processed_emails (
            email_id        TEXT PRIMARY KEY,
            deal_id         TEXT,
            subject         TEXT,
            sender          TEXT,
            email_type      TEXT,       -- inspection_report, appraisal, contract, etc.
            processed_at    TEXT DEFAULT (datetime('now'))
        );

        -- Email-deal mapping: links emails to deals
        CREATE TABLE IF NOT EXISTS email_deal_map (
            email_id        TEXT,
            deal_id         TEXT,
            match_method    TEXT,       -- sender, address, name, mls, domain
            confidence      REAL,
            PRIMARY KEY (email_id, deal_id)
        );

        -- CRM lead cache: hot/active leads from CRM
        CREATE TABLE IF NOT EXISTS lead_cache (
            lead_id         TEXT PRIMARY KEY,
            name            TEXT,
            email           TEXT,
            phone           TEXT,
            stage           TEXT,
            source          TEXT,
            lead_type       TEXT,       -- buyer, seller, renter, investor
            assigned_to     TEXT,
            last_activity   TEXT,
            data            TEXT,
            updated_at      TEXT DEFAULT (datetime('now'))
        );

        -- Event registry: deduplication for processed events
        CREATE TABLE IF NOT EXISTS event_registry (
            event_id        TEXT PRIMARY KEY,
            event_type      TEXT,
            processed_at    TEXT DEFAULT (datetime('now'))
        );

        -- Session state: agent session tracking
        CREATE TABLE IF NOT EXISTS session_state (
            agent_id        TEXT PRIMARY KEY,
            session_id      TEXT,
            started_at      TEXT,
            last_active     TEXT,
            message_count   INTEGER DEFAULT 0,
            data            TEXT
        );

        -- Deal roster: active deal contact roster for email matching
        CREATE TABLE IF NOT EXISTS deal_roster (
            deal_id         TEXT,
            contact_email   TEXT,
            contact_name    TEXT,
            contact_role    TEXT,
            PRIMARY KEY (deal_id, contact_email)
        );

        CREATE INDEX IF NOT EXISTS idx_deal_cache_stage ON deal_cache(stage);
        CREATE INDEX IF NOT EXISTS idx_deal_cache_status ON deal_cache(status);
        CREATE INDEX IF NOT EXISTS idx_contact_cache_deal ON contact_cache(deal_id);
        CREATE INDEX IF NOT EXISTS idx_lead_cache_stage ON lead_cache(stage);
        CREATE INDEX IF NOT EXISTS idx_processed_emails_deal ON processed_emails(deal_id);
    """)

    conn.commit()
    return conn


def init_tracking_db(path: str | Path = "./data/tracking.db") -> sqlite3.Connection:
    """Initialize the business tracking database."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")

    conn.executescript("""
        -- Action items: non-deal tasks (general follow-ups, admin, etc.)
        CREATE TABLE IF NOT EXISTS action_items (
            item_id         TEXT PRIMARY KEY,
            title           TEXT NOT NULL,
            description     TEXT,
            source          TEXT,       -- which agent/script created it
            priority        TEXT DEFAULT 'normal',  -- low, normal, high, critical
            status          TEXT DEFAULT 'pending',  -- pending, in_progress, done, dismissed
            due_date        TEXT,
            created_at      TEXT DEFAULT (datetime('now')),
            completed_at    TEXT,
            data            TEXT
        );

        -- Deal deadlines: key dates for active deals
        CREATE TABLE IF NOT EXISTS deal_deadlines (
            deadline_id     TEXT PRIMARY KEY,
            deal_id         TEXT NOT NULL,
            deadline_type   TEXT NOT NULL,  -- inspection, appraisal, financing, closing, etc.
            due_date        TEXT NOT NULL,
            status          TEXT DEFAULT 'pending',
            notes           TEXT,
            created_at      TEXT DEFAULT (datetime('now'))
        );

        -- Deal status: current state snapshot per deal
        CREATE TABLE IF NOT EXISTS deal_status (
            deal_id         TEXT PRIMARY KEY,
            address         TEXT,
            stage           TEXT,
            status          TEXT,
            friction_score  INTEGER DEFAULT 0,
            last_activity   TEXT,
            blockers        TEXT,       -- JSON array of blocker descriptions
            updated_at      TEXT DEFAULT (datetime('now'))
        );

        -- Deal tasks: structured task tracking with pipeline sync
        CREATE TABLE IF NOT EXISTS deal_tasks (
            task_id         TEXT PRIMARY KEY,  -- structured ID like [DT-001]
            deal_id         TEXT NOT NULL,
            title           TEXT NOT NULL,
            status          TEXT DEFAULT 'pending',  -- pending, in_progress, done, skipped
            assigned_to     TEXT,
            due_date        TEXT,
            pipeline_item_id TEXT,      -- subitem ID in pipeline tool for bidirectional sync
            completed_at    TEXT,
            created_at      TEXT DEFAULT (datetime('now')),
            data            TEXT
        );

        -- Communications: log of all deal-related communications
        CREATE TABLE IF NOT EXISTS communications (
            comm_id         TEXT PRIMARY KEY,
            deal_id         TEXT,
            lead_id         TEXT,
            channel         TEXT,       -- email, phone, text, chat
            direction       TEXT,       -- inbound, outbound
            summary         TEXT,
            participants    TEXT,       -- JSON array
            logged_at       TEXT DEFAULT (datetime('now')),
            data            TEXT
        );

        -- Sphere touches: relationship tracking for sphere of influence
        CREATE TABLE IF NOT EXISTS sphere_touches (
            touch_id        TEXT PRIMARY KEY,
            contact_id      TEXT NOT NULL,
            touch_type      TEXT,       -- call, email, text, social, event, gift, card
            notes           TEXT,
            touched_at      TEXT DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_deal_tasks_deal ON deal_tasks(deal_id);
        CREATE INDEX IF NOT EXISTS idx_deal_tasks_status ON deal_tasks(status);
        CREATE INDEX IF NOT EXISTS idx_deal_deadlines_deal ON deal_deadlines(deal_id);
        CREATE INDEX IF NOT EXISTS idx_deal_deadlines_due ON deal_deadlines(due_date);
        CREATE INDEX IF NOT EXISTS idx_communications_deal ON communications(deal_id);
        CREATE INDEX IF NOT EXISTS idx_action_items_status ON action_items(status);
        CREATE INDEX IF NOT EXISTS idx_sphere_touches_contact ON sphere_touches(contact_id);
    """)

    conn.commit()
    return conn


def init_all(data_dir: str | Path = "./data") -> tuple[sqlite3.Connection, sqlite3.Connection]:
    """Initialize both databases. Returns (main_conn, tracking_conn)."""
    data_dir = Path(data_dir)
    main = init_main_db(data_dir / "turnkey.db")
    tracking = init_tracking_db(data_dir / "tracking.db")
    return main, tracking
