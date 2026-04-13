# Adapter Guide

## Overview

Adapters are the integration layer between Turnkey and external services. Every
CRM, pipeline tool, email provider, calendar, and chat platform connects through
an adapter interface.

## Why Adapters?

Real estate professionals use different tools. Some use Lofty, others use Follow
Up Boss. Some use Monday.com, others use Notion. The adapter pattern means you
don't have to rewrite the intelligence layer, deal lifecycle, or skills when you
switch tools — just swap the adapter.

## Available Adapters

| Category | Provider | Module | Status |
|----------|----------|--------|--------|
| CRM | Lofty | `turnkey.adapters.crm.lofty` | Full |
| CRM | Follow Up Boss | — | Stub (needs implementation) |
| CRM | KVCore | — | Stub |
| Pipeline | Monday.com | `turnkey.adapters.pipeline.monday` | Full |
| Pipeline | Notion | — | Stub |
| Email | Gmail | `turnkey.adapters.email.gmail` | Planned |
| Calendar | Google Calendar | `turnkey.adapters.calendar.google_calendar` | Planned |
| Chat | Discord | `turnkey.adapters.chat.discord` | Planned |

## Writing a CRM Adapter

### 1. Create the file

```python
# turnkey/adapters/crm/followupboss.py

from turnkey.adapters.crm.base import CRMAdapter, Lead, LeadCreate

class FollowUpBossAdapter(CRMAdapter):
    def __init__(self, api_key: str = "", system: str = "", **kwargs):
        self._api_key = api_key
        self._system = system
        self._base_url = "https://api.followupboss.com/v1"
    ...
```

### 2. Implement all abstract methods

The base class defines these methods you MUST implement:

**Lead CRUD:**
- `get_lead(lead_id)` — Fetch a lead by ID
- `search_leads(query, **filters)` — Search leads
- `create_lead(data)` — Create a lead, return ID
- `update_lead(lead_id, updates)` — Update lead fields

**Pipeline:**
- `get_stages()` — Return pipeline stages
- `set_stage(lead_id, stage)` — Move a lead to a stage

**Notes & Tags:**
- `add_note(lead_id, content)` — Add a note
- `get_notes(lead_id)` — Get notes
- `add_tag(lead_id, tag)` / `remove_tag(lead_id, tag)`

**Tasks:**
- `get_tasks(lead_id)` — Get tasks
- `create_task(lead_id, title, due_date)` — Create a task
- `complete_task(task_id)` — Mark complete

**Activity & Health:**
- `log_activity(lead_id, type, description)` — Log call/email/etc.
- `ping()` — Test connection

### 3. Normalize responses

All methods must return normalized dataclasses (`Lead`, etc.), not raw API
responses. The `raw` field on each dataclass carries the original response
for adapter-specific needs.

### 4. Handle authentication

Credentials come from the config file. Never hardcode keys. Support environment
variable interpolation (`${ENV_VAR}` syntax).

### 5. Test it

```python
adapter = FollowUpBossAdapter(api_key="your-key")
assert adapter.ping() == True

lead = adapter.get_lead("12345")
assert isinstance(lead, Lead)
assert lead.name != ""
```

## Writing a Pipeline Adapter

Same pattern as CRM. Key methods:

- `get_board_schema(board_id)` — Column definitions
- `get_item(item_id)` / `get_items(board_id)` — Fetch deals
- `create_item(board_id, data)` — Create a deal
- `update_item(item_id, column_values)` — Update columns
- `move_item(item_id, group_id)` — Change stage
- `get_subitems(item_id)` — Get tasks
- `create_subitem(item_id, name)` — Create a task
- `search(board_id, query)` — Search deals

### Important: Typed Fragments

If you're building a Monday.com-compatible adapter, remember that `board_relation`
and `mirror` columns return EMPTY without typed GraphQL fragments:

```graphql
... on BoardRelationValue { linked_item_ids display_value }
... on MirrorValue { display_value }
```

This is a common gotcha that causes silent data loss.

## Email Adapter Safety

The email adapter is **draft-only by default**. There is no `send()` method in the
base class. This is intentional — in real estate, an accidentally sent email to a
client can damage a relationship or kill a deal.

If you need auto-send, implement it in your adapter behind an explicit config flag
and document the risks clearly.
