"""Tests for user registration, JWT login, protected routes, and RBAC."""


def test_register_and_login_citizen(client):
    reg_resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Alice Citizen",
            "email": "alice@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert reg_resp.status_code == 201
    user_data = reg_resp.json()
    assert user_data["email"] == "alice@example.com"
    assert user_data["role"] == "CITIZEN"
    assert "hashed_password" not in user_data

    # Duplicate email should fail
    dup_resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Alice Duplicate",
            "email": "alice@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert dup_resp.status_code == 409

    # Login JSON
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200
    token_data = login_resp.json()
    assert "access_token" in token_data
    assert token_data["token_type"] == "bearer"
    assert token_data["user"]["role"] == "CITIZEN"

    # Protected /api/auth/me
    me_resp = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "alice@example.com"


def test_login_invalid_password_rejected(client, citizen_user):
    resp = client.post(
        "/api/auth/login",
        json={"email": citizen_user.email, "password": "WrongPassword!"},
    )
    assert resp.status_code == 401


def test_protected_endpoint_requires_auth(client):
    resp = client.get("/api/auth/me")
    assert resp.status_code == 401


def test_rbac_admin_only_users_list(client, citizen_headers, admin_headers):
    forbidden_resp = client.get("/api/users/", headers=citizen_headers)
    assert forbidden_resp.status_code == 403

    ok_resp = client.get("/api/users/", headers=admin_headers)
    assert ok_resp.status_code == 200
    assert isinstance(ok_resp.json(), list)
