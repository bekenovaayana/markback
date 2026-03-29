"""Marketplace-style chat: listing-bound threads, peer field, message order (Lalafo-like)."""

from __future__ import annotations

import io
import time

from fastapi.testclient import TestClient
from PIL import Image

from app.db.session import SessionLocal
from app.main import app
from app.models.category import Category

client = TestClient(app)


def _unique_email(prefix: str = "chat") -> str:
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


def _category_id() -> int:
    db = SessionLocal()
    try:
        c = Category(name="ChatCat", slug=f"chat-{time.time_ns()}", is_active=True, display_order=1)
        db.add(c)
        db.commit()
        db.refresh(c)
        return int(c.id)
    finally:
        db.close()


def _png_upload(token: str) -> str:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), color=(10, 100, 200)).save(buf, format="PNG")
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


def _publish_listing(token: str, *, title: str = "Bike") -> int:
    cid = _category_id()
    r = client.post("/listings/drafts", json={"currency": "KGS"}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 201, r.text
    lid = r.json()["id"]
    url = _png_upload(token)
    body = {
        "category_id": cid,
        "title": title,
        "description": "Good condition, pickup downtown.",
        "price": 5000,
        "city": "Bishkek",
        "contact_phone": "+996500123456",
    }
    u = client.put(f"/listings/drafts/{lid}", json=body, headers={"Authorization": f"Bearer {token}"})
    assert u.status_code == 200, u.text
    rep = client.put(
        f"/listings/{lid}/images/reorder",
        json=[{"url": url, "sort_order": 0}],
        headers={"Authorization": f"Bearer {token}"},
    )
    assert rep.status_code == 200, rep.text
    pub = client.post(f"/listings/{lid}/publish", headers={"Authorization": f"Bearer {token}"})
    assert pub.status_code == 200, pub.text
    return lid


def test_from_listing_idempotent_peer_and_listing_context() -> None:
    tok_seller, seller = _register("Seller Chat")
    tok_buyer, buyer = _register("Buyer Chat")
    lid = _publish_listing(tok_seller, title="Scooter")
    h = {"Authorization": f"Bearer {tok_buyer}"}

    r1 = client.post("/conversations/from-listing", json={"listing_id": lid}, headers=h)
    assert r1.status_code == 201, r1.text
    b1 = r1.json()
    assert b1["listing_id"] == lid
    assert b1["peer"]["id"] == seller["id"]
    assert b1["participant_a_id"] == buyer["id"] or b1["participant_b_id"] == buyer["id"]

    r2 = client.post("/conversations/from-listing", json={"listingId": lid}, headers=h)
    assert r2.status_code == 201, r2.text
    assert r2.json()["id"] == b1["id"]

    g = client.get(f"/conversations/by-listing/{lid}", headers=h)
    assert g.status_code == 200, g.text
    assert g.json()["id"] == b1["id"]
    assert g.json()["peer"]["id"] == seller["id"]


def test_list_conversations_includes_peer_and_last_message() -> None:
    tok_seller, seller = _register("Seller L")
    tok_buyer, buyer = _register("Buyer L")
    lid = _publish_listing(tok_seller)
    hb = {"Authorization": f"Bearer {tok_buyer}"}
    conv = client.post("/conversations/from-listing", json={"listing_id": lid}, headers=hb).json()
    cid = conv["id"]
    client.post(
        "/messages",
        json={"conversation_id": cid, "text_body": "Is this still available?"},
        headers=hb,
    )
    lst = client.get("/conversations", headers=hb)
    assert lst.status_code == 200, lst.text
    rows = lst.json()["items"]
    assert any(r["id"] == cid for r in rows)
    row = next(r for r in rows if r["id"] == cid)
    assert row["peer"]["id"] == seller["id"]
    assert row["peer_user_id"] == seller["id"]
    assert row["last_message_text"] == "Is this still available?"
    assert row.get("listing_currency") is not None


def test_messages_order_desc_page_one_is_newest() -> None:
    tok_a, a = _register("User A")
    tok_b, b = _register("User B")
    cr = client.post("/conversations", json={"participant_id": b["id"]}, headers={"Authorization": f"Bearer {tok_a}"})
    assert cr.status_code == 201, cr.text
    cid = cr.json()["id"]
    ha = {"Authorization": f"Bearer {tok_a}"}
    for t in ("one", "two", "three"):
        r = client.post("/messages", json={"conversation_id": cid, "text_body": t}, headers=ha)
        assert r.status_code == 201, r.text
        assert r.json()["is_mine"] is True
        assert r.json()["sender_id"] == a["id"]

    asc = client.get(f"/messages/{cid}", params={"order": "asc", "page_size": 2}, headers=ha)
    desc = client.get(f"/messages/{cid}", params={"order": "desc", "page_size": 2}, headers=ha)
    assert asc.status_code == 200 and desc.status_code == 200
    asc_texts = [m["text_body"] for m in asc.json()["items"]]
    desc_texts = [m["text_body"] for m in desc.json()["items"]]
    assert asc_texts == ["one", "two"]
    assert desc_texts == ["three", "two"]
    for m in asc.json()["items"]:
        assert m["is_mine"] is True
        assert m["sender_id"] == a["id"]

    client.post(
        "/messages",
        json={"conversation_id": cid, "text_body": "reply from b"},
        headers={"Authorization": f"Bearer {tok_b}"},
    )
    asc2 = client.get(f"/messages/{cid}", params={"order": "asc"}, headers=ha)
    bodies = {m["text_body"]: m["is_mine"] for m in asc2.json()["items"]}
    assert bodies["reply from b"] is False
    assert bodies["one"] is True


def test_create_conversation_with_listing_requires_seller_in_pair() -> None:
    tok_seller, seller = _register("S1")
    tok_buyer, buyer = _register("B1")
    tok_other, other = _register("O1")
    lid = _publish_listing(tok_seller)
    # Buyer tries to attach listing but wrong participant (not the owner)
    r = client.post(
        "/conversations",
        json={"participant_id": other["id"], "listing_id": lid},
        headers={"Authorization": f"Bearer {tok_buyer}"},
    )
    assert r.status_code == 400, r.text

    ok = client.post(
        "/conversations",
        json={"participant_id": seller["id"], "listing_id": lid},
        headers={"Authorization": f"Bearer {tok_buyer}"},
    )
    assert ok.status_code == 201, ok.text


def test_seller_cannot_use_from_listing_shortcut() -> None:
    tok_seller, _ = _register("S2")
    lid = _publish_listing(tok_seller)
    r = client.post(
        "/conversations/from-listing",
        json={"listing_id": lid},
        headers={"Authorization": f"Bearer {tok_seller}"},
    )
    assert r.status_code == 400, r.text
