"""Entry point and application factory for the BearWare REST API.

Run locally from the ``backend/`` directory with the virtual environment active:
    python app.py
"""

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from config import Config
from extensions import cors, db
from routes import register_blueprints


def _register_error_handlers(app: Flask) -> None:
    """Ensure API clients always receive JSON error responses instead of HTML."""

    @app.errorhandler(413)
    def handle_request_entity_too_large(_error):
        return jsonify({"error": "Uploaded file exceeds the 5 MB limit."}), 413

    @app.errorhandler(HTTPException)
    def handle_http_exception(error: HTTPException):
        return jsonify({"error": error.description}), error.code or 500

    @app.errorhandler(Exception)
    def handle_unexpected_exception(error: Exception):
        # Surface details in debug mode only; keep production errors generic.
        if app.debug:
            return jsonify({"error": f"Internal server error: {error}"}), 500
        return jsonify({"error": "Internal server error."}), 500


def create_app(config_class: type[Config] = Config) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError(
            "DATABASE_URL is not configured. Check your backend/.env file."
        )

    # Initialize Flask extensions.
    db.init_app(app)
    cors.init_app(
        app,
        resources={r"/*": {"origins": app.config.get("CORS_ORIGINS", "*")}},
    )

    # Register API blueprints and global JSON error handlers.
    register_blueprints(app)
    _register_error_handlers(app)

    return app


if __name__ == "__main__":
    app = create_app()
    # Bind to 0.0.0.0 so the server is reachable from Windows when run in WSL.
    app.run(host="0.0.0.0", port=5000, debug=True)
