"""Base email adapter interface.

IMPORTANT SAFETY DESIGN: The default email adapter is DRAFT-ONLY. The create_draft()
method is the primary interface. There is no send() method in the base class.

If you need auto-send capability, implement it in your adapter and gate it behind
an explicit config flag. But think twice — in real estate, a badly worded auto-sent
email to a client can kill a deal. Draft-then-review is the safe default.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class EmailMessage:
    """Normalized email message."""
    id: str
    thread_id: str = ""
    subject: str = ""
    sender: str = ""
    recipients: list[str] = field(default_factory=list)
    cc: list[str] = field(default_factory=list)
    body_text: str = ""
    body_html: str = ""
    date: str = ""
    labels: list[str] = field(default_factory=list)
    attachments: list[dict[str, str]] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class EmailDraft:
    """Data for creating an email draft."""
    to: list[str]
    subject: str
    body_html: str
    body_text: str = ""
    cc: list[str] = field(default_factory=list)
    bcc: list[str] = field(default_factory=list)
    reply_to_message_id: str = ""
    signature: str = ""
    attachments: list[dict[str, Any]] = field(default_factory=list)


class EmailAdapter(ABC):
    """Abstract base class for email integrations.

    Draft-only by design. No send() method. See module docstring for rationale.
    """

    # -- Read --

    @abstractmethod
    def search_messages(self, query: str, max_results: int = 50) -> list[EmailMessage]:
        """Search emails by query string.

        Args:
            query: Provider-specific search syntax (e.g., Gmail search operators).
            max_results: Maximum messages to return.
        """
        ...

    @abstractmethod
    def get_message(self, message_id: str) -> EmailMessage:
        """Fetch a single email by ID."""
        ...

    @abstractmethod
    def get_thread(self, thread_id: str) -> list[EmailMessage]:
        """Get all messages in an email thread, ordered chronologically."""
        ...

    # -- Draft (safe default) --

    @abstractmethod
    def create_draft(self, draft: EmailDraft) -> str:
        """Create an email draft. Does NOT send.

        Returns:
            The draft's ID.
        """
        ...

    @abstractmethod
    def get_drafts(self, max_results: int = 20) -> list[dict[str, Any]]:
        """List existing drafts.

        Returns:
            List of draft summaries with at least 'id' and 'subject'.
        """
        ...

    @abstractmethod
    def delete_draft(self, draft_id: str) -> None:
        """Delete a draft."""
        ...

    # -- Labels / Folders --

    @abstractmethod
    def get_labels(self) -> list[dict[str, str]]:
        """Get available email labels/folders.

        Returns:
            List of dicts with 'id' and 'name' keys.
        """
        ...

    # -- Connection --

    @abstractmethod
    def ping(self) -> bool:
        """Test the email connection."""
        ...
