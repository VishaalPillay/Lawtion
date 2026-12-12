"""Client messages from confirmed fields only.

Template (ta/hi/en) -> translation (if key) -> English gloss -> fact validator.
The API layer calls `facts_from_draft(...)` then `await draft_client_message(...)`.
"""

from lawtion.messaging.fees import FeeReminderFacts, draft_fee_reminder, format_rupees
from lawtion.messaging.render import (
    ClientMessageDraft,
    MessageFacts,
    draft_client_message,
    facts_from_draft,
    format_hearing_date,
    validate_message,
)

__all__ = [
    "ClientMessageDraft",
    "FeeReminderFacts",
    "MessageFacts",
    "draft_client_message",
    "draft_fee_reminder",
    "facts_from_draft",
    "format_hearing_date",
    "format_rupees",
    "validate_message",
]
