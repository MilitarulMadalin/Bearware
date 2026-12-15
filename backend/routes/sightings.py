"""Sightings and moderation routes (Tasks T9, T10, T11)."""

from datetime import datetime, timedelta, timezone
import math

from flask import Blueprint, g, jsonify, request

from auth_utils import moderator_required, token_required
from extensions import db
from models import Sighting
from storage_utils import upload_photo_to_supabase

sightings_bp = Blueprint("sightings", __name__)

ALLOWED_SIGHTING_TYPES = {"bear", "track"}
MAX_DESCRIPTION_LENGTH = 500


def _parse_coordinate(
    raw_value, field_name: str, min_val: float, max_val: float
) -> tuple[float | None, str | None]:
    """Parse and range-check a WGS84 latitude or longitude value."""
    if raw_value is None or isinstance(raw_value, bool):
        return None, f"Field '{field_name}' is required."

    if isinstance(raw_value, str):
        raw_value = raw_value.strip()
        if not raw_value:
            return None, f"Field '{field_name}' is required."

    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        return None, f"Field '{field_name}' must be a valid number."

    if not math.isfinite(value) or not (min_val <= value <= max_val):
        return (
            None,
            f"Field '{field_name}' must be between {min_val} and {max_val}.",
        )

    return value, None


def _parse_observed_at(raw_value) -> tuple[datetime | None, str | None]:
    """Parse an ISO-8601 observation timestamp into a UTC-aware ``datetime``.

    Handles trailing ``Z`` (not supported natively by ``fromisoformat`` in
    Python 3.10) and naive timestamps produced by HTML ``datetime-local`` inputs.
    """
    if not isinstance(raw_value, str) or not raw_value.strip():
        return None, "Field 'observed_at' is required (ISO-8601 timestamp)."

    normalized = raw_value.strip()
    if normalized.endswith(("Z", "z")):
        normalized = normalized[:-1] + "+00:00"

    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return (
            None,
            "Field 'observed_at' must be a valid ISO-8601 date/time (e.g. 2026-12-15T10:30:00Z).",
        )

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc), None
    return parsed.astimezone(timezone.utc), None


@sightings_bp.get("/sightings")
def list_approved_sightings():
    """Return approved sightings, optionally filtered by ``type`` and ``days``.

    Public endpoint used by the ArcGIS map and safe-routing buffer generator.

    Query parameters:
        type (str, optional): ``"bear"`` or ``"track"``. Empty/omitted returns all.
        days (int, optional): Positive integer (e.g. ``7`` or ``30``) returning
            sightings observed within the last ``days`` days.

    Returns:
        200 OK with a JSON array of approved sightings ordered newest first.
        400 Bad Request if ``type`` or ``days`` is invalid.
    """
    query = Sighting.query.filter(Sighting.status == "approved")

    sighting_type = request.args.get("type", "").strip().lower()
    if sighting_type:
        if sighting_type not in ALLOWED_SIGHTING_TYPES:
            return (
                jsonify({"error": "Query parameter 'type' must be 'bear' or 'track'."}),
                400,
            )
        query = query.filter(Sighting.type == sighting_type)

    days_raw = request.args.get("days", "").strip()
    if days_raw:
        try:
            days = int(days_raw)
        except ValueError:
            return (
                jsonify(
                    {"error": "Query parameter 'days' must be a positive integer."}
                ),
                400,
            )
        if days <= 0:
            return (
                jsonify(
                    {"error": "Query parameter 'days' must be a positive integer."}
                ),
                400,
            )
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        query = query.filter(Sighting.observed_at >= cutoff)

    sightings = query.order_by(Sighting.observed_at.desc(), Sighting.id.desc()).all()
    return jsonify([sighting.to_dict() for sighting in sightings]), 200


@sightings_bp.post("/sightings")
@token_required
def create_sighting():
    """Submit a new bear or track sighting with optional photo upload (T9 & T10).

    Accepts either ``multipart/form-data`` (fields + optional ``photo`` file)
    or ``application/json`` (fields only).

    Required fields:
        - ``type``: ``"bear"`` or ``"track"``
        - ``latitude``: float in ``[-90, 90]``
        - ``longitude``: float in ``[-180, 180]``
        - ``observed_at``: ISO-8601 timestamp

    Optional fields:
        - ``description``: string up to 500 characters
        - ``photo`` (multipart file): JPG or PNG image up to 5 MB

    Returns:
        201 Created with ``{ "message": "...", "sighting": { ... } }``.
        400 Bad Request on invalid fields or invalid photo.
        502 Bad Gateway if Supabase Storage upload fails.
    """
    if request.is_json:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"error": "Request body must be valid JSON."}), 400
        photo_file = None
    else:
        data = request.form
        photo_file = request.files.get("photo")

    # Validate all text and coordinate fields before uploading any photo so
    # invalid requests never leave orphaned files in Supabase Storage.
    raw_type = data.get("type")
    if not isinstance(raw_type, str) or raw_type.strip().lower() not in ALLOWED_SIGHTING_TYPES:
        return jsonify({"error": "Field 'type' must be 'bear' or 'track'."}), 400
    sighting_type = raw_type.strip().lower()

    latitude, lat_error = _parse_coordinate(
        data.get("latitude"), "latitude", -90.0, 90.0
    )
    if lat_error:
        return jsonify({"error": lat_error}), 400

    longitude, lon_error = _parse_coordinate(
        data.get("longitude"), "longitude", -180.0, 180.0
    )
    if lon_error:
        return jsonify({"error": lon_error}), 400

    observed_at, date_error = _parse_observed_at(data.get("observed_at"))
    if date_error:
        return jsonify({"error": date_error}), 400

    raw_description = data.get("description")
    description = None
    if raw_description is not None:
        if not isinstance(raw_description, str):
            return jsonify({"error": "Field 'description' must be a string."}), 400
        cleaned = raw_description.strip()
        if len(cleaned) > MAX_DESCRIPTION_LENGTH:
            return (
                jsonify(
                    {
                        "error": (
                            f"Field 'description' must be at most {MAX_DESCRIPTION_LENGTH} characters."
                        )
                    }
                ),
                400,
            )
        description = cleaned or None

    # Upload optional sighting photo to Supabase Storage
    photo_url = None
    if photo_file is not None and photo_file.filename:
        try:
            photo_url = upload_photo_to_supabase(photo_file)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception:
            return jsonify({"error": "Failed to upload photo to storage."}), 502

    # Persist sighting as "pending" under the authenticated user's account.
    new_sighting = Sighting(
        user_id=g.current_user.id,
        type=sighting_type,
        latitude=latitude,
        longitude=longitude,
        observed_at=observed_at,
        description=description,
        photo_url=photo_url,
        status="pending",
    )
    db.session.add(new_sighting)
    db.session.commit()

    return (
        jsonify(
            {
                "message": "Sighting reported successfully.",
                "sighting": new_sighting.to_dict(),
            }
        ),
        201,
    )


@sightings_bp.get("/sightings/mine")
@token_required
def list_my_sightings():
    """Return all sightings submitted by the currently authenticated user.

    Includes pending, approved, and rejected sightings so reporters can track
    the moderation status of their submissions.
    """
    sightings = (
        Sighting.query.filter_by(user_id=g.current_user.id)
        .order_by(Sighting.created_at.desc(), Sighting.id.desc())
        .all()
    )
    return jsonify([sighting.to_dict() for sighting in sightings]), 200


@sightings_bp.get("/sightings/pending")
@moderator_required
def list_pending_sightings():
    """Return all sightings awaiting moderation review.

    TODO (Task T11):
        - Query ``Sighting`` where ``status == "pending"``, ordered by
          ``created_at ASC``.
        - Return ``200 OK`` with JSON list of pending sightings.
    """
    return (
        jsonify(
            {"message": "GET /sightings/pending is not implemented yet (Task T11)."}
        ),
        501,
    )


@sightings_bp.patch("/sightings/<int:sighting_id>/validate")
@moderator_required
def validate_sighting(sighting_id: int):
    """Approve or reject a sighting and log the decision in ``validations``.

    TODO (Task T11):
        - Parse JSON body: ``{ "decision": "approved" | "rejected", "comment": "..." }``.
        - Verify sighting exists (404 otherwise) and update ``sighting.status``.
        - Insert a ``Validation`` row with ``moderator_id=g.current_user.id``.
        - Commit atomically and return ``200 OK`` with updated sighting + validation.
    """
    return (
        jsonify(
            {
                "message": (
                    f"PATCH /sightings/{sighting_id}/validate is not implemented yet (Task T11)."
                )
            }
        ),
        501,
    )
