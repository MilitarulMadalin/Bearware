"""Application configuration loaded from environment variables.

Reads settings from ``backend/.env`` via ``python-dotenv`` and exposes them
through the ``Config`` class used by the Flask application factory.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Resolve and load the .env file located in the backend directory regardless
# of the current working directory from which Flask is launched.
BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR / ".env")


def _normalize_database_url(raw_url: str) -> str:
    """Ensure the PostgreSQL URI uses the ``postgresql://`` scheme.

    SQLAlchemy 2.x rejects the legacy ``postgres://`` prefix, so this helper
    normalizes it transparently while leaving valid URIs unchanged.
    """
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql://", 1)
    return raw_url


class Config:
    """Default Flask configuration for the BearWare backend API."""

    # Database (Supabase PostgreSQL via psycopg2 + SQLAlchemy)
    SQLALCHEMY_DATABASE_URI: str = _normalize_database_url(
        os.getenv("DATABASE_URL", "")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False
    # Recycle/validate pooled connections before use so Supabase pooler drops
    # do not cause unexpected operational errors on idle workers.
    SQLALCHEMY_ENGINE_OPTIONS: dict = {
        "pool_pre_ping": True,
    }

    # Authentication (JWT)
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = int(os.getenv("JWT_EXPIRATION_HOURS", "24"))

    # Supabase Storage (Sighting Photos)
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_SERVICE_KEY: str = os.getenv("SUPABASE_SERVICE_KEY", "")
    SUPABASE_BUCKET: str = os.getenv("SUPABASE_BUCKET", "sightings-photos")

    # Upload Constraints (max 5 MB, JPG/PNG only)
    MAX_CONTENT_LENGTH: int = 5 * 1024 * 1024
    ALLOWED_PHOTO_EXTENSIONS: set[str] = {"jpg", "jpeg", "png"}
    ALLOWED_PHOTO_MIME_TYPES: set[str] = {"image/jpeg", "image/png"}

    # CORS
    # Defaults to "*" for local frontend development; restrict to the deployed
    # frontend origin in production via the CORS_ORIGINS environment variable.
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "*")
