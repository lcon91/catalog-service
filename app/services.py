from datetime import datetime, timedelta, timezone
from flask import current_app
from sqlalchemy import text
from .extensions import db
from .models import Event, Reservation
from .exceptions import (
    InsufficientStockError,
    ReservationNotFoundError,
    InvalidReservationStateError,
)


def list_events() -> list[dict]:
    events = Event.query.filter_by(is_active=True).order_by(Event.event_date).all()
    return [e.to_dict() for e in events]


def get_event(event_id: int) -> dict:
    event = Event.query.get_or_404(event_id)
    return event.to_dict()


def reserve_tickets(event_id: int, reservation_id: str, quantity: int) -> dict:
    """
    Atomically decrements available_tickets and creates a Reservation record.
    Uses a single UPDATE with WHERE guard to prevent overselling under concurrency.
    """
    ttl = current_app.config["RESERVATION_TTL_MINUTES"]
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=ttl)

    with db.session.begin():
        # Atomic update — only succeeds if enough tickets are available
        result = db.session.execute(
            text("""
                UPDATE events
                SET available_tickets = available_tickets - :qty,
                    pending_tickets   = pending_tickets   + :qty
                WHERE id = :id
                  AND available_tickets >= :qty
                  AND is_active = TRUE
                RETURNING id, available_tickets
            """),
            {"qty": quantity, "id": event_id},
        )
        row = result.fetchone()

        if row is None:
            raise InsufficientStockError(
                f"Not enough tickets available for event {event_id}."
            )

        reservation = Reservation(
            id=reservation_id,
            event_id=event_id,
            quantity=quantity,
            status=Reservation.STATUS_PENDING,
            expires_at=expires_at,
        )
        db.session.add(reservation)

    return reservation.to_dict()


def confirm_reservation(reservation_id: str) -> dict:
    reservation = Reservation.query.get(reservation_id)
    if not reservation:
        raise ReservationNotFoundError(reservation_id)
    if reservation.status != Reservation.STATUS_PENDING:
        raise InvalidReservationStateError(
            f"Cannot confirm reservation in state '{reservation.status}'."
        )

    with db.session.begin():
        reservation.status = Reservation.STATUS_CONFIRMED
        reservation.confirmed_at = datetime.now(timezone.utc)

        db.session.execute(
            text("""
                UPDATE events
                SET pending_tickets = pending_tickets - :qty
                WHERE id = :event_id
            """),
            {"qty": reservation.quantity, "event_id": reservation.event_id},
        )

    return reservation.to_dict()


def cancel_reservation(reservation_id: str) -> dict:
    reservation = Reservation.query.get(reservation_id)
    if not reservation:
        raise ReservationNotFoundError(reservation_id)
    if reservation.status not in (Reservation.STATUS_PENDING, Reservation.STATUS_EXPIRED):
        raise InvalidReservationStateError(
            f"Cannot cancel reservation in state '{reservation.status}'."
        )

    with db.session.begin():
        reservation.status = Reservation.STATUS_CANCELLED
        reservation.cancelled_at = datetime.now(timezone.utc)

        # Return tickets to available pool
        db.session.execute(
            text("""
                UPDATE events
                SET available_tickets = available_tickets + :qty,
                    pending_tickets   = pending_tickets   - :qty
                WHERE id = :event_id
            """),
            {"qty": reservation.quantity, "event_id": reservation.event_id},
        )

    return reservation.to_dict()


def expire_pending_reservations() -> int:
    """Called by the scheduler. Returns count of expired reservations."""
    now = datetime.now(timezone.utc)
    pending = Reservation.query.filter(
        Reservation.status == Reservation.STATUS_PENDING,
        Reservation.expires_at < now,
    ).all()

    count = 0
    for reservation in pending:
        try:
            reservation.status = Reservation.STATUS_EXPIRED
            db.session.execute(
                text("""
                    UPDATE events
                    SET available_tickets = available_tickets + :qty,
                        pending_tickets   = pending_tickets   - :qty
                    WHERE id = :event_id
                """),
                {"qty": reservation.quantity, "event_id": reservation.event_id},
            )
            count += 1
        except Exception as exc:
            current_app.logger.error("Error expiring reservation %s: %s", reservation.id, exc)
            db.session.rollback()
            continue

    db.session.commit()
    return count
