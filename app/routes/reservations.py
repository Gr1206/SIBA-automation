from typing import List
from fastapi import APIRouter, Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.status import ReservationStatus
from app.models.reservations import Reservation
from app.models.submissionsSiba import Submission
from app.schemas.reservations import ReservationCreate, ReservationResponse, ReservationUpdate
from app.utils.helpers import (
    UNRESOLVED_SUBMISSION,
    add_submission_info,
    get_last_submission,
    is_locked,
)
from app.utils.sec import current_user

router = APIRouter(prefix="/api/reservations", tags=["Reservations"])

@router.get(
    "/",
    response_model=List[ReservationResponse],
    summary="Listar todas as reservas"
)
def get_reservations(
    user_id: int = Depends(current_user),
    db: Session = Depends(get_db)):
    
    reservations = (
        db.query(Reservation).filter(Reservation.user_id == int(user_id)).all()
    )
    return add_submission_info(db, user_id, reservations)

@router.patch(
    "/{reservation_id}",
    response_model=ReservationResponse,
    summary="Atualizar uma reserva existente"
)
def update_reservation(reservation_id: str,
                       payload: ReservationUpdate, 
                       user_id: int = Depends(current_user),
                       db: Session = Depends(get_db)):
    reservation_query = db.query(Reservation).filter(Reservation.user_id == user_id)
    if reservation_id.isdigit():
        reservation = reservation_query.filter(Reservation.id == int(reservation_id)).first()
    else:
        reservation = reservation_query.filter(Reservation.access_token == reservation_id).first()

    if not reservation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reserva não encontrada")

    data = payload.model_dump(exclude_unset=True)
    submission = get_last_submission(db, reservation)
    unresolved = submission is not None and submission.status in UNRESOLVED_SUBMISSION
    blocked = set()
    if is_locked(reservation, submission):
        blocked |= {"check_in", "guest_count"}
    if unresolved or reservation.status == ReservationStatus.CHECKED_OUT:
        blocked.add("check_out")  # é a data que seguiu, ou pode ter seguido, para o SIBA
    if any(key in blocked and value != getattr(reservation, key) for key, value in data.items()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "O último envio ainda não tem resultado confirmado. Resolva-o antes de alterar a reserva."
                if unresolved
                else "Estes dados já foram comunicados ao SIBA e não podem ser alterados."
            ),
        )

    for key, value in data.items():
        setattr(reservation, key, value)

    db.commit()
    db.refresh(reservation)

    return add_submission_info(db, user_id, [reservation])[0]

@router.delete(
    "/{reservation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deletar uma reserva existente"
)
def delete_reservation(reservation_id: int, 
                       user_id: int = Depends(current_user),
                       db: Session = Depends(get_db)):
    reservation = db.query(Reservation).filter(Reservation.id == reservation_id , Reservation.user_id == user_id).first()
    if not reservation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reserva não encontrada")

    submission = get_last_submission(db, reservation)
    if submission and submission.status in UNRESOLVED_SUBMISSION:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="O último envio ainda não tem resultado confirmado. Resolva-o antes de eliminar a reserva.",
        )
    if reservation.status == ReservationStatus.CHECKED_IN:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A saída desta reserva ainda não foi comunicada ao SIBA. Não é possível eliminá-la.",
        )

    # O SQLite pode reutilizar o id: sem isto, uma reserva nova herdava estes envios.
    db.query(Submission).filter(Submission.reservation_id == reservation.id).update(
        {Submission.reservation_id: None}
    )
    db.delete(reservation)
    db.commit()
    return None

@router.post(
    "/",
    response_model=ReservationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Criar uma nova reserva pendente"
)
def create_reservation(
    payload: ReservationCreate, 
    user_id: int = Depends(current_user),
    db: Session = Depends(get_db)):

    new = Reservation(
        guest_name="Pendente",
        guest_count=payload.guest_count,
        check_in=payload.check_in,
        check_out=payload.check_out,
        status=ReservationStatus.PENDING.value,
        user_id=int(user_id) 
    )

    db.add(new)
    db.commit()
    db.refresh(new) 

    return new


#maias tarde construir funcoes para gets
        