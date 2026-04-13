"""Lofty CRM adapter — full implementation.

Lofty (formerly Chime) is a popular real estate CRM. This adapter supports dual
authentication:

1. **Official API** (api.lofty.com/v1.0) — Permanent API key. Covers most CRUD ops.
2. **Legacy session** (crm.lofty.com) — Cookie-based auth with MD5 signature.
   Required for dashboard-only features. Session cookies expire and must be
   refreshed periodically.

Zero external dependencies — uses only Python stdlib (urllib, hashlib, json, ssl).

## Setup

```yaml
# turnkey.yaml
adapters:
  crm:
    provider: lofty
    api_key: ${LOFTY_API_KEY}          # Required: Official API key
    session_path: ./credentials/lofty_session.json  # Optional: legacy session
    signature_secret: ""               # Required for legacy auth
    user_id: ""                        # Your Lofty user ID
```

## Session Refresh

Legacy session cookies expire. To refresh:
1. Open Chrome -> crm.lofty.com -> F12 -> Network
2. Copy any request as cURL
3. Extract cookies and update lofty_session.json

Or implement the lofty-session skill for automated refresh.
"""

from __future__ import annotations

import hashlib
import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from turnkey.adapters.crm.base import CRMAdapter, Lead, LeadCreate


OFFICIAL_BASE = "https://api.lofty.com/v1.0"
LEGACY_BASE = "https://crm.lofty.com"


def _compute_signature(
    body: str,
    path: str,
    client_info: str,
    platform: str,
    timestamp: str,
    secret: str,
) -> str:
    """Compute MD5 signature for legacy Lofty API requests.

    The signature is an MD5 hash of the concatenation of:
    body + path + clientInfo + platform + timestamp + secret
    """
    raw = f"{body}{path}{client_info}{platform}{timestamp}{secret}"
    return hashlib.md5(raw.encode()).hexdigest()


class LoftyAdapter(CRMAdapter):
    """Full Lofty CRM adapter with dual authentication.

    Args:
        api_key: Official API key from Lofty developer settings.
        session_path: Path to lofty_session.json for legacy auth.
        signature_secret: MD5 signature secret for legacy API.
        user_id: Your Lofty user ID.
        stage_map: Dict mapping stage names to integer IDs.
    """

    def __init__(
        self,
        api_key: str = "",
        session_path: str = "",
        signature_secret: str = "",
        user_id: str = "",
        stage_map: dict[str, int] | None = None,
    ) -> None:
        self._api_key = api_key
        self._session_path = session_path
        self._signature_secret = signature_secret
        self._user_id = user_id
        self._stage_map = stage_map or {}
        self._stage_name_map: dict[int, str] = {v: k for k, v in self._stage_map.items()}

        # Legacy session state
        self._cookies: dict[str, str] = {}
        self._device_id: str = ""
        self._session_loaded = False

        # SSL context for urllib
        self._ssl_ctx = ssl.create_default_context()

    # ── Session Management ──────────────────────────────────────────────

    def _load_session(self) -> None:
        """Load legacy session cookies from file."""
        if self._session_loaded or not self._session_path:
            return

        path = Path(self._session_path)
        if not path.exists():
            return

        data = json.loads(path.read_text())
        self._cookies = data.get("cookies", {})
        self._device_id = data.get("config", {}).get("device_id", "")
        self._session_loaded = True

    # ── HTTP Core ───────────────────────────────────────────────────────

    def _official_request(
        self,
        method: str,
        endpoint: str,
        data: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Make an official API request to api.lofty.com."""
        url = f"{OFFICIAL_BASE}{endpoint}"
        if params:
            url += "?" + urllib.parse.urlencode(params)

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        body = json.dumps(data).encode() if data else None

        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, context=self._ssl_ctx, timeout=30) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            error_body = e.read().decode() if e.fp else ""
            raise LoftyAPIError(f"Official API {method} {endpoint}: {e.code} {error_body}") from e

    def _legacy_request(
        self,
        method: str,
        path: str,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Make a legacy request to crm.lofty.com with signature auth."""
        self._load_session()
        if not self._cookies:
            raise LoftyAPIError("Legacy session not loaded. Provide session_path in config.")

        timestamp = str(int(time.time()))
        body_str = json.dumps(data, separators=(",", ":")) if data else ""
        client_info = self._device_id
        platform = "web"

        signature = _compute_signature(
            body_str, path, client_info, platform, timestamp, self._signature_secret
        )

        cookie_str = "; ".join(f"{k}={v}" for k, v in self._cookies.items())

        headers = {
            "Content-Type": "application/json",
            "Cookie": cookie_str,
            "X-Signature": signature,
            "X-Timestamp": timestamp,
            "X-Client-Info": client_info,
            "X-Platform": platform,
        }

        url = f"{LEGACY_BASE}{path}"
        body = body_str.encode() if body_str else None

        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, context=self._ssl_ctx, timeout=30) as resp:
                result = json.loads(resp.read().decode())
                if isinstance(result, dict) and result.get("code") not in (None, 0, 200):
                    raise LoftyAPIError(f"Legacy API error: {result}")
                return result
        except urllib.error.HTTPError as e:
            error_body = e.read().decode() if e.fp else ""
            raise LoftyAPIError(f"Legacy API {method} {path}: {e.code} {error_body}") from e

    # ── CRMAdapter Interface ────────────────────────────────────────────

    def get_lead(self, lead_id: str) -> Lead:
        """Fetch a single lead by ID."""
        if self._api_key:
            data = self._official_request("GET", f"/leads/{lead_id}")
            return self._normalize_lead(data)
        else:
            data = self._legacy_request("POST", "/api/leads/detail", {"leadId": lead_id})
            return self._normalize_legacy_lead(data.get("data", {}))

    def search_leads(self, query: str, **filters: Any) -> list[Lead]:
        """Search leads by name, email, phone, or address."""
        if self._api_key:
            params: dict[str, str] = {}
            if query:
                params["search"] = query
            if "stage" in filters:
                params["stage"] = str(filters["stage"])
            if "lead_type" in filters:
                params["type"] = str(filters["lead_type"])
            params["limit"] = str(filters.get("limit", 50))

            data = self._official_request("GET", "/leads", params=params)
            leads_raw = data.get("data", data.get("leads", []))
            if isinstance(leads_raw, list):
                return [self._normalize_lead(l) for l in leads_raw]
            return []
        else:
            payload = {"keyword": query, "pageSize": filters.get("limit", 50), "page": 1}
            data = self._legacy_request("POST", "/api/leads/search", payload)
            return [self._normalize_legacy_lead(l) for l in data.get("data", {}).get("list", [])]

    def create_lead(self, data: LeadCreate) -> str:
        """Create a new lead in Lofty."""
        payload: dict[str, Any] = {
            "firstName": data.first_name,
            "lastName": data.last_name,
        }
        if data.email:
            payload["email"] = data.email
        if data.phone:
            payload["phone"] = data.phone
        if data.source:
            payload["source"] = data.source
        if data.lead_type:
            payload["type"] = data.lead_type
        if data.tags:
            payload["tags"] = data.tags
        if data.notes:
            payload["note"] = data.notes
        payload.update(data.extra)

        if self._api_key:
            result = self._official_request("POST", "/leads", payload)
            return str(result.get("id", result.get("data", {}).get("id", "")))
        else:
            result = self._legacy_request("POST", "/api/leads/create", payload)
            return str(result.get("data", {}).get("leadId", ""))

    def update_lead(self, lead_id: str, updates: dict[str, Any]) -> None:
        """Update fields on a lead."""
        if self._api_key:
            self._official_request("PUT", f"/leads/{lead_id}", updates)
        else:
            updates["leadId"] = lead_id
            self._legacy_request("POST", "/api/leads/update", updates)

    def get_stages(self) -> list[dict[str, Any]]:
        """Return pipeline stages."""
        if self._api_key:
            try:
                data = self._official_request("GET", "/leads/stages")
                return data.get("data", [])
            except LoftyAPIError:
                pass

        # Fall back to configured stage map
        return [{"id": v, "name": k} for k, v in self._stage_map.items()]

    def set_stage(self, lead_id: str, stage: str) -> None:
        """Move a lead to a pipeline stage.

        Handles the Official/Legacy API difference:
        - Official API: requires stage NAME string
        - Legacy API: requires stage ID integer
        """
        if self._api_key:
            # Official API uses stage name
            self._official_request("PUT", f"/leads/{lead_id}", {"stage": stage})
        else:
            # Legacy uses integer ID
            stage_id = self._stage_map.get(stage)
            if stage_id is None:
                raise LoftyAPIError(f"Unknown stage: {stage}. Configure stage_map in adapter config.")
            self._legacy_request("POST", "/api/leads/update", {
                "leadId": lead_id, "stage_id": stage_id
            })

    def add_note(self, lead_id: str, content: str) -> None:
        """Add a note to a lead."""
        if self._api_key:
            self._official_request("POST", f"/leads/{lead_id}/notes", {"content": content})
        else:
            self._legacy_request("POST", "/api/leads/notes/add", {
                "leadId": lead_id, "content": content
            })

    def get_notes(self, lead_id: str) -> list[dict[str, Any]]:
        """Get all notes for a lead."""
        if self._api_key:
            data = self._official_request("GET", f"/leads/{lead_id}/notes")
            return data.get("data", [])
        else:
            data = self._legacy_request("POST", "/api/leads/notes/list", {"leadId": lead_id})
            return data.get("data", {}).get("list", [])

    def add_tag(self, lead_id: str, tag: str) -> None:
        """Add a tag to a lead."""
        if self._api_key:
            self._official_request("POST", f"/leads/{lead_id}/tags", {"tag": tag})
        else:
            self._legacy_request("POST", "/api/leads/tags/add", {
                "leadId": lead_id, "tag": tag
            })

    def remove_tag(self, lead_id: str, tag: str) -> None:
        """Remove a tag from a lead."""
        if self._api_key:
            self._official_request("DELETE", f"/leads/{lead_id}/tags/{tag}")
        else:
            self._legacy_request("POST", "/api/leads/tags/remove", {
                "leadId": lead_id, "tag": tag
            })

    def get_tasks(self, lead_id: str) -> list[dict[str, Any]]:
        """Get tasks for a lead."""
        if self._api_key:
            data = self._official_request("GET", f"/leads/{lead_id}/tasks")
            return data.get("data", [])
        else:
            data = self._legacy_request("POST", "/api/leads/tasks/list", {"leadId": lead_id})
            return data.get("data", {}).get("list", [])

    def create_task(self, lead_id: str, title: str, due_date: str | None = None, **kwargs: Any) -> str:
        """Create a task for a lead."""
        payload: dict[str, Any] = {"leadId": lead_id, "title": title}
        if due_date:
            payload["dueDate"] = due_date
        payload.update(kwargs)

        if self._api_key:
            result = self._official_request("POST", f"/leads/{lead_id}/tasks", payload)
            return str(result.get("id", ""))
        else:
            result = self._legacy_request("POST", "/api/leads/tasks/add", payload)
            return str(result.get("data", {}).get("taskId", ""))

    def complete_task(self, task_id: str) -> None:
        """Mark a task as complete."""
        if self._api_key:
            self._official_request("PUT", f"/tasks/{task_id}", {"status": "completed"})
        else:
            self._legacy_request("POST", "/api/leads/tasks/update", {
                "taskId": task_id, "status": 2  # 2 = completed in legacy API
            })

    def log_activity(self, lead_id: str, activity_type: str, description: str) -> None:
        """Log a call, email, or other activity."""
        type_map = {"call": "call", "email": "email", "text": "sms", "meeting": "meeting", "note": "note"}
        lofty_type = type_map.get(activity_type, activity_type)

        if self._api_key:
            self._official_request("POST", f"/leads/{lead_id}/activities", {
                "type": lofty_type, "description": description
            })
        else:
            self._legacy_request("POST", "/api/leads/activity/add", {
                "leadId": lead_id, "type": lofty_type, "content": description
            })

    def ping(self) -> bool:
        """Test the Lofty connection."""
        try:
            if self._api_key:
                self._official_request("GET", "/user")
                return True
            else:
                self._legacy_request("POST", "/api/user/info", {})
                return True
        except Exception:
            return False

    # ── Lofty-Specific Methods (beyond CRMAdapter interface) ────────────

    def get_all_leads(self, page: int = 1, page_size: int = 50) -> dict[str, Any]:
        """Get paginated lead list."""
        if self._api_key:
            return self._official_request("GET", "/leads", params={
                "page": str(page), "limit": str(page_size)
            })
        else:
            return self._legacy_request("POST", "/api/leads/list", {
                "page": page, "pageSize": page_size
            })

    def assign_lead(self, lead_id: str, agent_id: str) -> None:
        """Assign a lead to an agent."""
        if self._api_key:
            self._official_request("PUT", f"/leads/{lead_id}", {"assignedTo": agent_id})
        else:
            self._legacy_request("POST", "/api/leads/assign", {
                "leadId": lead_id, "userId": agent_id
            })

    def log_call(self, lead_id: str, direction: str, duration: int = 0, notes: str = "") -> None:
        """Log a phone call against a lead."""
        if self._api_key:
            self._official_request("POST", f"/leads/{lead_id}/calls", {
                "direction": direction, "duration": duration, "notes": notes
            })
        else:
            self._legacy_request("POST", "/api/leads/calls/log", {
                "leadId": lead_id, "direction": direction,
                "duration": duration, "content": notes
            })

    def get_communication_history(self, lead_id: str) -> list[dict[str, Any]]:
        """Get full communication history for a lead."""
        if self._api_key:
            data = self._official_request("GET", f"/leads/{lead_id}/communications")
            return data.get("data", [])
        else:
            data = self._legacy_request("POST", "/api/leads/comm/history", {"leadId": lead_id})
            return data.get("data", {}).get("list", [])

    def get_transactions(self, lead_id: str) -> list[dict[str, Any]]:
        """Get transactions linked to a lead."""
        if self._api_key:
            data = self._official_request("GET", f"/leads/{lead_id}/transactions")
            return data.get("data", [])
        else:
            data = self._legacy_request("POST", "/api/transactions/list", {"leadId": lead_id})
            return data.get("data", {}).get("list", [])

    def create_transaction(self, lead_id: str, transaction_data: dict[str, Any]) -> str:
        """Create a transaction for a lead."""
        transaction_data["leadId"] = lead_id
        if self._api_key:
            result = self._official_request("POST", "/transactions", transaction_data)
            return str(result.get("id", ""))
        else:
            result = self._legacy_request("POST", "/api/transactions/add", transaction_data)
            return str(result.get("data", {}).get("transactionId", ""))

    def get_listings(self, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
        """Get MLS listings."""
        if self._api_key:
            data = self._official_request("GET", "/listings", params=params or {})
            return data.get("data", [])
        return []

    def get_lead_routing_rules(self) -> list[dict[str, Any]]:
        """Get lead routing configuration."""
        if self._api_key:
            data = self._official_request("GET", "/lead-routing/rules")
            return data.get("data", [])
        return []

    def get_team_members(self) -> list[dict[str, Any]]:
        """Get team member list."""
        if self._api_key:
            data = self._official_request("GET", "/members")
            return data.get("data", [])
        else:
            data = self._legacy_request("POST", "/api/org/members", {})
            return data.get("data", {}).get("list", [])

    def get_custom_fields(self) -> list[dict[str, Any]]:
        """Get custom field definitions."""
        if self._api_key:
            data = self._official_request("GET", "/custom-fields")
            return data.get("data", [])
        return []

    def get_lead_ponds(self) -> list[dict[str, Any]]:
        """Get lead pond configurations."""
        if self._api_key:
            data = self._official_request("GET", "/lead-ponds")
            return data.get("data", [])
        return []

    def create_webhook(self, url: str, events: list[str]) -> str:
        """Register a webhook for CRM events.

        Args:
            url: Webhook callback URL.
            events: List of event types (e.g., 'lead.created', 'lead.stage_changed').

        Returns:
            Webhook ID.
        """
        if self._api_key:
            result = self._official_request("POST", "/webhooks", {
                "url": url, "events": events
            })
            return str(result.get("id", ""))
        raise LoftyAPIError("Webhooks require Official API key")

    def delete_webhook(self, webhook_id: str) -> None:
        """Delete a webhook."""
        if self._api_key:
            self._official_request("DELETE", f"/webhooks/{webhook_id}")
        else:
            raise LoftyAPIError("Webhooks require Official API key")

    def whoami(self) -> dict[str, Any]:
        """Get current authenticated user info."""
        if self._api_key:
            return self._official_request("GET", "/user")
        else:
            return self._legacy_request("POST", "/api/user/info", {})

    # ── Normalization ───────────────────────────────────────────────────

    def _normalize_lead(self, data: dict[str, Any]) -> Lead:
        """Normalize an official API lead response."""
        return Lead(
            id=str(data.get("id", "")),
            name=f"{data.get('firstName', '')} {data.get('lastName', '')}".strip(),
            email=data.get("email") or data.get("emails", [{}])[0].get("email") if data.get("emails") else data.get("email"),
            phone=data.get("phone") or data.get("phones", [{}])[0].get("phone") if data.get("phones") else data.get("phone"),
            stage=data.get("stage", ""),
            source=data.get("source", ""),
            lead_type=data.get("type", ""),
            assigned_to=str(data.get("assignedTo", "")),
            tags=data.get("tags", []),
            last_activity=data.get("lastActivity", ""),
            created_at=data.get("createdAt", ""),
            raw=data,
        )

    def _normalize_legacy_lead(self, data: dict[str, Any]) -> Lead:
        """Normalize a legacy API lead response."""
        stage_id = data.get("stage_id")
        stage_name = self._stage_name_map.get(stage_id, str(stage_id)) if stage_id else ""

        return Lead(
            id=str(data.get("leadId", data.get("id", ""))),
            name=data.get("name", f"{data.get('firstName', '')} {data.get('lastName', '')}".strip()),
            email=data.get("email", ""),
            phone=data.get("phone", ""),
            stage=stage_name,
            source=data.get("source", ""),
            lead_type=str(data.get("type", "")),
            assigned_to=str(data.get("assignee", "")),
            tags=data.get("tags", []),
            last_activity=data.get("lastActivityTime", ""),
            created_at=data.get("createTime", ""),
            raw=data,
        )


class LoftyAPIError(Exception):
    """Raised when a Lofty API call fails."""
    pass
