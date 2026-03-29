from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.urlhelpers import public_asset_url
from app.models.conversation import Conversation
from app.models.listing import Listing, ListingStatus
from app.models.user import User
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.listing_repository import ListingRepository
from app.repositories.message_repository import MessageRepository
from app.repositories.user_block_repository import UserBlockRepository
from app.repositories.user_repository import UserRepository

_CHAT_ALLOWED_STATUSES = frozenset({ListingStatus.ACTIVE, ListingStatus.SOLD})


class ConversationService:
    def __init__(self, db: Session):
        self.db = db
        self.conversations = ConversationRepository(db)
        self.messages = MessageRepository(db)
        self.users = UserRepository(db)
        self.listings = ListingRepository(db)
        self.blocks = UserBlockRepository(db)

    @staticmethod
    def attach_peer(conversation: Conversation, *, actor: User) -> None:
        if conversation.participant_a_id == actor.id:
            setattr(conversation, "peer", conversation.participant_b)
        else:
            setattr(conversation, "peer", conversation.participant_a)

    def _ensure_chat_not_blocked(self, *, actor_id: int, other_user_id: int) -> None:
        if self.blocks.pair_is_blocked(user_a_id=actor_id, user_b_id=other_user_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Messaging is not available with this user",
            )

    def _validate_listing_for_chat(self, *, listing: Listing, actor_id: int, other_user_id: int) -> None:
        if listing.deleted_at is not None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")
        if listing.status not in _CHAT_ALLOWED_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Messaging is not available for this listing in its current state",
            )
        if listing.owner_id not in (actor_id, other_user_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The listing seller must be a participant in this conversation",
            )

    def create_or_get_conversation(
        self,
        *,
        actor: User,
        participant_id: int,
        listing_id: int | None = None,
    ) -> Conversation:
        if participant_id == actor.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot message yourself")

        other = self.users.get_by_id(participant_id)
        if not other:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        self._ensure_chat_not_blocked(actor_id=actor.id, other_user_id=participant_id)

        if listing_id is not None:
            listing = self.listings.get_by_id(listing_id)
            if not listing:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")
            self._validate_listing_for_chat(listing=listing, actor_id=actor.id, other_user_id=participant_id)

        existing = self.conversations.get_between_users(
            user_a_id=actor.id,
            user_b_id=participant_id,
            listing_id=listing_id,
        )
        if existing:
            return existing

        convo = Conversation(
            participant_a_id=actor.id,
            participant_b_id=participant_id,
            listing_id=listing_id,
        )
        self.conversations.create(convo)
        self.db.commit()
        return convo

    def create_from_listing(self, *, actor: User, listing_id: int) -> Conversation:
        """Buyer taps «Написать» on a listing: one thread per (listing, buyer) with the owner."""
        listing = self.listings.get_by_id(listing_id)
        if not listing or listing.deleted_at is not None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")
        if actor.id == listing.owner_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Listing owners open chats from the inbox or buyer threads, not via this shortcut",
            )
        self._validate_listing_for_chat(
            listing=listing,
            actor_id=actor.id,
            other_user_id=listing.owner_id,
        )
        self._ensure_chat_not_blocked(actor_id=actor.id, other_user_id=listing.owner_id)
        return self.create_or_get_conversation(
            actor=actor,
            participant_id=listing.owner_id,
            listing_id=listing_id,
        )

    def get_for_listing_buyer(self, *, actor: User, listing_id: int) -> Conversation:
        """Return existing buyer↔owner thread for this listing, or 404 (then client may POST from-listing)."""
        listing = self.listings.get_by_id(listing_id)
        if not listing or listing.deleted_at is not None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")
        if actor.id == listing.owner_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Sellers should list conversations and filter by listing_id in the response",
            )
        existing = self.conversations.get_between_users(
            user_a_id=actor.id,
            user_b_id=listing.owner_id,
            listing_id=listing_id,
        )
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No conversation for this listing yet")
        self._ensure_chat_not_blocked(actor_id=actor.id, other_user_id=listing.owner_id)
        return existing

    def delete_conversation(self, *, actor: User, conversation_id: int) -> None:
        convo = self.conversations.get_by_id(conversation_id)
        if not convo:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
        if actor.id not in (convo.participant_a_id, convo.participant_b_id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed")
        self.conversations.delete(convo)
        self.db.commit()

    def list_conversations(
        self,
        *,
        actor: User,
        page: int = 1,
        page_size: int = 20,
        with_participants: bool = True,
    ) -> tuple[list[Conversation], int]:
        items, total = self.conversations.list(
            page=page,
            page_size=page_size,
            user_id=actor.id,
            with_participants=with_participants,
            hide_blocked_peers_for_user_id=actor.id,
        )
        conversation_ids = [conversation.id for conversation in items]
        last_messages = self.messages.get_last_message_by_conversation_ids(conversation_ids=conversation_ids)
        unread_pairs = self.messages.unread_summary_by_conversation(actor_id=actor.id)
        unread_map = {conversation_id: unread for conversation_id, unread in unread_pairs}

        for conversation in items:
            self.attach_peer(conversation, actor=actor)

            last_message = last_messages.get(conversation.id)
            if last_message is not None:
                setattr(conversation, "last_message_text", last_message.text_body)
                setattr(conversation, "last_message_at", last_message.sent_at)
            else:
                setattr(conversation, "last_message_text", None)
                setattr(conversation, "last_message_at", None)
            setattr(conversation, "unread_count", unread_map.get(conversation.id, 0))

            listing = conversation.listing
            if listing is not None:
                setattr(conversation, "listing_title", listing.title)
                setattr(conversation, "listing_price", float(listing.price) if listing.price is not None else None)
                setattr(conversation, "listing_currency", listing.currency)
                raw_img = listing.images[0].url if listing.images else None
                setattr(conversation, "listing_image_url", public_asset_url(raw_img) if raw_img else None)
            else:
                setattr(conversation, "listing_title", None)
                setattr(conversation, "listing_price", None)
                setattr(conversation, "listing_currency", None)
                setattr(conversation, "listing_image_url", None)

        return items, total
