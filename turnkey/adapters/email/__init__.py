"""Email adapters — draft-only by default for safety."""

from turnkey.adapters.email.base import EmailAdapter, EmailMessage, EmailDraft

__all__ = ["EmailAdapter", "EmailMessage", "EmailDraft"]
