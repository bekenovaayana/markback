"""ORM message → API schemas with viewer context (``is_mine`` for chat bubble alignment)."""

from __future__ import annotations

from app.models.message import Message
from app.schemas.message import MessageWithSenderRead


def message_to_with_sender_read(message: Message, *, viewer_user_id: int) -> MessageWithSenderRead:
    read = MessageWithSenderRead.model_validate(message, from_attributes=True)
    return read.model_copy(update={"is_mine": message.sender_id == viewer_user_id})
