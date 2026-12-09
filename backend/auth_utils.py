"""Authentication and authorization utilities (bcrypt + JWT).

Provides password hashing/verification, JWT issuance/decoding, and route
decorators enforcing authenticated user and moderator access levels.
"""

from datetime import datetime, timedelta, timezone
from functools import wraps

import bcrypt
import jwt
from flask import current_app, g, jsonify, request

from extensions import db
from models import User


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt with a random salt.

    Note:
        bcrypt enforces a 72-byte UTF-8 input limit; callers should validate
        password length before hashing.
    """
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Return True if ``plain_password`` matches the stored bcrypt hash."""
    password_bytes = plain_password.encode("utf-8")
    # bcrypt 5.x raises ValueError for inputs longer than 72 bytes instead of
    # truncating, so treat oversized login inputs as an invalid password.
    if len(password_bytes) > 72:
        return False
    return bcrypt.checkpw(password_bytes, password_hash.encode("utf-8"))


def create_access_token(user: User) -> str:
    """Generate a signed JWT access token for the given user.

    Note:
        PyJWT 2.10+ enforces that the ``sub`` (subject) claim is a string, so
        the integer ``user.id`` is explicitly stringified.
    """
    secret = current_app.config.get("JWT_SECRET_KEY", "")
    if not secret:
        raise RuntimeError("JWT_SECRET_KEY must be set in backend/.env.")

    now = datetime.now(timezone.utc)
    expiration = now + timedelta(
        hours=current_app.config.get("JWT_EXPIRATION_HOURS", 24)
    )
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "iat": now,
        "exp": expiration,
    }
    return jwt.encode(
        payload,
        secret,
        algorithm=current_app.config.get("JWT_ALGORITHM", "HS256"),
    )


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token, returning its claims payload.

    Raises:
        jwt.ExpiredSignatureError: If the token has expired.
        jwt.InvalidTokenError: If the signature or structure is invalid.
    """
    secret = current_app.config.get("JWT_SECRET_KEY", "")
    return jwt.decode(
        token,
        secret,
        algorithms=[current_app.config.get("JWT_ALGORITHM", "HS256")],
    )


def _extract_bearer_token() -> str | None:
    """Extract the raw token from the ``Authorization: Bearer <token>`` header."""
    auth_header = request.headers.get("Authorization", "").strip()
    if not auth_header:
        return None

    parts = auth_header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1]


def token_required(view_func):
    """Protect a route so only requests with a valid JWT are allowed.

    On success, attaches the authenticated ``User`` instance to
    ``flask.g.current_user`` for downstream handlers.
    """

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        token = _extract_bearer_token()
        if not token:
            return (
                jsonify({"error": "Missing or invalid Authorization Bearer token."}),
                401,
            )

        try:
            payload = decode_access_token(token)
            user_id = int(payload["sub"])
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Access token has expired."}), 401
        except (jwt.InvalidTokenError, KeyError, ValueError):
            return jsonify({"error": "Invalid access token."}), 401

        user = db.session.get(User, user_id)
        if user is None:
            return jsonify({"error": "Authenticated user no longer exists."}), 401

        g.current_user = user
        return view_func(*args, **kwargs)

    return wrapped


def moderator_required(view_func):
    """Protect a route so only authenticated users with role ``moderator`` pass."""

    @wraps(view_func)
    @token_required
    def wrapped(*args, **kwargs):
        if g.current_user.role != "moderator":
            return jsonify({"error": "Moderator privileges required."}), 403
        return view_func(*args, **kwargs)

    return wrapped
