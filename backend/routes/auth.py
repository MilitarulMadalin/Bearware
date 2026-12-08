"""Authentication routes (Task T8): user registration and JWT login."""

import re

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import IntegrityError

from auth_utils import create_access_token, hash_password, verify_password
from extensions import db
from models import User

auth_bp = Blueprint("auth", __name__)

# Pragmatic email syntax check; avoids accepting whitespace or missing domains.
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES = 72  # Hard limit enforced by bcrypt 5.x


@auth_bp.post("/register")
def register():
    """Register a new user account with a bcrypt-hashed password.

    Expected JSON body:
        {
            "name": "Ion Popescu",
            "email": "ion@example.com",
            "password": "secretpassword"
        }

    Returns:
        201 Created with the newly created user profile (excluding password).
        400 Bad Request on missing/invalid fields.
        409 Conflict if the email address is already registered.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be valid JSON."}), 400

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")

    if not isinstance(name, str) or not name.strip():
        return jsonify({"error": "Field 'name' is required."}), 400
    name = name.strip()
    if len(name) > 100:
        return jsonify({"error": "Field 'name' must be at most 100 characters."}), 400

    if not isinstance(email, str) or not email.strip():
        return jsonify({"error": "Field 'email' is required."}), 400
    email = email.strip().lower()
    if len(email) > 150 or not EMAIL_REGEX.match(email):
        return jsonify({"error": "Field 'email' must be a valid email address."}), 400

    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        return (
            jsonify(
                {
                    "error": (
                        f"Field 'password' must be at least {MIN_PASSWORD_LENGTH} characters."
                    )
                }
            ),
            400,
        )
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return (
            jsonify(
                {
                    "error": (
                        f"Field 'password' must be at most {MAX_PASSWORD_BYTES} bytes."
                    )
                }
            ),
            400,
        )

    # Check whether an account with this email already exists before hashing.
    existing_user = User.query.filter_by(email=email).first()
    if existing_user is not None:
        return jsonify({"error": "An account with this email already exists."}), 409

    # Always assign the standard "user" role on self-registration so callers
    # cannot escalate privileges by passing a "role" field in the payload.
    new_user = User(
        name=name,
        email=email,
        password_hash=hash_password(password),
        role="user",
    )

    try:
        db.session.add(new_user)
        db.session.commit()
    except IntegrityError:
        # Handle concurrent registrations for the same email gracefully.
        db.session.rollback()
        return jsonify({"error": "An account with this email already exists."}), 409

    return (
        jsonify(
            {
                "message": "Account created successfully.",
                "user": new_user.to_dict(),
            }
        ),
        201,
    )


@auth_bp.post("/login")
def login():
    """Authenticate an existing user and return a signed JWT access token.

    Expected JSON body:
        {
            "email": "ion@example.com",
            "password": "secretpassword"
        }

    Returns:
        200 OK with ``{ "token": "<jwt>", "user": { ... } }``.
        400 Bad Request if required fields are missing.
        401 Unauthorized if credentials are invalid.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be valid JSON."}), 400

    email = data.get("email")
    password = data.get("password")

    if not isinstance(email, str) or not email.strip() or not isinstance(password, str) or not password:
        return jsonify({"error": "Fields 'email' and 'password' are required."}), 400

    email = email.strip().lower()
    user = User.query.filter_by(email=email).first()

    # Use a single generic error message whether the email is unknown or the
    # password is wrong to prevent account enumeration.
    if user is None or not verify_password(password, user.password_hash):
        return jsonify({"error": "Invalid email or password."}), 401

    token = create_access_token(user)
    return jsonify({"token": token, "user": user.to_dict()}), 200
