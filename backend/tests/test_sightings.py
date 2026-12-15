"""Tests for Tasks T9 and T10: sightings CRUD, filtering, and photo upload."""

from datetime import datetime, timedelta, timezone
from io import BytesIO
from unittest.mock import patch

import pytest

from extensions import db
from models import Sighting


def _insert_sighting(
    user_id: int,
    sighting_type: str = "bear",
    latitude: float = 45.595,
    longitude: float = 25.555,
    observed_at: datetime | None = None,
    description: str | None = "Observed near trail",
    photo_url: str | None = None,
    status: str = "approved",
) -> Sighting:
    """Insert a ``Sighting`` directly into the test DB for query/filter tests."""
    sighting = Sighting(
        user_id=user_id,
        type=sighting_type,
        latitude=latitude,
        longitude=longitude,
        observed_at=observed_at or datetime.now(timezone.utc),
        description=description,
        photo_url=photo_url,
        status=status,
    )
    db.session.add(sighting)
    db.session.commit()
    return sighting


# ---------------------------------------------------------------------------
# POST /sightings tests (T9 + T10)
# ---------------------------------------------------------------------------


def test_create_sighting_requires_authentication(client):
    """Unauthenticated callers cannot report sightings (401)."""
    response = client.post(
        "/sightings",
        json={
            "type": "bear",
            "latitude": 45.5,
            "longitude": 25.5,
            "observed_at": "2026-12-15T10:00:00Z",
        },
    )
    assert response.status_code == 401


def test_create_sighting_json_without_photo_success(
    client, create_user, auth_headers
):
    """Authenticated user can report a sighting via JSON; saved as pending."""
    user = create_user(email="reporter@bearware.ro")

    response = client.post(
        "/sightings",
        headers=auth_headers(user),
        json={
            "type": "  BEAR ",
            "latitude": 45.5951,
            "longitude": 25.5552,
            "observed_at": "2026-12-15T10:30:00Z",
            "description": "  Adult brown bear crossing the path.  ",
            # Attempted overrides that must be ignored by the server.
            "status": "approved",
            "user_id": 9999,
        },
    )
    data = response.get_json()

    assert response.status_code == 201
    sighting = data["sighting"]
    assert sighting["user_id"] == user.id
    assert sighting["type"] == "bear"
    assert sighting["latitude"] == 45.5951
    assert sighting["longitude"] == 25.5552
    assert sighting["description"] == "Adult brown bear crossing the path."
    assert sighting["photo_url"] is None
    assert sighting["status"] == "pending"

    assert Sighting.query.count() == 1


def test_create_sighting_multipart_with_photo_uploads_and_saves_url(
    client, create_user, auth_headers
):
    """Multipart upload sends photo to Supabase Storage and stores photo_url."""
    user = create_user(email="photo@bearware.ro")
    expected_url = (
        "https://test-project.supabase.co/storage/v1/object/public/"
        "sightings-photos/sightings/abc123.jpg"
    )

    with patch(
        "routes.sightings.upload_photo_to_supabase", return_value=expected_url
    ) as mock_upload:
        response = client.post(
            "/sightings",
            headers=auth_headers(user),
            content_type="multipart/form-data",
            data={
                "type": "track",
                "latitude": "45.612",
                "longitude": "25.498",
                "observed_at": "2026-12-15T09:15",  # HTML datetime-local format
                "description": "Fresh paw prints in mud.",
                "photo": (BytesIO(b"fake-jpg-bytes"), "tracks.jpg", "image/jpeg"),
            },
        )

    assert response.status_code == 201
    mock_upload.assert_called_once()

    sighting_data = response.get_json()["sighting"]
    assert sighting_data["type"] == "track"
    assert sighting_data["photo_url"] == expected_url
    assert sighting_data["status"] == "pending"

    saved = db.session.get(Sighting, sighting_data["id"])
    assert saved is not None
    assert saved.photo_url == expected_url


def test_create_sighting_multipart_with_empty_file_input_skips_upload(
    client, create_user, auth_headers
):
    """Empty browser file inputs (filename='') should be treated as no photo."""
    user = create_user(email="nophoto@bearware.ro")

    with patch("routes.sightings.upload_photo_to_supabase") as mock_upload:
        response = client.post(
            "/sightings",
            headers=auth_headers(user),
            content_type="multipart/form-data",
            data={
                "type": "bear",
                "latitude": "45.5",
                "longitude": "25.5",
                "observed_at": "2026-12-15T10:00:00+02:00",
                "photo": (BytesIO(b""), "", "application/octet-stream"),
            },
        )

    assert response.status_code == 201
    mock_upload.assert_not_called()
    assert response.get_json()["sighting"]["photo_url"] is None


def test_create_sighting_invalid_photo_returns_400_and_does_not_save(
    client, create_user, auth_headers
):
    """Invalid photo extension/MIME returns 400 and does not persist sighting."""
    user = create_user(email="badphoto@bearware.ro")

    response = client.post(
        "/sightings",
        headers=auth_headers(user),
        content_type="multipart/form-data",
        data={
            "type": "bear",
            "latitude": "45.5",
            "longitude": "25.5",
            "observed_at": "2026-12-15T10:00:00Z",
            "photo": (BytesIO(b"GIF89a"), "bear.gif", "image/gif"),
        },
    )

    assert response.status_code == 400
    assert "jpg and png" in response.get_json()["error"].lower()
    assert Sighting.query.count() == 0


def test_create_sighting_storage_failure_returns_502_and_does_not_save(
    client, create_user, auth_headers
):
    """A Supabase Storage error returns 502 and leaves the DB untouched."""
    user = create_user(email="storagefail@bearware.ro")

    with patch(
        "routes.sightings.upload_photo_to_supabase",
        side_effect=RuntimeError("Supabase unreachable"),
    ):
        response = client.post(
            "/sightings",
            headers=auth_headers(user),
            content_type="multipart/form-data",
            data={
                "type": "bear",
                "latitude": "45.5",
                "longitude": "25.5",
                "observed_at": "2026-12-15T10:00:00Z",
                "photo": (BytesIO(b"img-bytes"), "bear.jpg", "image/jpeg"),
            },
        )

    assert response.status_code == 502
    assert Sighting.query.count() == 0


@pytest.mark.parametrize(
    "payload",
    [
        {"type": "wolf", "latitude": 45.5, "longitude": 25.5, "observed_at": "2026-12-15T10:00:00Z"},
        {"latitude": 45.5, "longitude": 25.5, "observed_at": "2026-12-15T10:00:00Z"},
        {"type": "bear", "latitude": 95.0, "longitude": 25.5, "observed_at": "2026-12-15T10:00:00Z"},
        {"type": "bear", "latitude": -91.0, "longitude": 25.5, "observed_at": "2026-12-15T10:00:00Z"},
        {"type": "bear", "latitude": 45.5, "longitude": 181.0, "observed_at": "2026-12-15T10:00:00Z"},
        {"type": "bear", "latitude": "abc", "longitude": 25.5, "observed_at": "2026-12-15T10:00:00Z"},
        {"type": "bear", "latitude": True, "longitude": 25.5, "observed_at": "2026-12-15T10:00:00Z"},
        {"type": "bear", "latitude": 45.5, "longitude": 25.5, "observed_at": "not-a-date"},
        {"type": "bear", "latitude": 45.5, "longitude": 25.5},
        {
            "type": "bear",
            "latitude": 45.5,
            "longitude": 25.5,
            "observed_at": "2026-12-15T10:00:00Z",
            "description": "x" * 501,
        },
    ],
)
def test_create_sighting_validation_errors_return_400(
    client, create_user, auth_headers, payload
):
    """Invalid sighting payloads must be rejected with 400 Bad Request."""
    user = create_user(email="val@bearware.ro")
    response = client.post("/sightings", headers=auth_headers(user), json=payload)

    assert response.status_code == 400
    assert "error" in response.get_json()
    assert Sighting.query.count() == 0


def test_create_sighting_invalid_fields_do_not_upload_photo(
    client, create_user, auth_headers
):
    """Validation must run before uploading photos so no orphan files occur."""
    user = create_user(email="no-orphan@bearware.ro")

    with patch("routes.sightings.upload_photo_to_supabase") as mock_upload:
        response = client.post(
            "/sightings",
            headers=auth_headers(user),
            content_type="multipart/form-data",
            data={
                "type": "bear",
                "latitude": "999",  # Invalid latitude
                "longitude": "25.5",
                "observed_at": "2026-12-15T10:00:00Z",
                "photo": (BytesIO(b"img-bytes"), "bear.jpg", "image/jpeg"),
            },
        )

    assert response.status_code == 400
    mock_upload.assert_not_called()


# ---------------------------------------------------------------------------
# GET /sightings tests (T9 public map + filters)
# ---------------------------------------------------------------------------


def test_list_approved_sightings_excludes_pending_and_rejected(client, create_user):
    """GET /sightings is public and returns only approved sightings."""
    user = create_user(email="public@bearware.ro")
    now = datetime.now(timezone.utc)

    approved = _insert_sighting(user.id, sighting_type="bear", observed_at=now, status="approved")
    _insert_sighting(user.id, sighting_type="bear", observed_at=now, status="pending")
    _insert_sighting(user.id, sighting_type="track", observed_at=now, status="rejected")

    response = client.get("/sightings")
    data = response.get_json()

    assert response.status_code == 200
    assert len(data) == 1
    assert data[0]["id"] == approved.id
    assert data[0]["status"] == "approved"


def test_list_approved_sightings_filters_by_type_and_days(client, create_user):
    """GET /sightings filters accurately by type (bear/track) and days (7/30)."""
    user = create_user(email="filters@bearware.ro")
    now = datetime.now(timezone.utc)

    bear_2d = _insert_sighting(
        user.id, sighting_type="bear", observed_at=now - timedelta(days=2), status="approved"
    )
    track_5d = _insert_sighting(
        user.id, sighting_type="track", observed_at=now - timedelta(days=5), status="approved"
    )
    bear_20d = _insert_sighting(
        user.id, sighting_type="bear", observed_at=now - timedelta(days=20), status="approved"
    )
    bear_45d = _insert_sighting(
        user.id, sighting_type="bear", observed_at=now - timedelta(days=45), status="approved"
    )

    # Empty query params (?type=&days=) should behave like no filter.
    all_res = client.get("/sightings?type=&days=")
    assert all_res.status_code == 200
    assert [s["id"] for s in all_res.get_json()] == [
        bear_2d.id,
        track_5d.id,
        bear_20d.id,
        bear_45d.id,
    ]

    # Filter by type=track
    track_res = client.get("/sightings?type=track")
    assert track_res.status_code == 200
    assert [s["id"] for s in track_res.get_json()] == [track_5d.id]

    # Filter by days=7
    week_res = client.get("/sightings?days=7")
    assert week_res.status_code == 200
    assert [s["id"] for s in week_res.get_json()] == [bear_2d.id, track_5d.id]

    # Filter by days=30
    month_res = client.get("/sightings?days=30")
    assert month_res.status_code == 200
    assert [s["id"] for s in month_res.get_json()] == [
        bear_2d.id,
        track_5d.id,
        bear_20d.id,
    ]

    # Combined filter: type=bear & days=30
    combo_res = client.get("/sightings?type=bear&days=30")
    assert combo_res.status_code == 200
    assert [s["id"] for s in combo_res.get_json()] == [bear_2d.id, bear_20d.id]


@pytest.mark.parametrize(
    "query_string",
    [
        "?type=invalid",
        "?days=0",
        "?days=-7",
        "?days=abc",
    ],
)
def test_list_approved_sightings_rejects_invalid_filters(client, query_string):
    """Invalid filter query parameters must return 400 Bad Request."""
    response = client.get(f"/sightings{query_string}")
    assert response.status_code == 400
    assert "error" in response.get_json()


# ---------------------------------------------------------------------------
# GET /sightings/mine tests (T9 user history)
# ---------------------------------------------------------------------------


def test_list_my_sightings_requires_auth(client):
    """GET /sightings/mine rejects unauthenticated requests with 401."""
    assert client.get("/sightings/mine").status_code == 401


def test_list_my_sightings_returns_only_current_users_submissions(
    client, create_user, auth_headers
):
    """GET /sightings/mine returns all statuses for current user only."""
    alice = create_user(email="alice@bearware.ro")
    bob = create_user(email="bob@bearware.ro")

    s_pending = _insert_sighting(alice.id, status="pending")
    s_approved = _insert_sighting(alice.id, status="approved")
    s_rejected = _insert_sighting(alice.id, status="rejected")
    _insert_sighting(bob.id, status="approved")  # Belongs to another user

    response = client.get("/sightings/mine", headers=auth_headers(alice))
    data = response.get_json()

    assert response.status_code == 200
    returned_ids = {s["id"] for s in data}
    assert returned_ids == {s_pending.id, s_approved.id, s_rejected.id}
    assert {s["status"] for s in data} == {"pending", "approved", "rejected"}
