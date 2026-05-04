class InsufficientStockError(Exception):
    """Raised when available_tickets < requested quantity."""
    pass


class ReservationNotFoundError(Exception):
    pass


class InvalidReservationStateError(Exception):
    """Raised when trying to confirm/cancel a reservation in an incompatible state."""
    pass
