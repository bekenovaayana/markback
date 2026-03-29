from __future__ import annotations

from datetime import datetime

from pydantic import AliasChoices, Field, computed_field

from app.schemas.common import BaseSchema, TimestampFields
from app.schemas.listing import ListingRead
from app.schemas.user import UserPublicRead


class ConversationCreate(BaseSchema):
    participant_id: int = Field(
        gt=0,
        validation_alias=AliasChoices("participant_id", "recipient_id", "other_user_id", "seller_id"),
        description="The other user id (seller). Aliases: seller_id, recipient_id, other_user_id.",
    )
    listing_id: int | None = Field(
        default=None,
        gt=0,
        validation_alias=AliasChoices("listing_id", "listingId"),
        description="Listing context (recommended for marketplace chat: one thread per listing + pair).",
    )


class ConversationFromListingCreate(BaseSchema):
    """Start or resume chat with the listing owner (buyer flow — same pattern as Lalafo)."""

    listing_id: int = Field(
        gt=0,
        validation_alias=AliasChoices("listing_id", "listingId"),
        description="Active or sold listing id; server sets the other participant to the owner.",
    )


class ConversationUpdate(BaseSchema):
    pass


class ConversationRead(BaseSchema, TimestampFields):
    id: int
    listing_id: int | None
    participant_a_id: int
    participant_b_id: int


class ConversationWithParticipantsRead(ConversationRead):
    participant_a: UserPublicRead
    participant_b: UserPublicRead
    peer: UserPublicRead = Field(description="The other participant (use for chat list title / avatar)")
    listing: ListingRead | None = None

    @computed_field
    @property
    def peer_user_id(self) -> int:
        """Explicit id of the other participant (same as ``peer.id``) for simple clients."""
        return self.peer.id
    last_message_text: str | None = None
    last_message_at: datetime | None = None
    unread_count: int = 0
    listing_title: str | None = None
    listing_price: float | None = None
    listing_currency: str | None = Field(default=None, description="Listing currency code for price display")
    listing_image_url: str | None = None


class UnreadByConversationRead(BaseSchema):
    conversation_id: int
    unread_count: int


class UnreadSummaryRead(BaseSchema):
    total_unread: int
    by_conversation: list[UnreadByConversationRead]

