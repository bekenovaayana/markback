"""Contract tests: Flutter posting flow (draft, PATCH, uploads, drafts, publish 422)."""

from __future__ import annotations

import io
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core import config
from app.main import app

client = TestClient(app)


def _register_and_login(cl: TestClient) -> tuple[str, dict[str, str]]:
    email = f"posting_{int(time.time() * 1000)}@test.com"
    password = "Password123!"
    r = cl.post(
        "/auth/register",
        json={"full_name": "Posting User", "email": email, "password": password},
    )
    assert r.status_code == 201, r.text
    login = cl.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return email, {"Authorization": f"Bearer {token}"}


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(200, 100, 50)).save(buf, format="PNG")
    return buf.getvalue()


def test_post_listings_creates_flat_draft_with_id() -> None:
    _, headers = _register_and_login(client)
    resp = client.post("/listings", json={"currency": "USD"}, headers=headers)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert "id" in data and isinstance(data["id"], int)
    assert data.get("status") == "draft"
    assert data.get("images") == []


def test_post_drafts_alias_same_as_post_listings() -> None:
    _, headers = _register_and_login(client)
    r1 = client.post("/drafts", json={"title": "T1"}, headers=headers)
    assert r1.status_code == 201, r1.text
    assert r1.json()["title"] == "T1"


def test_patch_partial_does_not_clear_other_fields() -> None:
    _, headers = _register_and_login(client)
    created = client.post(
        "/listings",
        json={"title": "Hello", "description": "1234567890", "currency": "USD"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    lid = created.json()["id"]

    p2 = client.patch(
        f"/listings/{lid}",
        json={"city": "Bishkek"},
        headers=headers,
    )
    assert p2.status_code == 200, p2.text
    body = p2.json()
    assert body["title"] == "Hello"
    assert body["city"] == "Bishkek"


def test_images_accept_string_urls_and_objects() -> None:
    _, headers = _register_and_login(client)
    resp = client.post(
        "/listings",
        json={
            "currency": "USD",
            "images": [
                "/uploads/listings/a.jpg",
                {"url": "https://cdn.example.com/x.png", "sort_order": 1},
            ],
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    imgs = resp.json()["images"]
    assert len(imgs) == 2
    assert imgs[0]["url"].endswith("/uploads/listings/a.jpg")
    assert imgs[1]["url"] == "https://cdn.example.com/x.png"
    assert resp.json()["image_urls"][0].endswith("/uploads/listings/a.jpg")


def test_get_drafts_by_id_owner() -> None:
    _, headers = _register_and_login(client)
    lid = client.post("/listings", json={"title": "X"}, headers=headers).json()["id"]
    got = client.get(f"/drafts/{lid}", headers=headers)
    assert got.status_code == 200, got.text
    assert got.json()["id"] == lid
    assert got.json()["title"] == "X"


def test_publish_incomplete_422_detail_shape() -> None:
    _, headers = _register_and_login(client)
    lid = client.post("/listings", json={"currency": "USD"}, headers=headers).json()["id"]
    pub = client.post(f"/listings/{lid}/publish", headers=headers)
    assert pub.status_code == 422, pub.text
    detail = pub.json().get("detail")
    assert isinstance(detail, dict)
    assert "missing_fields" in detail
    assert isinstance(detail["missing_fields"], list)


def test_post_uploads_returns_url_and_absolute_with_public_base(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config.settings, "PUBLIC_BASE_URL", "https://api.example.com")
    _, headers = _register_and_login(client)
    files = {"file": ("t.png", _png_bytes(), "image/png")}
    resp = client.post("/uploads", files=files, headers=headers)
    assert resp.status_code == 200, resp.text
    url = resp.json()["url"]
    assert url.startswith("https://api.example.com/uploads/")


def test_post_uploads_images_alias() -> None:
    _, headers = _register_and_login(client)
    files = {"file": ("t2.png", _png_bytes(), "image/png")}
    resp = client.post("/uploads/images", files=files, headers=headers)
    assert resp.status_code == 200, resp.text
    url = resp.json()["url"]
    assert url.startswith("http://") and "/uploads/" in url


def test_reorder_accepts_root_json_array() -> None:
    _, headers = _register_and_login(client)
    lid = client.post(
        "/listings",
        json={
            "images": [
                {"url": "/uploads/listings/one.jpg", "sort_order": 0},
                {"url": "/uploads/listings/two.jpg", "sort_order": 1},
            ],
        },
        headers=headers,
    ).json()["id"]
    payload = [
        {"url": "/uploads/listings/two.jpg", "sort_order": 0},
        {"url": "/uploads/listings/one.jpg", "sort_order": 1},
    ]
    r = client.put(f"/listings/{lid}/images/reorder", json=payload, headers=headers)
    assert r.status_code == 200, r.text
    urls = [i["url"] for i in r.json()["images"]]
    assert urls[0].endswith("/uploads/listings/two.jpg")


def test_listings_me_route_not_listing_id() -> None:
    _, headers = _register_and_login(client)
    r = client.get("/listings/me", headers=headers)
    assert r.status_code == 200, r.text
    assert "items" in r.json()
    assert "meta" in r.json()


def test_delete_listing_owner_204_and_removed_from_me() -> None:
    _, headers = _register_and_login(client)
    lid = client.post("/listings", json={"title": "DelMe"}, headers=headers).json()["id"]
    d = client.delete(f"/listings/{lid}", headers=headers)
    assert d.status_code == 204, d.text
    me = client.get("/listings/me", headers=headers)
    assert me.status_code == 200, me.text
    ids = [x["id"] for x in me.json()["items"]]
    assert lid not in ids


def test_delete_listing_forbidden_for_non_owner() -> None:
    _, h_owner = _register_and_login(client)
    _, h_other = _register_and_login(client)
    lid = client.post("/listings", json={"title": "Other"}, headers=h_owner).json()["id"]
    r = client.delete(f"/listings/{lid}", headers=h_other)
    assert r.status_code == 403, r.text


def test_delete_listing_twice_returns_404() -> None:
    _, headers = _register_and_login(client)
    lid = client.post("/listings", json={"title": "Twice"}, headers=headers).json()["id"]
    assert client.delete(f"/listings/{lid}", headers=headers).status_code == 204
    assert client.delete(f"/listings/{lid}", headers=headers).status_code == 404
