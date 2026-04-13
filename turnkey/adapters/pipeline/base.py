"""Base pipeline adapter interface.

Pipeline adapters manage deal/transaction boards — Monday.com, Notion, Asana, etc.
They handle items (deals), subitems (tasks), groups (stages), and templates.

The pipeline is where deal state lives. The intelligence layer reads from it,
scripts sync to it, and agents update it. Getting this adapter right is critical.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class PipelineItem:
    """Normalized deal/item from the pipeline."""
    id: str
    name: str
    group: str = ""            # Board group / stage column
    status: str = ""
    column_values: dict[str, Any] = field(default_factory=dict)
    subitems: list[PipelineSubitem] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class PipelineSubitem:
    """Normalized subitem/task from the pipeline."""
    id: str
    name: str
    status: str = ""
    due_date: str = ""
    assigned_to: str = ""
    column_values: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class PipelineItemCreate:
    """Data required to create a new pipeline item."""
    name: str
    group: str = ""
    template_id: str = ""      # Apply a task template on creation
    column_values: dict[str, Any] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)


class PipelineAdapter(ABC):
    """Abstract base class for pipeline/project management integrations."""

    # -- Board / Schema --

    @abstractmethod
    def get_board_schema(self, board_id: str) -> dict[str, Any]:
        """Get the board structure: columns, groups, settings.

        Returns:
            Dict with 'columns' (list), 'groups' (list), and 'settings' keys.
        """
        ...

    @abstractmethod
    def get_groups(self, board_id: str) -> list[dict[str, str]]:
        """Get board groups (used as deal stages).

        Returns:
            List of dicts with 'id' and 'title' keys.
        """
        ...

    # -- Item CRUD --

    @abstractmethod
    def get_item(self, item_id: str) -> PipelineItem:
        """Fetch a single item with all column values and subitems."""
        ...

    @abstractmethod
    def get_items(self, board_id: str, **filters: Any) -> list[PipelineItem]:
        """Get items from a board with optional filters.

        Args:
            board_id: The board to query.
            **filters: Provider-specific filters (group, status, column values).

        Returns:
            List of matching items.
        """
        ...

    @abstractmethod
    def create_item(self, board_id: str, data: PipelineItemCreate) -> str:
        """Create a new item on the board.

        If data.template_id is set, apply the template's subitems after creation.

        Returns:
            The new item's ID.
        """
        ...

    @abstractmethod
    def update_item(self, item_id: str, column_values: dict[str, Any]) -> None:
        """Update column values on an item."""
        ...

    @abstractmethod
    def move_item(self, item_id: str, group_id: str) -> None:
        """Move an item to a different group (stage)."""
        ...

    @abstractmethod
    def archive_item(self, item_id: str) -> None:
        """Archive (soft-delete) an item."""
        ...

    # -- Subitems (Tasks) --

    @abstractmethod
    def get_subitems(self, item_id: str) -> list[PipelineSubitem]:
        """Get all subitems for an item."""
        ...

    @abstractmethod
    def create_subitem(self, item_id: str, name: str, **kwargs: Any) -> str:
        """Create a subitem (task) under an item.

        Returns:
            The new subitem's ID.
        """
        ...

    @abstractmethod
    def update_subitem(self, subitem_id: str, column_values: dict[str, Any]) -> None:
        """Update column values on a subitem."""
        ...

    # -- Templates --

    def apply_template(self, item_id: str, template_id: str) -> list[str]:
        """Apply a task template to an item, creating subitems.

        Returns:
            List of created subitem IDs.
        """
        raise NotImplementedError("Templates not supported by this adapter")

    # -- Search --

    @abstractmethod
    def search(self, board_id: str, query: str) -> list[PipelineItem]:
        """Search items by name or column values."""
        ...

    # -- Connection --

    @abstractmethod
    def ping(self) -> bool:
        """Test the pipeline connection."""
        ...
