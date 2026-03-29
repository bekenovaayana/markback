"""GET /listings: tolerant query parsing (no 422 on bad params; distance → newest fallback)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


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
