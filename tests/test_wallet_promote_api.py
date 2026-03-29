"""Wallet top-up, promote listing, and owner stats."""

from __future__ import annotations

import io
import time

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.db.session import SessionLocal
from app.main import app
from app.models.category import Category
from app.models.listing_contact_intent import ListingContactIntent
from app.models.wallet import Wallet

client = TestClient(app)


def _email(prefix: str) -> str:
    return f"{prefix}_{time.time_ns()}@test.com"


def _register(full_name: str, email_prefix: str) -> str:
    e = _email(email_prefix)
    assert (
        client.post("/auth/register", json={"full_name": full_name, "email": e, "password": "Password123!"}).status_code
        == 201
    )
    login = client.post("/auth/login", json={"email": e, "password": "Password123!"})
    assert login.status_code == 200
    return login.json()["access_token"]


def _png_upload(token: str) -> str:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), color=(10, 20, 30)).save(buf, format="PNG")
    buf.seek(0)
    r = client.post(
        "/uploads/images",
        files={"file": ("w.png", buf, "image/png")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    if url.startswith("/"):
        return f"http://testserver{url}"
    return url


def _category_id() -> int:
    db = SessionLocal()
    try:
        c = Category(name="WCat", slug=f"w-{time.time_ns()}", is_active=True, display_order=1)
        db.add(c)
        db.commit()
        db.refresh(c)
        return int(c.id)
    finally:
        db.close()


def _active_listing(token: str) -> int:
    cid = _category_id()
    r = client.post("/listings/drafts", json={"currency": "KGS"}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 201
    lid = r.json()["id"]
    client.put(
        f"/listings/drafts/{lid}",
        json={
            "category_id": cid,
            "title": "Promo chair",
            "description": "Nice chair for wallet promote test.",
            "price": 50,
            "city": "Bishkek",
            "contact_phone": "+996500123456",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    url = _png_upload(token)
    assert (
        client.put(
            f"/listings/{lid}/images/reorder",
            json=[{"url": url, "sort_order": 0}],
            headers={"Authorization": f"Bearer {token}"},
        ).status_code
        == 200
    )
    pub = client.post(f"/listings/{lid}/publish", headers={"Authorization": f"Bearer {token}"})
    assert pub.status_code == 200, pub.text
    return lid


def test_wallet_top_up_and_get() -> None:
    tok = _register("Wallet User", "walletuser")
    g = client.get("/wallet", headers={"Authorization": f"Bearer {tok}"})
    assert g.status_code == 200
    assert g.json()["balance"] == 0
    t = client.post("/wallet/top-up", json={"amount": 250}, headers={"Authorization": f"Bearer {tok}"})
    assert t.status_code == 200
    assert t.json()["balance"] == 250
    g2 = client.get("/wallet", headers={"Authorization": f"Bearer {tok}"})
    assert g2.json()["balance"] == 250


def test_wallet_get_recreates_when_row_missing_not_404() -> None:
    """GET must auto-create wallet; never 404 for absence of a row."""
    tok = _register("Wallet Recreate", "walletrecreate")
    me = client.get("/users/me", headers={"Authorization": f"Bearer {tok}"})
    assert me.status_code == 200
    user_id = int(me.json()["id"])
    assert client.get("/wallet", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
    db = SessionLocal()
    try:
        row = db.execute(select(Wallet).where(Wallet.user_id == user_id)).scalar_one_or_none()
        assert row is not None
        db.delete(row)
        db.commit()
    finally:
        db.close()
    api = client.get("/api/wallet", headers={"Authorization": f"Bearer {tok}"})
    assert api.status_code == 200, api.text
    assert api.json()["balance"] == 0
    assert api.json().get("currency") == "KGS"
    again = client.get("/wallet", headers={"Authorization": f"Bearer {tok}"})
    assert again.status_code == 200
    assert again.json()["balance"] == 0


def test_promote_insufficient_then_success_and_is_promoted() -> None:
    tok = _register("Seller Promo", "sellerpromo")
    lid = _active_listing(tok)
    pr = client.post(f"/listings/{lid}/promote", headers={"Authorization": f"Bearer {tok}"})
    assert pr.status_code == 400
    # boost × 7 days @ 20 KGS/day = 140
    client.post("/wallet/top-up", json={"amount": 200}, headers={"Authorization": f"Bearer {tok}"})
    pr2 = client.post(f"/listings/{lid}/promote", headers={"Authorization": f"Bearer {tok}"})
    assert pr2.status_code == 200, pr2.text
    body = pr2.json()
    assert body.get("is_promoted") is True
    assert body.get("is_boosted") is True
    w = client.get("/wallet", headers={"Authorization": f"Bearer {tok}"})
    assert w.json()["balance"] == 60


def test_listing_stats_owner() -> None:
    tok_s = _register("Stats Seller", "statsseller")
    tok_b = _register("Stats Buyer", "statsbuyer")
    lid = _active_listing(tok_s)
    client.post(f"/favorites/{lid}", headers={"Authorization": f"Bearer {tok_b}"})
    me = client.get("/users/me", headers={"Authorization": f"Bearer {tok_b}"})
    assert me.status_code == 200
    buyer_id = int(me.json()["id"])
    db = SessionLocal()
    try:
        db.add(ListingContactIntent(actor_user_id=buyer_id, listing_id=lid))
        db.commit()
    finally:
        db.close()
    st = client.get(f"/listings/{lid}/stats", headers={"Authorization": f"Bearer {tok_s}"})
    assert st.status_code == 200
    data = st.json()
    assert "views_count" in data and "favorites_count" in data and "contacts_count" in data
    assert data["favorites_count"] >= 1
    assert data["contacts_count"] >= 1
