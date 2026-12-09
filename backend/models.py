"""SQLAlchemy ORM models matching the BearWare PostgreSQL schema.

Tables modeled:
- ``users``: registered accounts (standard users and moderators).
- ``sightings``: reported bear or track observations displayed on the map.
- ``validations``: moderation audit trail (approve/reject decisions).
"""

from datetime import datetime, timezone

from extensions import db


def _utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp for Python-side defaults."""
    return datetime.now(timezone.utc)


class User(db.Model):
    """Application user account stored in the ``users`` table."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    # Allowed values: "user" | "moderator"
    role = db.Column(db.String(20), nullable=False, default="user")
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utc_now
    )

    # 1:N relationships defined in the technical specification.
    sightings = db.relationship(
        "Sighting",
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    validations = db.relationship(
        "Validation",
        back_populates="moderator",
        lazy="dynamic",
    )

    def to_dict(self) -> dict:
        """Serialize public user fields (never exposes ``password_hash``)."""
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "role": self.role,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Sighting(db.Model):
    """Bear or track observation stored in the ``sightings`` table."""

    __tablename__ = "sightings"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # Allowed values: "bear" | "track"
    type = db.Column(db.String(10), nullable=False)
    # WGS84 geographic coordinates marked on the ArcGIS map.
    latitude = db.Column(db.Double, nullable=False)
    longitude = db.Column(db.Double, nullable=False)
    observed_at = db.Column(db.DateTime(timezone=True), nullable=False)
    description = db.Column(db.String(500), nullable=True)
    photo_url = db.Column(db.String(300), nullable=True)
    # Allowed values: "pending" | "approved" | "rejected"
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utc_now
    )

    user = db.relationship("User", back_populates="sightings")
    validations = db.relationship(
        "Validation",
        back_populates="sighting",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def to_dict(self) -> dict:
        """Serialize sighting fields into a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "user_id": self.user_id,
            "type": self.type,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "observed_at": self.observed_at.isoformat() if self.observed_at else None,
            "description": self.description,
            "photo_url": self.photo_url,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Validation(db.Model):
    """Moderator decision record stored in the ``validations`` table."""

    __tablename__ = "validations"

    id = db.Column(db.Integer, primary_key=True)
    sighting_id = db.Column(
        db.Integer, db.ForeignKey("sightings.id", ondelete="CASCADE"), nullable=False
    )
    moderator_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    # Allowed values: "approved" | "rejected"
    decision = db.Column(db.String(20), nullable=False)
    comment = db.Column(db.String(300), nullable=True)
    decided_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utc_now
    )

    sighting = db.relationship("Sighting", back_populates="validations")
    moderator = db.relationship("User", back_populates="validations")

    def to_dict(self) -> dict:
        """Serialize moderation decision fields into a JSON-compatible dict."""
        return {
            "id": self.id,
            "sighting_id": self.sighting_id,
            "moderator_id": self.moderator_id,
            "decision": self.decision,
            "comment": self.comment,
            "decided_at": self.decided_at.isoformat() if self.decided_at else None,
        }
