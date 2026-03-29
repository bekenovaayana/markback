from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.listing import Listing
from app.models.notification import Notification, NotificationType
from app.models.user import User
from app.repositories.notification_repository import NotificationRepository
from app.schemas.notification import NotificationListingSummary, NotificationRead
from app.schemas.user import UserPublicRead


class NotificationService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = NotificationRepository(db)

    # ------------------------------------------------------------------ #
    # Public factory helpers — called by other services                   #
    # ------------------------------------------------------------------ #

    def notify_new_message(
        self,
        *,
        recipient_id: int,
        sender_id: int,
        sender_name: str,
        conversation_id: int,
    ) -> Notification | None:
        recipient = self.db.get(User, recipient_id)
        if not recipient or not recipient.notify_new_message:
            return None
        n = self.repo.create_notification(
            user_id=recipient_id,
            notification_type=NotificationType.NEW_MESSAGE,
            title="New message",
            body=f"{sender_name} sent you a message",
            entity_type="conversation",
            entity_id=conversation_id,
            actor_id=sender_id,
        )
        self.db.flush()
        return n

    def notify_listing_favorited(
        self,
        *,
        owner_id: int,
        favoriter_id: int,
        listing_id: int,
        listing_title: str,
        favoriter_name: str,
    ) -> Notification | None:
        if owner_id == favoriter_id:
            return None
        owner = self.db.get(User, owner_id)
        if not owner or not owner.notify_listing_favorited:
            return None
        safe_title = listing_title.strip() if listing_title else "Listing"
        n = self.repo.create_notification(
            user_id=owner_id,
            notification_type=NotificationType.LISTING_FAVORITED,
            title="Listing favorited",
            body=f'{favoriter_name} added "{safe_title}" to favorites',
            entity_type="listing",
            entity_id=listing_id,
            actor_id=favoriter_id,
        )
        self.db.flush()
        return n

    def notify_contact_request(
        self,
        *,
        owner_id: int,
        requester_id: int,
        listing_id: int,
        listing_title: str,
        requester_name: str,
    ) -> Notification | None:
        if owner_id == requester_id:
            return None
        owner = self.db.get(User, owner_id)
        if not owner or not owner.notify_contact_request:
            return None
        safe_title = listing_title.strip() if listing_title else "Listing"
        n = self.repo.create_notification(
            user_id=owner_id,
            notification_type=NotificationType.CONTACT_REQUEST,
            title="Contact request",
            body=f'{requester_name} wants to contact you about "{safe_title}"',
            entity_type="listing",
            entity_id=listing_id,
            actor_id=requester_id,
        )
        self.db.flush()
        return n

    def notify_listing_approved(self, *, owner_id: int, listing_id: int, listing_title: str) -> Notification:
        n = self.repo.create_notification(
            user_id=owner_id,
            notification_type=NotificationType.LISTING_APPROVED,
            title="Listing approved",
            body=f'Your listing "{listing_title}" has been approved and is now public.',
            entity_type="listing",
            entity_id=listing_id,
        )
        self.db.flush()
        return n

    def notify_listing_rejected(
        self, *, owner_id: int, listing_id: int, listing_title: str, reason: str | None = None
    ) -> Notification:
        body = f'Your listing "{listing_title}" was rejected.'
        if reason:
            body += f" Reason: {reason}"
        n = self.repo.create_notification(
            user_id=owner_id,
            notification_type=NotificationType.LISTING_REJECTED,
            title="Listing rejected",
            body=body,
            entity_type="listing",
            entity_id=listing_id,
        )
        self.db.flush()
        return n

    def notify_payment_successful(self, *, user_id: int, payment_id: int, amount: str) -> Notification:
        n = self.repo.create_notification(
            user_id=user_id,
            notification_type=NotificationType.PAYMENT_SUCCESSFUL,
            title="Payment successful",
            body=f"Payment of {amount} was processed successfully.",
            entity_type="payment",
            entity_id=payment_id,
        )
        self.db.flush()
        return n

    def notify_promotion_activated(self, *, user_id: int, promotion_id: int, listing_title: str) -> Notification:
        n = self.repo.create_notification(
            user_id=user_id,
            notification_type=NotificationType.PROMOTION_ACTIVATED,
            title="Promotion activated",
            body=f'Your promotion for "{listing_title}" is now active.',
            entity_type="promotion",
            entity_id=promotion_id,
        )
        self.db.flush()
        return n

    def notify_promotion_expired(self, *, user_id: int, promotion_id: int, listing_title: str) -> Notification:
        n = self.repo.create_notification(
            user_id=user_id,
            notification_type=NotificationType.PROMOTION_EXPIRED,
            title="Promotion expired",
            body=f'Your promotion for "{listing_title}" has expired.',
            entity_type="promotion",
            entity_id=promotion_id,
        )
        self.db.flush()
        return n

    # ------------------------------------------------------------------ #
    # User-facing read operations                                         #
    # ------------------------------------------------------------------ #

    def list_notifications(
        self,
        *,
        actor: User,
        page: int = 1,
        page_size: int = 20,
        unread_only: bool = False,
    ) -> tuple[list[Notification], int]:
        return self.repo.list_for_user(
            user_id=actor.id, page=page, page_size=page_size, unread_only=unread_only
        )

    def notifications_to_read(self, notifications: list[Notification]) -> list[NotificationRead]:
        if not notifications:
            return []
        actor_ids = {n.actor_id for n in notifications if n.actor_id}
        listing_ids = {
            n.entity_id for n in notifications if n.entity_type == "listing" and n.entity_id is not None
        }
        actors: dict[int, UserPublicRead] = {}
        if actor_ids:
            for u in self.db.query(User).filter(User.id.in_(actor_ids)).all():
                actors[u.id] = UserPublicRead.model_validate(u, from_attributes=True)
        listings: dict[int, NotificationListingSummary] = {}
        if listing_ids:
            for li in self.db.query(Listing).filter(Listing.id.in_(listing_ids)).all():
                listings[li.id] = NotificationListingSummary(id=li.id, title=li.title)
        out: list[NotificationRead] = []
        for n in notifications:
            listing_summary = (
                listings.get(n.entity_id)
                if n.entity_type == "listing" and n.entity_id is not None
                else None
            )
            out.append(
                NotificationRead(
                    id=n.id,
                    user_id=n.user_id,
                    actor_id=n.actor_id,
                    notification_type=n.notification_type,
                    title=n.title,
                    body=n.body,
                    entity_type=n.entity_type,
                    entity_id=n.entity_id,
                    is_read=n.is_read,
                    read_at=n.read_at,
                    created_at=n.created_at,
                    updated_at=n.updated_at,
                    actor=actors.get(n.actor_id) if n.actor_id else None,
                    listing=listing_summary,
                )
            )
        return out

    def unread_count(self, *, actor: User) -> int:
        return self.repo.unread_count(user_id=actor.id)

    def mark_read(self, *, actor: User, notification_id: int) -> int:
        n = self.repo.get_by_id(notification_id, user_id=actor.id)
        if not n:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
        updated = self.repo.mark_read(notification_id=notification_id, user_id=actor.id)
        self.db.commit()
        return updated

    def mark_all_read(self, *, actor: User) -> int:
        updated = self.repo.mark_all_read(user_id=actor.id)
        self.db.commit()
        return updated
