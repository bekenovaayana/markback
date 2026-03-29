"""GET /listings: tolerant query parsing (no 422 on bad params; distance → newest fallback)."""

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


def _tok(name: str) -> tuple[str, int]:
    e = _email(name)
    assert client.post("/auth/register", json={"full_name": name, "email": e, "password": "Password123!"}).status_code == 201
    login = client.post("/auth/login", json={"email": e, "password": "Password123!"})
    assert login.status_code == 200
    tok = login.json()["access_token"]
    me = client.get("/users/me", headers={"Authorization": f"Bearer {tok}"})
    assert me.status_code == 200
    return tok, int(me.json()["id"])


def _cid() -> int:
    db = SessionLocal()
    try:
        c = Category(name="FeedCat", slug=f"fd-{time.time_ns()}", is_active=True, display_order=1)
        db.add(c)
        db.commit()
        db.refresh(c)
        return int(c.id)
    finally:
        db.close()


def test_get_listings_default_200() -> None:
    r = client.get("/listings")
    assert r.status_code == 200, r.text
    body = r.json()
    assert "items" in body
    assert isinstance(body["items"], list)
    assert "meta" in body
    assert body["meta"]["page"] >= 1


def test_get_listings_sort_distance_without_coords_200_fallback() -> None:
    r = client.get("/listings", params={"sort": "distance"})
    assert r.status_code == 200, r.text
    assert "items" in r.json()


def test_get_listings_sort_distance_with_coords_200() -> None:
    r = client.get("/listings", params={"sort": "distance", "lat": "42.87", "lng": "74.59"})
    assert r.status_code == 200, r.text
    assert isinstance(r.json()["items"], list)


def test_get_listings_lat_invalid_200() -> None:
    r = client.get("/listings", params={"lat": "invalid", "lng": "74.59", "sort": "distance"})
    assert r.status_code == 200, r.text


def test_get_listings_invalid_category_ignored_200() -> None:
    r = client.get("/listings", params={"category_id": "not-an-int"})
    assert r.status_code == 200, r.text


def test_get_listings_category_id_camel_case_empty_200() -> None:
    r = client.get("/listings", params={"categoryId": ""})
    assert r.status_code == 200, r.text


def test_get_listings_empty_city_ignored_200() -> None:
    r = client.get("/listings", params={"city": "   "})
    assert r.status_code == 200, r.text


def test_get_listings_bad_price_ignored_200() -> None:
    r = client.get("/listings", params={"min_price": "x", "max_price": "y"})
    assert r.status_code == 200, r.text


def test_get_listings_price_min_alias_200() -> None:
    r = client.get("/listings", params={"price_min": "10", "price_max": "999999"})
    assert r.status_code == 200, r.text


def test_get_listings_unknown_sort_defaults_newest_200() -> None:
    r = client.get("/listings", params={"sort": "not_a_real_sort"})
    assert r.status_code == 200, r.text


def test_get_listings_user_id_storefront_feed_shape() -> None:
    tok, seller_id = _tok("StorefrontSeller")
    cid = _cid()
    r = client.post("/listings/drafts", json={"currency": "KGS"}, headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 201
    lid = r.json()["id"]
    buf = io.BytesIO()
    Image.new("RGB", (2, 2), color=(1, 2, 3)).save(buf, format="PNG")
    buf.seek(0)
    up = client.post(
        "/uploads/images",
        files={"file": ("a.png", buf, "image/png")},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert up.status_code == 200
    url = up.json()["url"]
    if url.startswith("/"):
        url = f"http://testserver{url}"
    assert (
        client.put(
            f"/listings/drafts/{lid}",
            json={
                "category_id": cid,
                "title": "Store item",
                "description": "Something for storefront filter test.",
                "price": 99,
                "city": "Bishkek",
                "contact_phone": "+996500123456",
            },
            headers={"Authorization": f"Bearer {tok}"},
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"/listings/{lid}/images/reorder",
            json=[{"url": url, "sort_order": 0}],
            headers={"Authorization": f"Bearer {tok}"},
        ).status_code
        == 200
    )
    assert client.post(f"/listings/{lid}/publish", headers={"Authorization": f"Bearer {tok}"}).status_code == 200

    g = client.get("/listings", params={"user_id": seller_id, "status": "active"})
    assert g.status_code == 200, g.text
    body = g.json()
    assert "items" in body and body["meta"]["total_items"] >= 1
    card = next(x for x in body["items"] if x["id"] == lid)
    assert "image_urls" in card and "user_id" in card
    assert card["user_id"] == seller_id

    bad = client.get("/listings", params={"user_id": 999_999_999, "status": "active"})
    assert bad.status_code == 404, bad.text
