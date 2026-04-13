"""Base CRM adapter interface.

All CRM integrations (Lofty, Follow Up Boss, KVCore, Sierra, etc.) implement
this interface. The rest of Turnkey talks to leads, stages, and tasks through
these methods — never directly to a CRM API.

To build your own adapter:
    1. Subclass CRMAdapter
    2. Implement all abstract methods
    3. Register it in your turnkey.yaml under adapters.crm.provider
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Lead:
    """Normalized lead record returned by all CRM adapters."""
    id: str
    name: str
    email: str | None = None
    phone: str | None = None
    stage: str = ""
    source: str = ""
    lead_type: str = ""        # buyer, seller, renter, investor
    assigned_to: str = ""
    tags: list[str] = field(default_factory=list)
    last_activity: str = ""
    created_at: str = ""
    raw: dict[str, Any] = field(default_factory=dict)  # Original CRM response


@dataclass
class LeadCreate:
    """Data required to create a new lead."""
    first_name: str
    last_name: str
    email: str | None = None
    phone: str | None = None
    lead_type: str = "buyer"
    source: str = ""
    stage: str = ""
    tags: list[str] = field(default_factory=list)
    notes: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class CRMAdapter(ABC):
    """Abstract base class for CRM integrations.

    Every method that talks to the CRM is defined here. Adapters must implement
    all abstract methods. Optional methods (like bulk operations) have default
    implementations that fall back to single-record calls.
    """

    # -- Lead CRUD --

    @abstractmethod
    def get_lead(self, lead_id: str) -> Lead:
        """Fetch a single lead by ID.

        Raises:
            KeyError: If the lead does not exist.
        """
        ...

    @abstractmethod
    def search_leads(self, query: str, **filters: Any) -> list[Lead]:
        """Search leads by name, email, phone, or address.

        Args:
            query: Free-text search string.
            **filters: Provider-specific filters (e.g., stage, lead_type, source).

        Returns:
            List of matching leads, ordered by relevance.
        """
        ...

    @abstractmethod
    def create_lead(self, data: LeadCreate) -> str:
        """Create a new lead in the CRM.

        Returns:
            The new lead's ID.
        """
        ...

    @abstractmethod
    def update_lead(self, lead_id: str, updates: dict[str, Any]) -> None:
        """Update fields on an existing lead.

        Args:
            lead_id: The lead to update.
            updates: Dictionary of field names to new values. Field names should
                     match the Lead dataclass fields where possible.
        """
        ...

    # -- Pipeline Stages --

    @abstractmethod
    def get_stages(self) -> list[dict[str, Any]]:
        """Return the CRM's pipeline stages.

        Returns:
            List of dicts with at least 'id' and 'name' keys.
        """
        ...

    @abstractmethod
    def set_stage(self, lead_id: str, stage: str) -> None:
        """Move a lead to a pipeline stage.

        Args:
            lead_id: The lead to move.
            stage: Stage name (adapter handles name-to-ID resolution).
        """
        ...

    # -- Notes --

    @abstractmethod
    def add_note(self, lead_id: str, content: str) -> None:
        """Attach a text note to a lead."""
        ...

    @abstractmethod
    def get_notes(self, lead_id: str) -> list[dict[str, Any]]:
        """Get all notes for a lead.

        Returns:
            List of note dicts with at least 'content' and 'created_at' keys.
        """
        ...

    # -- Tags --

    @abstractmethod
    def add_tag(self, lead_id: str, tag: str) -> None:
        """Add a tag to a lead."""
        ...

    @abstractmethod
    def remove_tag(self, lead_id: str, tag: str) -> None:
        """Remove a tag from a lead."""
        ...

    # -- Tasks --

    @abstractmethod
    def get_tasks(self, lead_id: str) -> list[dict[str, Any]]:
        """Get tasks/appointments for a lead.

        Returns:
            List of task dicts with at least 'id', 'title', 'due_date', 'status'.
        """
        ...

    @abstractmethod
    def create_task(self, lead_id: str, title: str, due_date: str | None = None, **kwargs: Any) -> str:
        """Create a task for a lead.

        Returns:
            The new task's ID.
        """
        ...

    @abstractmethod
    def complete_task(self, task_id: str) -> None:
        """Mark a CRM task as complete."""
        ...

    # -- Activity Logging --

    @abstractmethod
    def log_activity(self, lead_id: str, activity_type: str, description: str) -> None:
        """Log an activity (call, email, meeting, etc.) against a lead.

        Args:
            lead_id: The lead to log activity for.
            activity_type: One of: call, email, text, meeting, note.
            description: Free-text description of the activity.
        """
        ...

    # -- Bulk Operations (optional overrides) --

    def get_leads_by_stage(self, stage: str, limit: int = 100) -> list[Lead]:
        """Get all leads in a specific pipeline stage.

        Default implementation uses search_leads. Override for efficiency.
        """
        return self.search_leads("", stage=stage)[:limit]

    def get_hot_leads(self, limit: int = 50) -> list[Lead]:
        """Get leads marked as hot/high-priority.

        Default implementation searches for 'hot' stage. Override for your CRM's
        hot lead definition.
        """
        return self.get_leads_by_stage("hot", limit=limit)

    # -- Connection --

    @abstractmethod
    def ping(self) -> bool:
        """Test the CRM connection.

        Returns:
            True if the connection is healthy.
        """
        ...
