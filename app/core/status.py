from enum import Enum


class ReservationStatus(str, Enum):
    PENDING = "Pending"
    CHECKED_IN = "Checked-in"
    CHECKED_OUT = "Checked-out"


TRANSITIONS = {
    ReservationStatus.PENDING: ReservationStatus.CHECKED_IN,
    ReservationStatus.CHECKED_IN: ReservationStatus.CHECKED_OUT,
}


def change_status(reservation, new: ReservationStatus) -> None:
    """Única forma de avançar o estado de uma reserva. Não faz commit."""
    current = ReservationStatus(reservation.status)
    if TRANSITIONS.get(current) != new:
        raise ValueError(f"Transição inválida: {current.value} -> {new.value}")
    reservation.status = new.value
