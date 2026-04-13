"""Base calendar adapter interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class CalendarEvent:
    """Normalized calendar event."""
    id: str
    title: str
    start: str                 # ISO 8601 datetime
    end: str                   # ISO 8601 datetime
    location: str = ""
    description: str = ""
    attendees: list[str] = field(default_factory=list)
    all_day: bool = False
    status: str = ""           # confirmed, tentative, cancelled
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class EventCreate:
    """Data for creating a calendar event."""
    title: str
    start: str
    end: str
    location: str = ""
    description: str = ""
    attendees: list[str] = field(default_factory=list)
    reminders: list[dict[str, Any]] = field(default_factory=list)


class CalendarAdapter(ABC):
    """Abstract base class for calendar integrations."""

    @abstractmethod
    def get_events(self, start: str, end: str, calendar_id: str = "primary") -> list[CalendarEvent]:
        """Get events in a date range.

        Args:
            start: ISO 8601 start datetime.
            end: ISO 8601 end datetime.
            calendar_id: Calendar to query (default: primary).
        """
        ...

    @abstractmethod
    def create_event(self, event: EventCreate, calendar_id: str = "primary") -> str:
        """Create a calendar event.

        Returns:
            The new event's ID.
        """
        ...

    @abstractmethod
    def update_event(self, event_id: str, updates: dict[str, Any], calendar_id: str = "primary") -> None:
        """Update fields on an existing event."""
        ...

    @abstractmethod
    def delete_event(self, event_id: str, calendar_id: str = "primary") -> None:
        """Delete a calendar event."""
        ...

    @abstractmethod
    def get_availability(self, start: str, end: str, calendar_id: str = "primary") -> list[dict[str, str]]:
        """Get free/busy slots in a date range.

        Returns:
            List of free slots with 'start' and 'end' keys.
        """
        ...

    @abstractmethod
    def ping(self) -> bool:
        """Test the calendar connection."""
        ...
