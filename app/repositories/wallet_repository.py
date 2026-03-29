from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.wallet import Wallet, WalletTransaction
from app.repositories.base import BaseRepository


class WalletRepository(BaseRepository[Wallet]):
    def __init__(self, db: Session):
        super().__init__(db)

    def get_by_user_id(self, user_id: int) -> Wallet | None:
        return self.db.execute(select(Wallet).where(Wallet.user_id == user_id)).scalar_one_or_none()

    def get_by_user_id_for_update(self, user_id: int) -> Wallet | None:
        stmt = select(Wallet).where(Wallet.user_id == user_id).with_for_update()
        return self.db.execute(stmt).scalar_one_or_none()

    def create(self, wallet: Wallet) -> Wallet:
        self.db.add(wallet)
        self.db.flush()
        self.db.refresh(wallet)
        return wallet

    def add_transaction(self, txn: WalletTransaction) -> WalletTransaction:
        self.db.add(txn)
        self.db.flush()
        self.db.refresh(txn)
        return txn
