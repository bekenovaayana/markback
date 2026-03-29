"""DELETE /conversations/{id} and POST /users/{id}/block."""

from __future__ import annotations

import io
import time

from fastapi.testclient import TestClient
from PIL import Image

from app.db.session import SessionLocal
from app.main import app
from app.models.category import Category

client = TestClient(app)


def _email(prefix: str) -> str:
    return f"{prefix}_{time.time_ns()}@test.com"


def _register(name: str) -> tuple[str, dict]:
    e = _email(name.replace(" ", ""))
    assert client.post("/auth/register", json={"full_name": name, "email": e, "password": "Password123!"}).status_code == 201
    login = client.post("/auth/login", json={"email": e, "password": "Password123!"})
    assert login.status_code == 200
    tok = login.json()["access_token"]
    me = client.get("/users/me", headers={"Authorization": f"Bearer {tok}"})
    assert me.status_code == 200
    return tok, me.json()


def _cid() -> int:
    db = SessionLocal()
    try:
        c = Category(name="BlkCat", slug=f"b-{time.time_ns()}", is_active=True, display_order=1)
        db.add(c)
        db.commit()
        db.refresh(c)
        return int(c.id)
    finally:
        db.close()


def _publish(token: str) -> int:
    cid = _cid()
    r = client.post("/listings/drafts", json={"currency": "KGS"}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 201
    lid = r.json()["id"]
    buf = io.BytesIO()
    Image.new("RGB", (2, 2), color=(1, 1, 1)).save(buf, format="PNG")
    buf.seek(0)
    up = client.post(
        "/uploads/images",
        files={"file": ("x.png", buf, "image/png")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert up.status_code == 200
    url = up.json()["url"]
    if url.startswith("/"):
        url = f"http://testserver{url}"
    client.put(
        f"/listings/drafts/{lid}",
        json={
            "category_id": cid,
            "title": "Item",
            "description": "Desc for block/delete test.",
            "price": 10,
            "city": "Bishkek",
            "contact_phone": "+996500123456",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    client.put(f"/listings/{lid}/images/reorder", json=[{"url": url, "sort_order": 0}], headers={"Authorization": f"Bearer {token}"})
    assert client.post(f"/listings/{lid}/publish", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    return lid


def test_delete_conversation_204() -> None:
    tok_a, a = _register("Del A")
    tok_b, b = _register("Del B")
    cr = client.post("/conversations", json={"participant_id": b["id"]}, headers={"Authorization": f"Bearer {tok_a}"})
    assert cr.status_code == 201
    cid = cr.json()["id"]
    d = client.delete(f"/conversations/{cid}", headers={"Authorization": f"Bearer {tok_a}"})
    assert d.status_code == 204
    lst = client.get("/conversations", headers={"Authorization": f"Bearer {tok_a}"})
    assert not any(x["id"] == cid for x in lst.json()["items"])


def test_block_user_and_cannot_message() -> None:
    tok_s, s = _register("SellerBlk")
    tok_buyer, _ = _register("BuyerBlk")
    lid = _publish(tok_s)
    hb = {"Authorization": f"Bearer {tok_buyer}"}
    conv = client.post("/conversations/from-listing", json={"listing_id": lid}, headers=hb)
    assert conv.status_code == 201
    cid = conv.json()["id"]
    blk = client.post(f"/users/{s['id']}/block", headers=hb)
    assert blk.status_code == 200, blk.text
    msg = client.post("/messages", json={"conversation_id": cid, "text_body": "hi"}, headers=hb)
    assert msg.status_code == 403, msg.text
