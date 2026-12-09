"""Tests for Task T8 (/register, /login), bcrypt hashing, JWT, and RBAC."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from flask import g, jsonify

from auth_utils import (
    hash_password,
    moderator_required,
    token_required,
    verify_password,
)
from extensions import db
from models import User


# bcrypt utility tests


def test_bcrypt_hash_uses_unique_salt_and_verifies():
    """Hashing the same password twice must yield different salted hashes."""
    hash_1 = hash_password("password123")
    hash_2 = hash_password("password123")

    assert hash_1 != hash_2
    assert hash_1.startswith("$2")
    assert verify_password("password123", hash_1) is True
    assert verify_password("password123", hash_2) is True
    assert verify_password("wrongpassword", hash_1) is False


def test_verify_password_handles_oversized_input_safely():
    """Passwords > 72 bytes should return False instead of raising ValueError."""
    stored_hash = hash_password("password123")
    assert verify_password("a" * 80, stored_hash) is False


# POST /register tests


def test_register_success(client):
    """Valid registration creates a user with hashed password and role='user'."""
    response = client.post(
        "/register",
        json={
            "name": "  Ion Popescu  ",
            "email": "  Ion.Popescu@Example.COM ",
            "password": "password123",
        },
    )
    data = response.get_json()

    assert response.status_code == 201
    assert data["user"]["name"] == "Ion Popescu"
    assert data["user"]["email"] == "ion.popescu@example.com"
    assert data["user"]["role"] == "user"
    assert "password_hash" not in data["user"]

    # Confirm the database stores a bcrypt hash, never the plaintext password.
    saved = User.query.filter_by(email="ion.popescu@example.com").first()
    assert saved is not None
    assert saved.password_hash != "password123"
    assert verify_password("password123", saved.password_hash) is True


def test_register_ignores_role_escalation_attempt(client):
    """Callers cannot self-register as moderators by injecting role='moderator'."""
    response = client.post(
        "/register",
        json={
            "name": "Sneaky User",
            "email": "sneaky@bearware.ro",
            "password": "password123",
            "role": "moderator",
        },
    )
    assert response.status_code == 201
    assert response.get_json()["user"]["role"] == "user"


def test_register_duplicate_email_case_insensitive_returns_409(client, create_user):
    """Registering an already-used email (regardless of case) returns 409."""
    create_user(email="duplicate@bearware.ro")

    response = client.post(
        "/register",
        json={
            "name": "Another User",
            "email": "DUPLICATE@BearWare.ro",
            "password": "password123",
        },
    )
    assert response.status_code == 409
    assert "already exists" in response.get_json()["error"].lower()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"name": "   ", "email": "a@b.ro", "password": "password123"},
        {"name": "A" * 101, "email": "a@b.ro", "password": "password123"},
        {"name": "Ion", "email": "not-an-email", "password": "password123"},
        {"name": "Ion", "email": f"{'a' * 146}@b.ro", "password": "password123"},
        {"name": "Ion", "email": "a@b.ro", "password": "short"},
        {"name": "Ion", "email": "a@b.ro", "password": "x" * 73},
    ],
)
def test_register_validation_errors_return_400(client, payload):
    """Invalid registration payloads must be rejected with 400 Bad Request."""
    response = client.post("/register", json=payload)
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_register_non_json_body_returns_400(client):
    """Sending non-JSON data to /register should return 400."""
    response = client.post("/register", data="not json", content_type="text/plain")
    assert response.status_code == 400


# POST /login tests


def test_login_success_returns_jwt_and_user(client, create_user):
    """Valid credentials return 200 with a JWT token and public user fields."""
    create_user(name="Ana", email="ana@bearware.ro", password="secretpassword")

    response = client.post(
        "/login",
        json={"email": "  ANA@bearware.ro ", "password": "secretpassword"},
    )
    data = response.get_json()

    assert response.status_code == 200
    assert isinstance(data["token"], str) and len(data["token"]) > 20
    assert data["user"]["email"] == "ana@bearware.ro"
    assert "password_hash" not in data["user"]


def test_login_invalid_credentials_return_same_401_message(client, create_user):
    """Unknown email and wrong password must return the same 401 error message."""
    create_user(email="ana@bearware.ro", password="secretpassword")

    wrong_pass = client.post(
        "/login",
        json={"email": "ana@bearware.ro", "password": "wrongpassword"},
    )
    unknown_email = client.post(
        "/login",
        json={"email": "nobody@bearware.ro", "password": "secretpassword"},
    )
    oversized_pass = client.post(
        "/login",
        json={"email": "ana@bearware.ro", "password": "x" * 80},
    )

    assert wrong_pass.status_code == 401
    assert unknown_email.status_code == 401
    assert oversized_pass.status_code == 401
    assert wrong_pass.get_json()["error"] == unknown_email.get_json()["error"]


def test_login_missing_fields_returns_400(client):
    """Missing email or password returns 400 Bad Request."""
    assert client.post("/login", json={"email": "a@b.ro"}).status_code == 400
    assert client.post("/login", json={"password": "password123"}).status_code == 400
    assert client.post("/login", data="bad", content_type="text/plain").status_code == 400


# JWT authentication & role authorization decorator tests


@pytest.fixture()
def protected_client(app):
    """Attach dedicated test-only routes to verify auth decorators end-to-end.

    Using test-only endpoints avoids depending on unimplemented T9/T11/T12
    route stubs and lets us assert complete 200/401/403 behavior, including
    that ``flask.g.current_user`` is populated correctly.
    """

    @app.get("/_test/user-only")
    @token_required
    def _user_only():
        return jsonify({"user_id": g.current_user.id, "role": g.current_user.role}), 200

    @app.get("/_test/moderator-only")
    @moderator_required
    def _moderator_only():
        return jsonify({"user_id": g.current_user.id, "role": g.current_user.role}), 200

    return app.test_client()


@pytest.mark.parametrize("path", ["/_test/user-only", "/_test/moderator-only"])
def test_protected_routes_reject_missing_token(protected_client, path):
    """Protected routes must return 401 when no Authorization header is sent."""
    response = protected_client.get(path)
    assert response.status_code == 401


@pytest.mark.parametrize(
    "header_value",
    [
        "NotBearer some.jwt.token",
        "Bearer",
        "Bearer a b c",
        "Bearer totally-invalid-token",
    ],
)
def test_protected_route_rejects_malformed_or_invalid_token(
    protected_client, header_value
):
    """Malformed Authorization headers or invalid JWTs must return 401."""
    response = protected_client.get(
        "/_test/user-only",
        headers={"Authorization": header_value},
    )
    assert response.status_code == 401


def test_protected_route_rejects_expired_token(app, protected_client, create_user):
    """An expired JWT must be rejected with 401 and an expiration message."""
    user = create_user(email="expired@bearware.ro")
    expired_token = jwt.encode(
        {
            "sub": str(user.id),
            "role": user.role,
            "iat": datetime.now(timezone.utc) - timedelta(hours=2),
            "exp": datetime.now(timezone.utc) - timedelta(hours=1),
        },
        app.config["JWT_SECRET_KEY"],
        algorithm=app.config["JWT_ALGORITHM"],
    )

    response = protected_client.get(
        "/_test/user-only",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert response.status_code == 401
    assert "expired" in response.get_json()["error"].lower()


def test_protected_route_rejects_token_for_deleted_user(
    protected_client, create_user, auth_headers
):
    """A valid JWT whose user was deleted from the DB must return 401."""
    user = create_user(email="ghost@bearware.ro")
    headers = auth_headers(user)

    db.session.delete(user)
    db.session.commit()

    response = protected_client.get("/_test/user-only", headers=headers)
    assert response.status_code == 401


def test_standard_user_passes_token_required_but_is_forbidden_from_moderator(
    protected_client, create_user, auth_headers
):
    """Standard users get 200 on @token_required and 403 on @moderator_required."""
    user = create_user(email="standard@bearware.ro", role="user")
    headers = auth_headers(user)

    user_res = protected_client.get("/_test/user-only", headers=headers)
    assert user_res.status_code == 200
    assert user_res.get_json() == {"user_id": user.id, "role": "user"}

    mod_res = protected_client.get("/_test/moderator-only", headers=headers)
    assert mod_res.status_code == 403


def test_moderator_passes_both_user_and_moderator_decorators(
    protected_client, create_user, auth_headers
):
    """Moderators get 200 on both @token_required and @moderator_required."""
    moderator = create_user(email="mod@bearware.ro", role="moderator")
    headers = auth_headers(moderator)

    user_res = protected_client.get("/_test/user-only", headers=headers)
    assert user_res.status_code == 200
    assert user_res.get_json() == {"user_id": moderator.id, "role": "moderator"}

    mod_res = protected_client.get("/_test/moderator-only", headers=headers)
    assert mod_res.status_code == 200
    assert mod_res.get_json() == {"user_id": moderator.id, "role": "moderator"}


def test_full_auth_flow_register_login_and_access_protected_route(protected_client):
    """End-to-end flow: register -> login -> call protected route with JWT."""
    reg_res = protected_client.post(
        "/register",
        json={
            "name": "Elena",
            "email": "elena@bearware.ro",
            "password": "password123",
        },
    )
    assert reg_res.status_code == 201
    user_id = reg_res.get_json()["user"]["id"]

    login_res = protected_client.post(
        "/login",
        json={"email": "elena@bearware.ro", "password": "password123"},
    )
    assert login_res.status_code == 200
    token = login_res.get_json()["token"]

    me_res = protected_client.get(
        "/_test/user-only",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 200
    assert me_res.get_json() == {"user_id": user_id, "role": "user"}
