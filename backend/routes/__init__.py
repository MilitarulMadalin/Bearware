"""Route blueprint registration for the BearWare API."""

from flask import Flask

from routes.auth import auth_bp
from routes.health import health_bp
from routes.sightings import sightings_bp
from routes.stats import stats_bp


def register_blueprints(app: Flask) -> None:
    """Attach all API blueprints to the Flask application instance."""
    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(sightings_bp)
    app.register_blueprint(stats_bp)
