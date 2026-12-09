"""Statistics routes (Task T12): aggregated sighting metrics for moderators."""

from flask import Blueprint, jsonify

from auth_utils import moderator_required

stats_bp = Blueprint("stats", __name__)


@stats_bp.get("/stats")
@moderator_required
def get_stats():
    """Return aggregated counts of approved sightings by month and geographic zone.

    TODO (Task T12):
        - Aggregate approved ``Sighting`` records using SQL queries (no extra
          stats table needed per the technical documentation):
            * Totals by sighting type (``bear`` vs ``track``).
            * Monthly counts (e.g., ``DATE_TRUNC('month', observed_at)``).
            * Spatial/zone grouping (e.g., rounded lat/lon grid cells or regions).
        - Return ``200 OK`` with JSON structured for the Chart.js dashboard.
    """
    return jsonify({"message": "GET /stats is not implemented yet (Task T12)."}), 501
