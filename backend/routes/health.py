"""Diagnostic health-check endpoint for verifying backend setup.

Checks PostgreSQL connectivity, presence of the expected schema tables
(``users``, ``sightings``, ``validations``), and optionally Supabase Storage
bucket reachability.
"""

from flask import Blueprint, jsonify, request
from sqlalchemy import inspect, text

from extensions import db
from storage_utils import check_storage_bucket

health_bp = Blueprint("health", __name__)

EXPECTED_TABLES = {"users", "sightings", "validations"}


@health_bp.get("/health")
def health_check():
    """Return service health status for Flask, Supabase DB, and Storage.

    Query parameters:
        check_storage (str): Set to ``"true"`` to also verify Supabase Storage
            bucket connectivity.
    """
    report = {
        "status": "ok",
        "database": {"connected": False, "missing_tables": []},
    }
    http_status = 200

    # Verify PostgreSQL connection and check that required tables exist.
    try:
        db.session.execute(text("SELECT 1"))
        existing_tables = set(inspect(db.engine).get_table_names())
        missing = sorted(EXPECTED_TABLES - existing_tables)
        report["database"] = {
            "connected": True,
            "missing_tables": missing,
        }
        if missing:
            report["status"] = "degraded"
    except Exception as exc:
        report["status"] = "error"
        report["database"]["error"] = str(exc)
        http_status = 503

    # Optional Supabase Storage bucket check (e.g., GET /health?check_storage=true).
    if request.args.get("check_storage", "").lower() == "true":
        storage_ok, storage_msg = check_storage_bucket()
        report["storage"] = {
            "connected": storage_ok,
            "detail": storage_msg,
        }
        if not storage_ok:
            report["status"] = "degraded" if http_status == 200 else "error"

    return jsonify(report), http_status
