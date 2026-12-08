"""Sightings and moderation routes (Tasks T9, T10, T11)."""

from flask import Blueprint, jsonify

from auth_utils import moderator_required, token_required

sightings_bp = Blueprint("sightings", __name__)


@sightings_bp.get("/sightings")
def list_approved_sightings():
    """Return approved sightings, optionally filtered by ``type`` and ``days``.

    Public endpoint used by the ArcGIS map and safe-routing buffer generator.

    TODO (Task T9):
        - Query ``Sighting`` where ``status == "approved"``.
        - Optional query param ``type``: ``"bear"`` or ``"track"``.
        - Optional query param ``days``: integer (e.g., 7 or 30) filtering
          ``observed_at >= now - timedelta(days=days)``.
        - Return ``200 OK`` with JSON list of ``sighting.to_dict()``.
    """
    return jsonify({"message": "GET /sightings is not implemented yet (Task T9)."}), 501


@sightings_bp.post("/sightings")
@token_required
def create_sighting():
    """Submit a new bear or track sighting (with optional photo upload).

    Protected endpoint (authenticated users only; ``g.current_user`` is set).

    TODO (Tasks T9 & T10):
        - Read fields from ``request.form`` (multipart/form-data) or JSON:
          ``type`` (``bear``/``track``), ``latitude``, ``longitude``,
          ``observed_at``, ``description``.
        - If a ``photo`` file is present in ``request.files``, upload it via
          ``storage_utils.upload_photo_to_supabase`` and store ``photo_url``.
        - Persist ``Sighting`` with ``user_id=g.current_user.id`` and
          ``status="pending"``.
        - Return ``201 Created`` with ``sighting.to_dict()``.
    """
    return (
        jsonify({"message": "POST /sightings is not implemented yet (Tasks T9/T10)."}),
        501,
    )


@sightings_bp.get("/sightings/mine")
@token_required
def list_my_sightings():
    """Return all sightings submitted by the currently authenticated user.

    TODO (Task T9):
        - Query ``Sighting`` where ``user_id == g.current_user.id``, ordered by
          ``created_at DESC``.
        - Return ``200 OK`` with JSON list including current moderation status.
    """
    return (
        jsonify({"message": "GET /sightings/mine is not implemented yet (Task T9)."}),
        501,
    )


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
