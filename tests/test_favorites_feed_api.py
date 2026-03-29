"""Favorites list and /favorites/listings feed must not 500 (Lalafo-style reuse of listing cards)."""

from __future__ import annotations

import io
import time

from fastapi.testclient import TestClient
from PIL import Image

from app.db.session import SessionLocal
from app.main import app
from app.models.category import Category
from app.models.listing import Listing, ListingStatus
client = TestClient(app)


def _unique_email(prefix: str = "favfeed") -> str:
    return f"{prefix}_{time.time_ns()}@test.com"


def _register(name: str) -> tuple[str, dict]:
    e = _unique_email()
    reg = client.post("/auth/register", json={"full_name": name, "email": e, "password": "Password123!"})
    assert reg.status_code == 201, reg.text
    login = client.post("/auth/login", json={"email": e, "password": "Password123!"})
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    me = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    return token, me.json()


def _png_upload(token: str) -> str:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), color=(50, 100, 150)).save(buf, format="PNG")
    buf.seek(0)
    r = client.post(
        "/uploads/images",
        files={"file": ("x.png", buf, "image/png")},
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
        c = Category(name="FavCat", slug=f"fav-{time.time_ns()}", is_active=True, display_order=1)
        db.add(c)
        db.commit()
        db.refresh(c)
        return int(c.id)
    finally:
        db.close()


def test_favorites_listings_feed_matches_listings_shape() -> None:
    tok_s, seller = _register("Fav Seller")
    tok_b, buyer = _register("Fav Buyer")
    cid = _category_id()
    r = client.post("/listings/drafts", json={"currency": "KGS"}, headers={"Authorization": f"Bearer {tok_s}"})
    assert r.status_code == 201, r.text
    lid = r.json()["id"]
    client.put(
        f"/listings/drafts/{lid}",
        json={
            "category_id": cid,
            "title": "Chair",
            "description": "Comfortable chair for home.",
            "price": 100,
            "city": "Bishkek",
            "contact_phone": "+996500123456",
        },
        headers={"Authorization": f"Bearer {tok_s}"},
    )
    url = _png_upload(tok_s)
    assert (
        client.put(
            f"/listings/{lid}/images/reorder",
            json=[{"url": url, "sort_order": 0}],
            headers={"Authorization": f"Bearer {tok_s}"},
        ).status_code
        == 200
    )
    assert client.post(f"/listings/{lid}/publish", headers={"Authorization": f"Bearer {tok_s}"}).status_code == 200

    fa = client.post(f"/favorites/{lid}", headers={"Authorization": f"Bearer {tok_b}"})
    assert fa.status_code == 201, fa.text

    feed = client.get("/favorites/listings", headers={"Authorization": f"Bearer {tok_b}"})
    assert feed.status_code == 200, feed.text
    body = feed.json()
    assert "items" in body and "meta" in body
    assert len(body["items"]) >= 1
    card = next(x for x in body["items"] if x["id"] == lid)
    assert card["is_favorite"] is True
    assert "image_urls" in card and "owner" in card

    lst = client.get("/favorites", headers={"Authorization": f"Bearer {tok_b}"})
    assert lst.status_code == 200, lst.text
    row = next(x for x in lst.json()["items"] if x["listing_id"] == lid)
    assert row["listing_is_available"] is True
    assert row["listing"]["is_favorite"] is True


def test_favorites_survives_missing_category_orm() -> None:
    """Legacy row: favorite on listing with null category must still serialize."""
    tok_s, _ = _register("NullCat Seller")
    tok_b, _ = _register("NullCat Buyer")
    cid = _category_id()
    r = client.post("/listings/drafts", json={"currency": "KGS"}, headers={"Authorization": f"Bearer {tok_s}"})
    lid = r.json()["id"]
    client.put(
        f"/listings/drafts/{lid}",
        json={
            "category_id": cid,
            "title": "NoCat",
            "description": "Test listing without category later.",
            "price": 1,
            "city": "Osh",
            "contact_phone": "+996500123456",
        },
        headers={"Authorization": f"Bearer {tok_s}"},
    )
    u = _png_upload(tok_s)
    client.put(
        f"/listings/{lid}/images/reorder",
        json=[{"url": u, "sort_order": 0}],
        headers={"Authorization": f"Bearer {tok_s}"},
    )
    assert client.post(f"/listings/{lid}/publish", headers={"Authorization": f"Bearer {tok_s}"}).status_code == 200
    client.post(f"/favorites/{lid}", headers={"Authorization": f"Bearer {tok_b}"})

    db = SessionLocal()
    try:
        row = db.get(Listing, lid)
        assert row is not None
        row.category_id = None
        db.commit()
    finally:
        db.close()

    h = {"Authorization": f"Bearer {tok_b}"}
    full = client.get("/favorites", headers=h)
    assert full.status_code == 200, full.text
    item = next(x for x in full.json()["items"] if x["listing_id"] == lid)
    assert item["listing"]["category"]["slug"] == "other"

    feed = client.get("/favorites/listings", headers=h)
    assert feed.status_code == 200, feed.text
