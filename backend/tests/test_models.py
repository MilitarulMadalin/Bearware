"""Tests for SQLAlchemy models, defaults, relationships, and serialization."""

from datetime import datetime, timezone

from extensions import db
from models import Sighting, Validation


def test_models_relationships_defaults_and_serialization(create_user):
    """Verify User -> Sighting -> Validation relationships and JSON serializers."""
    reporter = create_user(name="Hiker", email="hiker@bearware.ro", role="user")
    moderator = create_user(name="Mod", email="mod@bearware.ro", role="moderator")

    sighting = Sighting(
        user_id=reporter.id,
        type="bear",
        latitude=45.595,
        longitude=25.555,
        observed_at=datetime(2026, 12, 1, 10, 30, tzinfo=timezone.utc),
        description="Adult brown bear near forest trail.",
        photo_url="https://test-project.supabase.co/storage/v1/object/public/sightings-photos/a.jpg",
    )
    db.session.add(sighting)
    db.session.commit()

    # Default status for newly created sightings must be "pending".
    assert sighting.status == "pending"
    assert reporter.sightings.count() == 1
    assert sighting.user.id == reporter.id

    validation = Validation(
        sighting_id=sighting.id,
        moderator_id=moderator.id,
        decision="approved",
        comment="Clear photo, verified location.",
    )
    db.session.add(validation)
    db.session.commit()

    assert sighting.validations.count() == 1
    assert moderator.validations.count() == 1

    # Verify serializers expose expected fields and never leak password_hash.
    user_dict = reporter.to_dict()
    assert user_dict["email"] == "hiker@bearware.ro"
    assert "password_hash" not in user_dict

    sighting_dict = sighting.to_dict()
    assert sighting_dict["type"] == "bear"
    assert sighting_dict["status"] == "pending"
    assert sighting_dict["latitude"] == 45.595
    assert sighting_dict["longitude"] == 25.555
    assert sighting_dict["observed_at"] is not None

    validation_dict = validation.to_dict()
    assert validation_dict["decision"] == "approved"
    assert validation_dict["moderator_id"] == moderator.id
    assert validation_dict["sighting_id"] == sighting.id


def test_deleting_sighting_cascades_validations(create_user):
    """Deleting a sighting should also clean up its associated validations."""
    reporter = create_user(email="r@bearware.ro", role="user")
    moderator = create_user(email="m@bearware.ro", role="moderator")

    sighting = Sighting(
        user_id=reporter.id,
        type="track",
        latitude=45.5,
        longitude=25.5,
        observed_at=datetime.now(timezone.utc),
    )
    db.session.add(sighting)
    db.session.commit()

    validation = Validation(
        sighting_id=sighting.id,
        moderator_id=moderator.id,
        decision="rejected",
        comment="Blurry photo.",
    )
    db.session.add(validation)
    db.session.commit()

    db.session.delete(sighting)
    db.session.commit()

    assert Validation.query.count() == 0
