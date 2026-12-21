from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.forms import Form
from app.models.login import User
from app.models.reservations import Reservation
from app.models.submissionsSiba import Submission
from app.schemas.forms import FormCreateRequest, FormsGetResponse
from app.schemas.submissionsSiba import SubmissionRequest, SubmissionResolutionRequest
from app.utils.sec import current_user, decrypt_sibaKey, encrypt_data, decrypt_data
from app.services.xml_builder import (
    SibaValidationError,
    generate_siba_xml_for_reservation,
    getPropertyData,
)
from app.services.siba_comm import SibaSendError, enviar_boletins
from app.utils.helpers import (
    UNRESOLVED_SUBMISSION,
    get_last_submission,
    get_next_file_number,
)
from app.core.config import settings
from app.core.status import ReservationStatus, change_status

router = APIRouter(prefix="/forms", tags=["Forms"])

GUEST_FIELDS = (
    "full_name",
    "birth_date",
    "nationality",
    "country_of_residence",
    "city_of_residence",
    "id_type",
    "id_number",
    "country_of_issue",
)
EMPTY_DRAFT_FULL_NAME = "\x00"
STATUS_CONFLICT = {
    ReservationStatus.PENDING: "A entrada ainda não foi comunicada ao SIBA. Comunique-a antes da saída.",
    ReservationStatus.CHECKED_IN: "A entrada desta reserva já foi comunicada ao SIBA.",
    ReservationStatus.CHECKED_OUT: "A entrada e a saída desta reserva já foram comunicadas ao SIBA.",
}


@router.post(
    "/submit/{reservation_token}",
    status_code=status.HTTP_201_CREATED,
    summary="Store new forms"
)
def store_forms(
    reservation_token: str,
    payload: FormCreateRequest,
    user_id: int = Depends(current_user),
    db: Session = Depends(get_db),
):
    reservation = db.query(Reservation).filter(
        Reservation.access_token == reservation_token,
        Reservation.user_id == user_id,
    ).first()

    if not reservation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reserva não encontrada")

    existing_forms = (
        db.query(Form)
        .filter(Form.reservation_id == reservation.id)
        .order_by(Form.id)
        .all()
    )
    incoming_guests = [guest.model_dump() for guest in payload.guests]
    existing_guests = []
    for form in existing_forms:
        existing_guest = {}
        for field in GUEST_FIELDS:
            value = decrypt_data(getattr(form, field))
            if field == "full_name" and value == EMPTY_DRAFT_FULL_NAME:
                value = None
            existing_guest[field] = value or None
        existing_guests.append(existing_guest)

    if existing_guests == incoming_guests:
        return {
            "message": "Os formulários não foram alterados",
            "count": len(existing_guests),
        }

    submission = get_last_submission(db, reservation)
    if submission and submission.status in UNRESOLVED_SUBMISSION:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="O envio tem resultado incerto. Confirme o estado no SIBA antes de alterar os dados.",
        )
    if reservation.status != ReservationStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A entrada já foi comunicada ao SIBA. Os dados dos hóspedes não podem ser alterados.",
        )

    for existing_form in existing_forms:
        db.delete(existing_form)
    for guest_data in incoming_guests:
        for field in GUEST_FIELDS:
            value = guest_data[field]
            if field == "full_name" and value is None:
                value = EMPTY_DRAFT_FULL_NAME
            guest_data[field] = encrypt_data(value)

        new_form = Form (
            reservation_id = reservation.id,
            **guest_data
        )
        db.add(new_form)

    reservation.guest_count = len(incoming_guests)
    db.commit()

    return {"message": "Formulários armazenados com sucesso", "count": len(incoming_guests)}



@router.get(
    "/get/{reservation_token}",
    status_code=status.HTTP_200_OK,
    response_model=FormsGetResponse,
    summary="Get forms by reservation token"
)
def get_forms(
    reservation_token: str,
    user_id: int = Depends(current_user),
    db: Session = Depends(get_db),
):
    reservation = db.query(Reservation).filter(
        Reservation.access_token == reservation_token,
        Reservation.user_id == user_id,
    ).first()

    if not reservation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reserva não encontrada")

    forms = db.query(Form).filter(Form.reservation_id == reservation.id).all()
    if not forms:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Formulários não encontrados para esta reserva")

    decrypted_forms = []
    for form in forms:
        decrypted_form = {
            field: decrypt_data(getattr(form, field))
            for field in GUEST_FIELDS
        }
        if decrypted_form["full_name"] == EMPTY_DRAFT_FULL_NAME:
            decrypted_form["full_name"] = None
        decrypted_forms.append(decrypted_form)

    return {"guests": decrypted_forms}


@router.post(
    "/get-xml/{reservation_token}",
    status_code=status.HTTP_200_OK,
    summary="Get forms XML by reservation token"
)
def get_forms_xml(
    reservation_token: str,
    payload: SubmissionRequest,
    user_id: int = Depends(current_user),
    db: Session = Depends(get_db),
):
    reservation = db.query(Reservation).filter(
        Reservation.access_token == reservation_token,
        Reservation.user_id == user_id,
    ).first()

    if not reservation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reserva não encontrada")

    forms = db.query(Form).filter(Form.reservation_id == reservation.id).all()
    if not forms:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Formulários não encontrados para esta reserva")

    property = db.query(User).filter(User.id == reservation.user_id).first()
    if not property:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Propriedade não encontrada")

    prop_data = getPropertyData(db, user_id=reservation.user_id)

    # O pedido diz o que quer comunicar: um duplo clique na entrada chega aqui
    # já com a reserva em Checked-in e nunca pode seguir como saída.
    is_check_out = payload.kind == "saida"
    expected = ReservationStatus.CHECKED_IN if is_check_out else ReservationStatus.PENDING
    if reservation.status != expected:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=STATUS_CONFLICT.get(
                reservation.status, "O estado da reserva não permite este envio."
            ),
        )

    submission = get_last_submission(db, reservation)

    if submission and submission.status == "Sending":
        is_stale = (
            submission.submission_date is None
            or submission.submission_date
            < datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=2)
        )
        if is_stale:
            submission.status = "Unknown"
            submission.response_code = "UNKNOWN"
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="O envio anterior foi interrompido sem confirmação. Verifique o estado no SIBA antes de decidir se deve reenviar.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="O envio ainda está em curso. Aguarde antes de tentar novamente.",
        )

    if submission and submission.status == "Unknown":
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="O resultado do último envio é incerto. Confirme no portal do SIBA antes de decidir se deve reenviar.",
        )

    if submission and submission.status not in {"Error", "Sent", "Superseded"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe uma tentativa de envio sem resultado confirmado. Confirme o estado no SIBA antes de repetir.",
        )

    # O SIBA não permite registar hóspedes que ainda não entraram no alojamento.
    if reservation.check_in is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Defina a data de check-in da reserva antes de enviar para o SIBA.",
        )
    if reservation.check_in > date.today():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Só é possível enviar para o SIBA a partir do dia do check-in ({reservation.check_in:%d/%m/%Y}).",
        )

    if is_check_out:
        if payload.check_out < reservation.check_in:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"A data de saída não pode ser anterior ao check-in ({reservation.check_in:%d/%m/%Y}).",
            )
        if payload.check_out > date.today():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A data de saída não pode ser futura.",
            )

    for index, form in enumerate(forms, start=1):
        if not is_check_out and decrypt_data(form.nationality) == "PRT":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"O Hóspede {index} tem nacionalidade portuguesa e não deve ser comunicado ao SIBA. Remova-o antes de enviar.",
            )
        for field in GUEST_FIELDS:
            value = decrypt_data(getattr(form, field))
            if (
                not value
                or not value.strip()
                or (field == "full_name" and value == EMPTY_DRAFT_FULL_NAME)
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Preencha todos os dados dos hóspedes antes de enviar para o SIBA.",
                )

    if is_check_out:
        reservation.check_out = payload.check_out

    file_number = get_next_file_number(db, user_id)
    try:
        xml_data = generate_siba_xml_for_reservation(
            db,
            reservation.id,
            file_number=file_number,
            include_check_out=is_check_out,
        )
    except SibaValidationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    submission = Submission(
        user_id=user_id,
        reservation_id=reservation.id,
        file_number=file_number,
        status="Sending",
    )
    db.add(submission)

    try:
        db.flush()
        # Outro pedido pode ter terminado depois da primeira leitura do estado.
        current_status = (
            db.query(Reservation.status).filter(Reservation.id == reservation.id).scalar()
        )
        if current_status != expected:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="O estado da reserva mudou entretanto. Atualize a página.",
            )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Outra submissão foi iniciada em simultâneo. Atualize o estado antes de tentar novamente.",
        ) from exc

    try:
        resp = enviar_boletins(
            xml_data,
            prop_data["nif"],
            prop_data["property_number"],
            decrypt_sibaKey(property.hashed_sibaKey),
            ambiente=settings.SIBA_ENV,
        )
    except SibaSendError as exc:
        submission.status = "Unknown"
        submission.response_code = "UNKNOWN"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Não foi possível confirmar o resultado do envio. Verifique no SIBA antes de tentar novamente.",
        ) from exc
    except ValueError as exc:
        submission.status = "Error"
        submission.response_code = "VALIDATION_ERROR"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    if resp.success:
        submission.status = "Sent"
        submission.response_code = resp.code
        change_status(
            reservation,
            ReservationStatus.CHECKED_OUT if is_check_out else ReservationStatus.CHECKED_IN,
        )
    else:
        submission.status = "Error"
        submission.response_code = resp.code
    db.commit()

    return {
        "success": resp.success,
        "status": reservation.status,
        "code": resp.code,
        "description": resp.description,
    }


@router.post(
    "/resolve/{reservation_token}",
    status_code=status.HTTP_200_OK,
    summary="Manually reconcile an uncertain SIBA submission",
)
def resolve_uncertain_submission(
    reservation_token: str,
    payload: SubmissionResolutionRequest,
    user_id: int = Depends(current_user),
    db: Session = Depends(get_db),
):
    reservation = db.query(Reservation).filter(
        Reservation.access_token == reservation_token,
        Reservation.user_id == user_id,
    ).first()
    if not reservation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reserva não encontrada")

    submission = get_last_submission(db, reservation)
    if not submission or submission.status != "Unknown":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não existe um envio com resultado incerto para reconciliar.",
        )

    if payload.decision == "accepted":
        submission.status = "Sent"
        submission.response_code = "MANUALLY_CONFIRMED"
        # O estado atual diz que comunicação ficou incerta: a entrada ou a saída.
        change_status(
            reservation,
            ReservationStatus.CHECKED_IN
            if reservation.status == ReservationStatus.PENDING
            else ReservationStatus.CHECKED_OUT,
        )
    else:
        submission.status = "Error"
        submission.response_code = "MANUALLY_CONFIRMED_NOT_RECEIVED"

    db.commit()
    return {"status": reservation.status, "decision": payload.decision}
