from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.wallet import WalletRead, WalletTopUpBody
from app.services.wallet_service import WalletService

router = APIRouter(prefix="/wallet", tags=["wallet"])


@router.get(
    "",
    response_model=WalletRead,
    summary="My wallet balance",
)
@router.get(
    "/",
    response_model=WalletRead,
    summary="My wallet balance",
    include_in_schema=False,
)
def get_my_wallet(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WalletRead:
    """Always returns a wallet row: creates one (0 KGS) on first access; never 404 for missing wallet."""
    w = WalletService(db).get_wallet_for_user(user_id=current_user.id)
    return WalletRead(balance=w.balance, currency=w.currency or "KGS")


@router.post("/top-up", response_model=WalletRead, summary="Add som to wallet (mock; no PSP)")
def top_up_wallet(
    body: WalletTopUpBody,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WalletRead:
    w = WalletService(db).top_up(user_id=current_user.id, amount=body.amount)
    return WalletRead(balance=w.balance, currency=w.currency or "KGS")
