from functools import wraps
from flask import Blueprint, jsonify, request, current_app
from . import services
from .exceptions import (
    InsufficientStockError,
    ReservationNotFoundError,
    InvalidReservationStateError,
)

events_bp = Blueprint("events", __name__, url_prefix="/events")
reservations_bp = Blueprint("reservations", __name__, url_prefix="/reservations")


def require_internal_key(f):
    """Middleware: only Sales Service (with shared secret) can mutate stock."""
    @wraps(f)
    def decorated(*args, **kwargs):
        key = request.headers.get("X-Internal-Key")
        if key != current_app.config["INTERNAL_API_KEY"]:
            return jsonify({"error": "Unauthorized"}), 401
        return f(*args, **kwargs)
    return decorated


# ── Events ────────────────────────────────────────────────────────────────────

@events_bp.get("/")
def list_events():
    return jsonify(services.list_events())


@events_bp.get("/<int:event_id>")
def get_event(event_id):
    return jsonify(services.get_event(event_id))


@events_bp.post("/<int:event_id>/reserve")
@require_internal_key
def reserve(event_id):
    data = request.get_json(silent=True) or {}
    reservation_id = data.get("reservation_id")
    quantity = data.get("quantity", 1)

    if not reservation_id:
        return jsonify({"error": "reservation_id is required"}), 400
    if not isinstance(quantity, int) or quantity < 1:
        return jsonify({"error": "quantity must be a positive integer"}), 400

    try:
        result = services.reserve_tickets(event_id, reservation_id, quantity)
        return jsonify(result), 201
    except InsufficientStockError as e:
        return jsonify({"error": str(e)}), 409


# ── Reservations ──────────────────────────────────────────────────────────────

@reservations_bp.get("/<string:reservation_id>")
@require_internal_key
def get_reservation(reservation_id):
    try:
        from .models import Reservation
        r = Reservation.query.get_or_404(reservation_id)
        return jsonify(r.to_dict())
    except Exception:
        return jsonify({"error": "Not found"}), 404


@reservations_bp.post("/<string:reservation_id>/confirm")
@require_internal_key
def confirm(reservation_id):
    try:
        result = services.confirm_reservation(reservation_id)
        return jsonify(result)
    except ReservationNotFoundError:
        return jsonify({"error": "Reservation not found"}), 404
    except InvalidReservationStateError as e:
        return jsonify({"error": str(e)}), 409


@reservations_bp.post("/<string:reservation_id>/cancel")
@require_internal_key
def cancel(reservation_id):
    try:
        result = services.cancel_reservation(reservation_id)
        return jsonify(result)
    except ReservationNotFoundError:
        return jsonify({"error": "Reservation not found"}), 404
    except InvalidReservationStateError as e:
        return jsonify({"error": str(e)}), 409
