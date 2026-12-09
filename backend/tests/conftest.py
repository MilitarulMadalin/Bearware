"""Shared pytest fixtures and isolated test configuration for BearWare backend.

All tests run against an in-memory SQLite database so the real Supabase
PostgreSQL database is never touched or polluted during test runs.
"""

import sys
from pathlib import Path

import pytest

# Ensure ``backend/`` is importable whether pytest is invoked from ``backend/``
# or from the repository root.
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from auth_utils import create_access_token, hash_password  # noqa: E402
from config import Config  # noqa: E402
from extensions import db  # noqa: E402
from models import User  # noqa: E402


class TestConfig(Config):
    """Isolated Flask configuration for fast, offline automated tests."""

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    # >= 32 bytes to satisfy PyJWT's HS256 minimum recommended key length.
    JWT_SECRET_KEY = "unit-test-jwt-secret-key-at-least-32-bytes"
    JWT_EXPIRATION_HOURS = 1
    SUPABASE_URL = "https://test-project.supabase.co"
    SUPABASE_SERVICE_KEY = "test-service-key"
    SUPABASE_BUCKET = "sightings-photos"
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024


@pytest.fixture()
def app():
    """Provide a fresh Flask application with clean database tables per test."""
    application = create_app(TestConfig)
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """Provide a Flask test client bound to the isolated test app."""
    return app.test_client()


@pytest.fixture()
def create_user(app):
    """Factory fixture that inserts a ``User`` directly into the test DB."""

    def _create_user(
        name: str = "Test User",
        email: str = "user@bearware.ro",
        password: str = "password123",
        role: str = "user",
    ) -> User:
        user = User(
            name=name,
            email=email.strip().lower(),
            password_hash=hash_password(password),
            role=role,
        )
        db.session.add(user)
        db.session.commit()
        return user

    return _create_user


@pytest.fixture()
def auth_headers(app):
    """Helper fixture returning ``Authorization: Bearer <token>`` for a user."""

    def _auth_headers(user: User) -> dict[str, str]:
        token = create_access_token(user)
        return {"Authorization": f"Bearer {token}"}

    return _auth_headers
