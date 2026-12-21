from datetime import date

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.status import ReservationStatus
from app.models.reservations import Reservation
from app.models.submissionsSiba import Submission

# Envios cujo resultado ainda não é conhecido.
UNRESOLVED_SUBMISSION = {"Sending", "Unknown"}


def get_next_file_number(db: Session, user_id: int) -> int:
    last_number = (
        db.query(func.max(Submission.file_number))
        .filter(Submission.user_id == user_id)
        .scalar()
    )
    return (last_number or 0) + 1


def get_last_submission(db: Session, reservation: Reservation) -> Submission | None:
    return (
        db.query(Submission)
        .filter(
            Submission.user_id == reservation.user_id,
            Submission.reservation_id == reservation.id,
        )
        .order_by(Submission.id.desc())
        .first()
    )


def is_locked(reservation: Reservation, submission: Submission | None) -> bool:
    """Hóspedes e check-in só podem mudar antes de a entrada ser comunicada."""
    return reservation.status != ReservationStatus.PENDING or (
        submission is not None and submission.status in UNRESOLVED_SUBMISSION
    )


def _last_submissions(db: Session, user_id: int):
    """Último envio de cada reserva do utilizador."""
    last_ids = (
        db.query(func.max(Submission.id))
        .filter(
            Submission.user_id == user_id,
            Submission.reservation_id.is_not(None),
        )
        .group_by(Submission.reservation_id)
    )
    return db.query(Submission).filter(Submission.id.in_(last_ids))


def add_submission_info(
    db: Session, user_id: int, reservations: list[Reservation]
) -> list[Reservation]:
    """Junta às reservas dados calculados na consulta, que não são guardados."""
    last_by_reservation = {
        submission.reservation_id: submission
        for submission in _last_submissions(db, user_id)
    }
    today = date.today()
    for reservation in reservations:
        last = last_by_reservation.get(reservation.id)
        reservation.last_submission_status = last.status if last else None
        reservation.last_submission_code = last.response_code if last else None
        reservation.checkout_due = (
            reservation.status == ReservationStatus.CHECKED_IN
            and reservation.check_out is not None
            and reservation.check_out <= today
        )
    return reservations


def count_pendingReservations(db: Session, user_id: int) -> int:
    return db.query(func.count(Reservation.id)).where(
        Reservation.user_id == user_id,
        Reservation.status == ReservationStatus.PENDING.value,
    ).scalar()


def count_errorReservations(db: Session, user_id: int) -> int:
    """Reservas cujo último envio falhou ou ficou com resultado incerto."""
    return (
        _last_submissions(db, user_id)
        .join(Reservation, Reservation.id == Submission.reservation_id)
        .filter(Submission.status.in_(("Error", "Unknown")))
        .count()
    )


def count_dueCheckouts(db: Session, user_id: int) -> int:
    return db.query(func.count(Reservation.id)).where(
        Reservation.user_id == user_id,
        Reservation.status == ReservationStatus.CHECKED_IN.value,
        Reservation.check_out <= date.today(),
    ).scalar()
