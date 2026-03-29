from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.conversation import Conversation
from app.models.user import User
from app.schemas.common import Page, PageMeta
from app.schemas.conversation import (
    ConversationCreate,
    ConversationFromListingCreate,
    ConversationWithParticipantsRead,
)
from app.schemas.message import MessageWithSenderRead
from app.services.conversation_service import ConversationService
from app.services.message_serializers import message_to_with_sender_read
from app.services.message_service import MessageService

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _load_conversation_for_response(db: Session, *, conversation_id: int, actor: User) -> Conversation:
    svc = ConversationService(db)
    convo = svc.conversations.get_by_id(conversation_id, with_participants=True)
    assert convo is not None
    svc.attach_peer(convo, actor=actor)
    return convo


@router.post("", response_model=ConversationWithParticipantsRead, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationWithParticipantsRead:
    convo = ConversationService(db).create_or_get_conversation(
        actor=current_user,
        participant_id=payload.participant_id,
        listing_id=payload.listing_id,
    )
    return _load_conversation_for_response(db, conversation_id=convo.id, actor=current_user)


@router.post(
    "/from-listing",
    response_model=ConversationWithParticipantsRead,
    status_code=status.HTTP_201_CREATED,
    summary="Open chat from a listing (buyer)",
    description=(
        "Creates or returns the conversation for **this listing** between the current user (buyer) and the "
        "listing owner. Matches classified apps (e.g. Lalafo): one thread per listing for that buyer."
    ),
)
def create_conversation_from_listing(
    payload: ConversationFromListingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationWithParticipantsRead:
    convo = ConversationService(db).create_from_listing(actor=current_user, listing_id=payload.listing_id)
    return _load_conversation_for_response(db, conversation_id=convo.id, actor=current_user)


@router.get(
    "/by-listing/{listing_id}",
    response_model=ConversationWithParticipantsRead,
    summary="Get existing buyer↔seller thread for a listing",
    description=(
        "**404** if no messages yet — then call **POST /conversations/from-listing**. "
        "Only for buyers; sellers use **GET /conversations** and filter by `listing_id`."
    ),
)
def get_conversation_by_listing(
    listing_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationWithParticipantsRead:
    raw = ConversationService(db).get_for_listing_buyer(actor=current_user, listing_id=listing_id)
    return _load_conversation_for_response(db, conversation_id=raw.id, actor=current_user)


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete chat for me (removes thread)",
    description=(
        "Deletes the conversation and all messages for **both** participants. "
        "Only members of the conversation may delete (otherwise **403**)."
    ),
    responses={403: {"description": "Not a participant"}, 404: {"description": "Conversation not found"}},
)
def delete_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    ConversationService(db).delete_conversation(actor=current_user, conversation_id=conversation_id)
    return None


@router.get("", response_model=Page[ConversationWithParticipantsRead])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> Page[ConversationWithParticipantsRead]:
    items, total = ConversationService(db).list_conversations(
        actor=current_user, page=page, page_size=page_size, with_participants=True
    )
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    return Page(
        items=items,
        meta=PageMeta(page=page, page_size=page_size, total_items=total, total_pages=total_pages),
    )


@router.get(
    "/{conversation_id}/messages",
    response_model=Page[MessageWithSenderRead],
    summary="List messages in a conversation",
    description=(
        "Same data as **GET /messages/{conversation_id}**. "
        "Use **order=desc** to load the latest page first (typical chat open)."
    ),
)
def list_conversation_messages(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    order: str = Query(
        "asc",
        description="**asc** = oldest first (default). **desc** = newest first (page 1 = latest messages).",
        pattern="^(asc|desc)$",
    ),
) -> Page[MessageWithSenderRead]:
    items, total = MessageService(db).list_messages(
        actor=current_user,
        conversation_id=conversation_id,
        page=page,
        page_size=page_size,
        with_sender=True,
        order=order,
    )
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    wrapped = [message_to_with_sender_read(m, viewer_user_id=current_user.id) for m in items]
    return Page(
        items=wrapped,
        meta=PageMeta(page=page, page_size=page_size, total_items=total, total_pages=total_pages),
    )
