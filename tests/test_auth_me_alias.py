"""GET /auth/me must mirror GET /users/me (Flutter clients often use /auth/me)."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _unique_email() -> str:
    return f"authme_{time.time_ns()}@test.com"


def test_auth_me_matches_users_me() -> None:
    email = _unique_email()
    reg = client.post(
        "/auth/register",
        json={"full_name": "Auth Me User", "email": email, "password": "Password123!"},
    )
    assert reg.status_code == 201, reg.text
    login = client.post("/auth/login", json={"email": email, "password": "Password123!"})
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    a = client.get("/auth/me", headers=headers)
    u = client.get("/users/me", headers=headers)
    assert a.status_code == 200, a.text
    assert u.status_code == 200, u.text
    assert a.json()["id"] == u.json()["id"]
    assert a.json()["email"] == u.json()["email"]
