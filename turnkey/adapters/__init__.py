"""Adapter layer — pluggable integrations for CRM, pipeline, email, calendar, and chat.

Every external service goes through an adapter interface. Swap providers by changing
one line in your config. Write your own adapter by implementing the base class.
"""

from turnkey.adapters.crm.base import CRMAdapter, Lead, LeadCreate
from turnkey.adapters.pipeline.base import PipelineAdapter, PipelineItem, PipelineItemCreate
from turnkey.adapters.email.base import EmailAdapter, EmailMessage, EmailDraft
from turnkey.adapters.calendar.base import CalendarAdapter, CalendarEvent
from turnkey.adapters.chat.base import ChatAdapter, ChatMessage

__all__ = [
    "CRMAdapter", "Lead", "LeadCreate",
    "PipelineAdapter", "PipelineItem", "PipelineItemCreate",
    "EmailAdapter", "EmailMessage", "EmailDraft",
    "CalendarAdapter", "CalendarEvent",
    "ChatAdapter", "ChatMessage",
]
