"""Shared Flask extensions and external service clients.

Extensions are instantiated here without binding to an application instance so
they can be initialized inside ``create_app()`` without circular imports.
"""

from typing import Optional

from flask import current_app
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from supabase import Client, create_client

db = SQLAlchemy()
cors = CORS()

_supabase_client: Optional[Client] = None


def get_supabase_client() -> Client:
    """Return a cached Supabase client configured with the service-role key.

    Using the server-side service key allows the Flask API to upload and manage
    sighting photos in Supabase Storage while keeping public uploads disabled.

    Raises:
        RuntimeError: If ``SUPABASE_URL`` or ``SUPABASE_SERVICE_KEY`` is missing.
    """
    global _supabase_client

    if _supabase_client is None:
        url = current_app.config.get("SUPABASE_URL", "")
        key = current_app.config.get("SUPABASE_SERVICE_KEY", "")
        if not url or not key:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_SERVICE_KEY must be set in backend/.env."
            )
        _supabase_client = create_client(url, key)

    return _supabase_client
