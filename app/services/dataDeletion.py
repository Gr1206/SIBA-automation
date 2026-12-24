from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.status import ReservationStatus
from app.models.reservations import Reservation


def deleteOneYearData(db: Session):
    """
    Apaga os hóspedes um ano depois do check-out.

    Só abrange reservas com a saída comunicada: antes disso, os dados dos
    hóspedes ainda são precisos para a comunicar ao SIBA.
    """
    limite = date.today() - timedelta(days=365)
    reservations = db.query(Reservation).filter(
        Reservation.status == ReservationStatus.CHECKED_OUT.value,
        Reservation.check_out < limite,
    ).all()
    for reservation in reservations:
        reservation.guest_count = -1
        reservation.forms.clear()  # delete-orphan apaga os formulários
    db.commit()

