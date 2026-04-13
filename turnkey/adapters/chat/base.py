"""Base chat adapter interface.

The chat adapter is how agents communicate with humans and each other.
It handles message routing, channel management, embeds, and file attachments.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ChatMessage:
    """Normalized chat message."""
    id: str
    channel_id: str
    author_id: str
    author_name: str
    content: str
    timestamp: str
    attachments: list[dict[str, str]] = field(default_factory=list)
    embeds: list[dict[str, Any]] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class Embed:
    """Rich embed for chat messages."""
    title: str = ""
    description: str = ""
    color: int = 0x2F3136
    fields: list[dict[str, str]] = field(default_factory=list)
    footer: str = ""
    timestamp: str = ""


class ChatAdapter(ABC):
    """Abstract base class for chat platform integrations."""

    # -- Messaging --

    @abstractmethod
    async def send_message(self, channel_id: str, content: str) -> str:
        """Send a text message to a channel.

        Returns:
            The sent message's ID.
        """
        ...

    @abstractmethod
    async def send_embed(self, channel_id: str, embed: Embed) -> str:
        """Send a rich embed to a channel.

        Returns:
            The sent message's ID.
        """
        ...

    @abstractmethod
    async def send_file(self, channel_id: str, file_path: str, content: str = "") -> str:
        """Send a file attachment with optional text.

        Returns:
            The sent message's ID.
        """
        ...

    # -- Channels --

    @abstractmethod
    async def create_channel(self, name: str, category_id: str = "", topic: str = "") -> str:
        """Create a new text channel (e.g., for a deal).

        Returns:
            The new channel's ID.
        """
        ...

    @abstractmethod
    async def archive_channel(self, channel_id: str) -> None:
        """Archive a channel (hide it, don't delete)."""
        ...

    @abstractmethod
    async def get_channels(self) -> list[dict[str, str]]:
        """List available channels.

        Returns:
            List of dicts with 'id', 'name', and 'category' keys.
        """
        ...

    # -- Message History --

    @abstractmethod
    async def get_messages(self, channel_id: str, limit: int = 50) -> list[ChatMessage]:
        """Get recent messages from a channel."""
        ...

    # -- Reactions / Presence --

    async def add_reaction(self, channel_id: str, message_id: str, emoji: str) -> None:
        """Add a reaction to a message. Optional — not all platforms support this."""
        pass

    # -- Lifecycle --

    @abstractmethod
    async def start(self) -> None:
        """Start the chat connection (connect to gateway, authenticate)."""
        ...

    @abstractmethod
    async def stop(self) -> None:
        """Gracefully disconnect."""
        ...

    @abstractmethod
    def on_message(self, callback: Any) -> None:
        """Register a callback for incoming messages.

        The callback receives a ChatMessage and should return a response string
        or None to ignore.
        """
        ...
