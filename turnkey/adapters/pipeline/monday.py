"""Monday.com pipeline adapter — full implementation.

Monday.com is used as the deal/transaction management board. This adapter provides:

- GraphQL-based CRUD for items, subitems, and groups
- Template application (buyer/seller/rental task templates)
- Subitem date computation from contract date offsets
- Contact dedup with fuzzy name matching and nickname expansion
- Business day calculations with US Federal holiday awareness

Zero external dependencies — uses only Python stdlib.

## Setup

```yaml
# turnkey.yaml
adapters:
  pipeline:
    provider: monday
    api_token: ${MONDAY_API_TOKEN}
    boards:
      deals: "your-deals-board-id"
      offers: "your-offers-board-id"
      clients: "your-clients-board-id"
      vendors: "your-vendors-board-id"
      tasks: "your-tasks-board-id"
    templates:
      buyer: "buyer-template-id"
      seller: "seller-template-id"
      rental: "rental-template-id"
    users:
      primary: "your-user-id"
```

## Column Configuration

Monday.com boards have custom column schemas. After creating your boards, run
`turnkey discover-columns` to auto-detect column IDs, or map them manually in config.
"""

from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from typing import Any

from turnkey.adapters.pipeline.base import (
    PipelineAdapter,
    PipelineItem,
    PipelineItemCreate,
    PipelineSubitem,
)


MONDAY_API_URL = "https://api.monday.com/v2"


# ── Contact Utilities ───────────────────────────────────────────────────

# Nickname expansion for fuzzy contact matching
NICKNAMES: dict[str, list[str]] = {
    "william": ["will", "bill", "billy", "willy", "liam"],
    "robert": ["rob", "bob", "bobby", "robbie", "bert"],
    "richard": ["rick", "rich", "dick", "ricky"],
    "james": ["jim", "jimmy", "jamie"],
    "john": ["jon", "jack", "johnny"],
    "joseph": ["joe", "joey"],
    "michael": ["mike", "mikey", "mick"],
    "thomas": ["tom", "tommy"],
    "charles": ["charlie", "chuck", "chas"],
    "daniel": ["dan", "danny"],
    "matthew": ["matt", "matty"],
    "anthony": ["tony", "ant"],
    "christopher": ["chris", "topher"],
    "steven": ["steve", "stevie"],
    "edward": ["ed", "eddie", "ted", "teddy", "ned"],
    "elizabeth": ["liz", "lizzy", "beth", "betty", "eliza"],
    "margaret": ["maggie", "peggy", "meg", "marge"],
    "jennifer": ["jen", "jenny"],
    "katherine": ["kate", "kathy", "katie", "kat", "kath"],
    "patricia": ["pat", "patty", "trish"],
    "barbara": ["barb", "barbie"],
    "susan": ["sue", "susie", "suzy"],
    "jessica": ["jess", "jessie"],
    "rebecca": ["becca", "becky"],
    "stephanie": ["steph", "stevie"],
    "christine": ["chris", "tina", "chrissy"],
    "alexander": ["alex", "lex", "xander"],
    "benjamin": ["ben", "benji"],
    "nicholas": ["nick", "nicky"],
    "timothy": ["tim", "timmy"],
    "francisco": ["frank", "frankie", "pancho", "cisco"],
    "gregory": ["greg"],
    "samuel": ["sam", "sammy"],
    "patrick": ["pat", "paddy"],
    "raymond": ["ray"],
    "kenneth": ["ken", "kenny"],
    "lawrence": ["larry", "lars"],
    "jonathan": ["jon", "jonny"],
    "gerald": ["jerry", "gerry"],
    "donald": ["don", "donny"],
    "ronald": ["ron", "ronnie"],
    "douglas": ["doug", "dougie"],
    "andrew": ["andy", "drew"],
    "catherine": ["cathy", "cat", "kate"],
    "victoria": ["vicky", "tori"],
    "natalie": ["nat", "nattie"],
    "alexandra": ["alex", "lexi", "sandra"],
}

PHONE_RE = re.compile(r"[\d\(\)\-\+\s\.]{7,}")
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")


def normalize_phone(phone: str) -> str:
    """Normalize a phone number to digits only (10-digit US format)."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return digits


def fuzzy_name_match(name1: str, name2: str) -> bool:
    """Check if two names match, accounting for nicknames."""
    n1 = name1.lower().strip()
    n2 = name2.lower().strip()
    if n1 == n2:
        return True

    # Check nickname expansion
    for canonical, nicks in NICKNAMES.items():
        all_forms = [canonical] + nicks
        if n1 in all_forms and n2 in all_forms:
            return True

    return False


def extract_contacts_from_text(text: str) -> dict[str, list[str]]:
    """Extract phone numbers and emails from free text."""
    return {
        "phones": [normalize_phone(p) for p in PHONE_RE.findall(text) if len(re.sub(r"\\D", "", p)) >= 7],
        "emails": EMAIL_RE.findall(text),
    }


# ── Date Computation ────────────────────────────────────────────────────

# Buyer deal date offsets: task name -> (source_date_column, calendar_days_offset)
BUYER_DATE_OFFSETS: dict[str, tuple[str, int]] = {
    "Submit earnest money deposit": ("contract_date", 3),
    "Order home inspection": ("contract_date", 2),
    "Home inspection deadline": ("contract_date", 15),
    "Review inspection report": ("contract_date", 12),
    "Negotiate repairs": ("contract_date", 15),
    "Appraisal ordered": ("contract_date", 5),
    "Appraisal deadline": ("contract_date", 30),
    "Loan commitment deadline": ("contract_date", 30),
    "Final walkthrough": ("closing_date", -1),
    "Closing": ("closing_date", 0),
}

SELLER_DATE_OFFSETS: dict[str, tuple[str, int]] = {
    "Provide seller disclosures": ("contract_date", 3),
    "Review inspection requests": ("contract_date", 17),
    "Respond to repair requests": ("contract_date", 20),
    "Appraisal access": ("contract_date", 10),
    "Title commitment review": ("contract_date", 21),
    "Final walkthrough access": ("closing_date", -1),
    "Closing": ("closing_date", 0),
}

RENTAL_DATE_OFFSETS: dict[str, tuple[str, int]] = {
    "Application review": ("contract_date", 2),
    "Background check": ("contract_date", 3),
    "Lease preparation": ("contract_date", 5),
    "Lease signing": ("contract_date", 7),
    "Move-in inspection": ("move_in_date", -1),
    "Key handoff": ("move_in_date", 0),
}


def us_federal_holidays(year: int) -> set[date]:
    """Calculate US federal holidays for a given year."""
    holidays = set()

    # Fixed-date holidays
    holidays.add(date(year, 1, 1))    # New Year's
    holidays.add(date(year, 7, 4))    # Independence Day
    holidays.add(date(year, 11, 11))  # Veterans Day
    holidays.add(date(year, 12, 25))  # Christmas

    # MLK Day: 3rd Monday of January
    d = date(year, 1, 1)
    while d.weekday() != 0:
        d += timedelta(days=1)
    holidays.add(d + timedelta(weeks=2))

    # Presidents' Day: 3rd Monday of February
    d = date(year, 2, 1)
    while d.weekday() != 0:
        d += timedelta(days=1)
    holidays.add(d + timedelta(weeks=2))

    # Memorial Day: Last Monday of May
    d = date(year, 5, 31)
    while d.weekday() != 0:
        d -= timedelta(days=1)
    holidays.add(d)

    # Labor Day: 1st Monday of September
    d = date(year, 9, 1)
    while d.weekday() != 0:
        d += timedelta(days=1)
    holidays.add(d)

    # Columbus Day: 2nd Monday of October
    d = date(year, 10, 1)
    while d.weekday() != 0:
        d += timedelta(days=1)
    holidays.add(d + timedelta(weeks=1))

    # Thanksgiving: 4th Thursday of November
    d = date(year, 11, 1)
    while d.weekday() != 3:
        d += timedelta(days=1)
    holidays.add(d + timedelta(weeks=3))

    return holidays


def add_business_days(start: date, days: int) -> date:
    """Add business days (skipping weekends and federal holidays)."""
    holidays = us_federal_holidays(start.year) | us_federal_holidays(start.year + 1)
    current = start
    added = 0
    direction = 1 if days >= 0 else -1
    remaining = abs(days)

    while added < remaining:
        current += timedelta(days=direction)
        if current.weekday() < 5 and current not in holidays:
            added += 1

    return current


class MondayAdapter(PipelineAdapter):
    """Full Monday.com pipeline adapter via GraphQL API.

    Args:
        api_token: Monday.com API token.
        boards: Dict mapping board names to IDs.
        column_maps: Dict mapping board names to column ID maps.
        templates: Dict mapping deal types to template IDs.
        users: Dict mapping role names to user IDs.
    """

    def __init__(
        self,
        api_token: str = "",
        boards: dict[str, str] | None = None,
        column_maps: dict[str, dict[str, str]] | None = None,
        templates: dict[str, str] | None = None,
        users: dict[str, str] | None = None,
    ) -> None:
        self._token = api_token
        self._boards = boards or {}
        self._column_maps = column_maps or {}
        self._templates = templates or {}
        self._users = users or {}
        self._ssl_ctx = ssl.create_default_context()

    # ── GraphQL Core ────────────────────────────────────────────────────

    def _query(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        """Execute a GraphQL query."""
        payload = {"query": query}
        if variables:
            payload["variables"] = variables

        body = json.dumps(payload).encode()
        headers = {
            "Authorization": self._token,
            "Content-Type": "application/json",
            "API-Version": "2024-10",
        }

        req = urllib.request.Request(MONDAY_API_URL, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, context=self._ssl_ctx, timeout=30) as resp:
                result = json.loads(resp.read().decode())
                if "errors" in result:
                    raise MondayAPIError(f"GraphQL errors: {result['errors']}")
                return result.get("data", {})
        except urllib.error.HTTPError as e:
            error_body = e.read().decode() if e.fp else ""
            raise MondayAPIError(f"Monday API error: {e.code} {error_body}") from e

    def _mutate(self, mutation: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        """Execute a GraphQL mutation. Alias for _query (same transport)."""
        return self._query(mutation, variables)

    # ── PipelineAdapter Interface ───────────────────────────────────────

    def get_board_schema(self, board_id: str) -> dict[str, Any]:
        """Get board columns and groups."""
        data = self._query(f"""
            query {{
                boards(ids: [{board_id}]) {{
                    name
                    columns {{ id title type settings_str }}
                    groups {{ id title color }}
                }}
            }}
        """)
        boards = data.get("boards", [])
        if not boards:
            raise MondayAPIError(f"Board {board_id} not found")
        board = boards[0]
        return {
            "name": board["name"],
            "columns": board.get("columns", []),
            "groups": board.get("groups", []),
        }

    def get_groups(self, board_id: str) -> list[dict[str, str]]:
        """Get board groups."""
        data = self._query(f"""
            query {{
                boards(ids: [{board_id}]) {{
                    groups {{ id title }}
                }}
            }}
        """)
        boards = data.get("boards", [])
        return boards[0].get("groups", []) if boards else []

    def get_item(self, item_id: str) -> PipelineItem:
        """Fetch a single item with column values and subitems.

        NOTE: board_relation and mirror columns return EMPTY without typed fragments.
        Always use: ... on BoardRelationValue { linked_item_ids display_value }
        and ... on MirrorValue { display_value }
        """
        data = self._query(f"""
            query {{
                items(ids: [{item_id}]) {{
                    id name
                    group {{ id title }}
                    created_at updated_at
                    column_values {{
                        id title type text value
                        ... on BoardRelationValue {{ linked_item_ids display_value }}
                        ... on MirrorValue {{ display_value }}
                    }}
                    subitems {{
                        id name
                        column_values {{
                            id title type text value
                        }}
                    }}
                }}
            }}
        """)
        items = data.get("items", [])
        if not items:
            raise MondayAPIError(f"Item {item_id} not found")
        return self._normalize_item(items[0])

    def get_items(self, board_id: str, **filters: Any) -> list[PipelineItem]:
        """Get items from a board."""
        limit = filters.get("limit", 100)
        group = filters.get("group")

        if group:
            query = f"""
                query {{
                    boards(ids: [{board_id}]) {{
                        groups(ids: ["{group}"]) {{
                            items_page(limit: {limit}) {{
                                items {{
                                    id name
                                    group {{ id title }}
                                    created_at updated_at
                                    column_values {{
                                        id title type text value
                                        ... on BoardRelationValue {{ linked_item_ids display_value }}
                                        ... on MirrorValue {{ display_value }}
                                    }}
                                    subitems {{
                                        id name
                                        column_values {{ id title type text value }}
                                    }}
                                }}
                            }}
                        }}
                    }}
                }}
            """
            data = self._query(query)
            boards = data.get("boards", [])
            if not boards or not boards[0].get("groups"):
                return []
            items_raw = boards[0]["groups"][0].get("items_page", {}).get("items", [])
        else:
            query = f"""
                query {{
                    boards(ids: [{board_id}]) {{
                        items_page(limit: {limit}) {{
                            items {{
                                id name
                                group {{ id title }}
                                created_at updated_at
                                column_values {{
                                    id title type text value
                                    ... on BoardRelationValue {{ linked_item_ids display_value }}
                                    ... on MirrorValue {{ display_value }}
                                }}
                                subitems {{
                                    id name
                                    column_values {{ id title type text value }}
                                }}
                            }}
                        }}
                    }}
                }}
            """
            data = self._query(query)
            boards = data.get("boards", [])
            if not boards:
                return []
            items_raw = boards[0].get("items_page", {}).get("items", [])

        return [self._normalize_item(item) for item in items_raw]

    def create_item(self, board_id: str, data: PipelineItemCreate) -> str:
        """Create a new item on a board."""
        col_values = json.dumps(json.dumps(data.column_values)) if data.column_values else '"{}"'

        mutation = f"""
            mutation {{
                create_item(
                    board_id: {board_id}
                    {"group_id: \"" + data.group + "\"" if data.group else ""}
                    item_name: {json.dumps(data.name)}
                    column_values: {col_values}
                ) {{
                    id
                }}
            }}
        """
        result = self._mutate(mutation)
        item_id = result.get("create_item", {}).get("id", "")

        # Apply template if specified
        if data.template_id and item_id:
            self.apply_template(item_id, data.template_id)

        return str(item_id)

    def update_item(self, item_id: str, column_values: dict[str, Any]) -> None:
        """Update column values on an item."""
        # Need board_id for the mutation — get it from the item
        data = self._query(f"""
            query {{ items(ids: [{item_id}]) {{ board {{ id }} }} }}
        """)
        items = data.get("items", [])
        if not items:
            raise MondayAPIError(f"Item {item_id} not found")
        board_id = items[0]["board"]["id"]

        col_json = json.dumps(json.dumps(column_values))
        self._mutate(f"""
            mutation {{
                change_multiple_column_values(
                    board_id: {board_id}
                    item_id: {item_id}
                    column_values: {col_json}
                ) {{
                    id
                }}
            }}
        """)

    def move_item(self, item_id: str, group_id: str) -> None:
        """Move an item to a different group."""
        self._mutate(f"""
            mutation {{
                move_item_to_group(item_id: {item_id}, group_id: "{group_id}") {{
                    id
                }}
            }}
        """)

    def archive_item(self, item_id: str) -> None:
        """Archive an item."""
        self._mutate(f"""
            mutation {{
                archive_item(item_id: {item_id}) {{
                    id
                }}
            }}
        """)

    def get_subitems(self, item_id: str) -> list[PipelineSubitem]:
        """Get all subitems for an item."""
        data = self._query(f"""
            query {{
                items(ids: [{item_id}]) {{
                    subitems {{
                        id name
                        column_values {{
                            id title type text value
                        }}
                    }}
                }}
            }}
        """)
        items = data.get("items", [])
        if not items:
            return []
        return [self._normalize_subitem(si) for si in items[0].get("subitems", [])]

    def create_subitem(self, item_id: str, name: str, **kwargs: Any) -> str:
        """Create a subitem under an item."""
        col_values = json.dumps(json.dumps(kwargs)) if kwargs else '"{}"'
        result = self._mutate(f"""
            mutation {{
                create_subitem(
                    parent_item_id: {item_id}
                    item_name: {json.dumps(name)}
                    column_values: {col_values}
                ) {{
                    id
                }}
            }}
        """)
        return str(result.get("create_subitem", {}).get("id", ""))

    def update_subitem(self, subitem_id: str, column_values: dict[str, Any]) -> None:
        """Update a subitem's column values."""
        # Subitems board ID is needed
        data = self._query(f"""
            query {{ items(ids: [{subitem_id}]) {{ board {{ id }} }} }}
        """)
        items = data.get("items", [])
        if not items:
            raise MondayAPIError(f"Subitem {subitem_id} not found")
        board_id = items[0]["board"]["id"]

        col_json = json.dumps(json.dumps(column_values))
        self._mutate(f"""
            mutation {{
                change_multiple_column_values(
                    board_id: {board_id}
                    item_id: {subitem_id}
                    column_values: {col_json}
                ) {{
                    id
                }}
            }}
        """)

    def apply_template(self, item_id: str, template_id: str) -> list[str]:
        """Apply a template's subitems to an item.

        Monday.com templates are items with subitems. This copies the template's
        subitems as new subitems under the target item.
        """
        # Get template subitems
        data = self._query(f"""
            query {{
                items(ids: [{template_id}]) {{
                    subitems {{
                        name
                        column_values {{ id type text value }}
                    }}
                }}
            }}
        """)
        items = data.get("items", [])
        if not items:
            raise MondayAPIError(f"Template {template_id} not found")

        created_ids = []
        for sub in items[0].get("subitems", []):
            # Reconstruct column values, skipping empty ones
            col_vals = {}
            for cv in sub.get("column_values", []):
                if cv.get("value") and cv["value"] != "null":
                    col_vals[cv["id"]] = json.loads(cv["value"])

            sid = self.create_subitem(item_id, sub["name"], **col_vals)
            if sid:
                created_ids.append(sid)

        return created_ids

    def search(self, board_id: str, query: str) -> list[PipelineItem]:
        """Search items by name."""
        data = self._query(f"""
            query {{
                boards(ids: [{board_id}]) {{
                    items_page(limit: 20, query_params: {{rules: [{{
                        column_id: "name",
                        compare_value: [{json.dumps(query)}]
                    }}]}}) {{
                        items {{
                            id name
                            group {{ id title }}
                            column_values {{ id title type text value }}
                        }}
                    }}
                }}
            }}
        """)
        boards = data.get("boards", [])
        if not boards:
            return []
        items_raw = boards[0].get("items_page", {}).get("items", [])
        return [self._normalize_item(item) for item in items_raw]

    def ping(self) -> bool:
        """Test the Monday.com connection."""
        try:
            self._query("query { me { id name } }")
            return True
        except Exception:
            return False

    # ── Monday-Specific Methods (beyond PipelineAdapter interface) ──────

    def create_deal(
        self,
        name: str,
        deal_type: str = "buyer",
        group: str = "",
        column_values: dict[str, Any] | None = None,
        apply_template: bool = True,
    ) -> str:
        """Create a deal with optional template application.

        Args:
            name: Deal name (typically the property address).
            deal_type: buyer, seller, or rental.
            group: Board group ID. Defaults to first group.
            column_values: Initial column values.
            apply_template: Whether to apply the deal type's task template.

        Returns:
            The new item ID.
        """
        board_id = self._boards.get("deals", "")
        if not board_id:
            raise MondayAPIError("No 'deals' board configured")

        template_id = self._templates.get(deal_type, "") if apply_template else ""

        item_id = self.create_item(board_id, PipelineItemCreate(
            name=name,
            group=group,
            template_id=template_id,
            column_values=column_values or {},
        ))

        return item_id

    def accept_offer(self, offer_item_id: str, deal_board_id: str = "") -> str:
        """Accept an offer: move from Offer Intake to Active Transactions.

        Returns:
            The new deal item ID.
        """
        board_id = deal_board_id or self._boards.get("deals", "")
        offer = self.get_item(offer_item_id)

        # Create deal from offer data
        deal_id = self.create_item(board_id, PipelineItemCreate(
            name=offer.name,
            column_values=offer.column_values,
        ))

        # Archive the offer
        self.archive_item(offer_item_id)

        return deal_id

    def populate_subitem_dates(
        self,
        item_id: str,
        deal_type: str,
        dates: dict[str, str],
        date_column_id: str = "date",
    ) -> int:
        """Compute and set dates on subitems based on deal type offsets.

        Args:
            item_id: The deal item.
            deal_type: buyer, seller, or rental.
            dates: Dict of date keys (e.g., contract_date, closing_date) to ISO date strings.
            date_column_id: Column ID for the date field on subitems.

        Returns:
            Number of subitems updated.
        """
        offset_map = {
            "buyer": BUYER_DATE_OFFSETS,
            "seller": SELLER_DATE_OFFSETS,
            "rental": RENTAL_DATE_OFFSETS,
        }.get(deal_type, {})

        if not offset_map:
            return 0

        subitems = self.get_subitems(item_id)
        updated = 0

        for sub in subitems:
            offset = offset_map.get(sub.name)
            if not offset:
                continue

            source_key, days = offset
            source_date_str = dates.get(source_key)
            if not source_date_str:
                continue

            source_date = date.fromisoformat(source_date_str)
            if days >= 0:
                target_date = add_business_days(source_date, days)
            else:
                target_date = source_date + timedelta(days=days)

            self.update_subitem(sub.id, {date_column_id: {"date": target_date.isoformat()}})
            updated += 1

        return updated

    def assign_subitem_owners(
        self,
        item_id: str,
        deal_type: str,
        owner_column_id: str = "person",
    ) -> int:
        """Assign subitems to the appropriate team member based on deal type.

        Uses the configured users map to determine who owns which tasks.

        Returns:
            Number of subitems updated.
        """
        primary_user = self._users.get("primary", "")
        if not primary_user:
            return 0

        subitems = self.get_subitems(item_id)
        updated = 0

        for sub in subitems:
            self.update_subitem(sub.id, {
                owner_column_id: {"personsAndTeams": [{"id": int(primary_user), "kind": "person"}]}
            })
            updated += 1

        return updated

    def find_or_create_client(
        self,
        name: str,
        email: str = "",
        phone: str = "",
    ) -> str:
        """Find an existing client by name/email/phone, or create a new one.

        Uses fuzzy name matching with nickname expansion to avoid duplicates.

        Returns:
            Client item ID.
        """
        clients_board = self._boards.get("clients", "")
        if not clients_board:
            raise MondayAPIError("No 'clients' board configured")

        # Search by email first (most reliable)
        if email:
            results = self.search(clients_board, email)
            if results:
                return results[0].id

        # Search by phone
        if phone:
            normalized = normalize_phone(phone)
            results = self.search(clients_board, normalized)
            if results:
                return results[0].id

        # Search by name with fuzzy matching
        if name:
            results = self.search(clients_board, name)
            for r in results:
                if fuzzy_name_match(r.name, name):
                    return r.id

        # Not found — create
        return self.create_item(clients_board, PipelineItemCreate(
            name=name,
            column_values={
                **({"email": {"email": email, "text": email}} if email else {}),
                **({"phone": {"phone": phone}} if phone else {}),
            },
        ))

    def get_deal_progress(self, item_id: str) -> dict[str, Any]:
        """Calculate deal completion percentage from subitem statuses.

        Returns:
            Dict with 'total', 'completed', 'percentage', and 'overdue' keys.
        """
        subitems = self.get_subitems(item_id)
        total = len(subitems)
        completed = sum(1 for s in subitems if s.status.lower() in ("done", "completed"))
        overdue = 0

        today = date.today().isoformat()
        for sub in subitems:
            if sub.due_date and sub.due_date < today and sub.status.lower() not in ("done", "completed", "skipped"):
                overdue += 1

        return {
            "total": total,
            "completed": completed,
            "percentage": round((completed / total * 100) if total > 0 else 0, 1),
            "overdue": overdue,
        }

    # ── Normalization ───────────────────────────────────────────────────

    def _normalize_item(self, raw: dict[str, Any]) -> PipelineItem:
        """Normalize a Monday.com item response."""
        col_values = {}
        for cv in raw.get("column_values", []):
            col_values[cv["id"]] = cv.get("text", "")

        subitems = [
            self._normalize_subitem(si) for si in raw.get("subitems", [])
        ]

        group = raw.get("group", {})

        return PipelineItem(
            id=str(raw["id"]),
            name=raw.get("name", ""),
            group=group.get("title", group.get("id", "")),
            column_values=col_values,
            subitems=subitems,
            created_at=raw.get("created_at", ""),
            updated_at=raw.get("updated_at", ""),
            raw=raw,
        )

    def _normalize_subitem(self, raw: dict[str, Any]) -> PipelineSubitem:
        """Normalize a Monday.com subitem response."""
        col_values = {}
        status = ""
        due_date = ""
        assigned_to = ""

        for cv in raw.get("column_values", []):
            col_values[cv["id"]] = cv.get("text", "")
            if cv.get("type") == "status" or cv.get("id") == "status":
                status = cv.get("text", "")
            if cv.get("type") == "date" or cv.get("id") == "date":
                due_date = cv.get("text", "")
            if cv.get("type") == "people" or cv.get("id") == "person":
                assigned_to = cv.get("text", "")

        return PipelineSubitem(
            id=str(raw["id"]),
            name=raw.get("name", ""),
            status=status,
            due_date=due_date,
            assigned_to=assigned_to,
            column_values=col_values,
            raw=raw,
        )


class MondayAPIError(Exception):
    """Raised when a Monday.com API call fails."""
    pass
