"""GET /home must not 422 on empty or malformed filter query params."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_get_home_default_200() -> None:
    r = client.get("/home")
    assert r.status_code == 200, r.text
    body = r.json()
    assert "categories" in body and "latest" in body and "recommended" in body


def test_get_home_category_id_empty_200() -> None:
    r = client.get("/home?category_id=")
    assert r.status_code == 200, r.text


def test_get_home_category_id_bare_key_200() -> None:
    r = client.get("/home?categories_limit=20&items_limit=20&city&category_id")
    assert r.status_code == 200, r.text


def test_get_home_category_id_invalid_200() -> None:
    r = client.get("/home?category_id=abc")
    assert r.status_code == 200, r.text


def test_get_home_category_id_camel_case_empty_200() -> None:
    r = client.get("/home?categoryId=")
    assert r.status_code == 200, r.text


def test_get_home_city_empty_200() -> None:
    r = client.get("/home?city=")
    assert r.status_code == 200, r.text


def test_get_home_city_bare_key_200() -> None:
    r = client.get("/home?city")
    assert r.status_code == 200, r.text


def test_get_home_invalid_limits_clamped_or_default_200() -> None:
    r = client.get("/home?categories_limit=notint&items_limit=9999")
    assert r.status_code == 200, r.text
