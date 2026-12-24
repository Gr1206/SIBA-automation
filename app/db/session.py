import logging

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import settings
from app.core.status import ReservationStatus

logger = logging.getLogger(__name__)

engine = create_engine(
    settings.DATABASE_URL.replace("postgres://", "postgresql://", 1),
    connect_args=(
        {"check_same_thread": False}
        if "sqlite" in settings.DATABASE_URL
        else {}
    ),
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def drop_reservation_guest_name():
    columns = {c["name"] for c in inspect(engine).get_columns("reservations")}
    if "guest_name" in columns:
        with engine.begin() as connection:
            connection.execute(text("DROP INDEX IF EXISTS ix_reservations_guest_name"))
            connection.execute(text("ALTER TABLE reservations DROP COLUMN guest_name"))

def split_guest_full_name():
    """
    Passa forms.full_name (cifrado) para first_name e surname.
    Mantém a regra antiga (apelido = última palavra), para que uma saída por
    comunicar siga com o mesmo nome da entrada. Pode correr mais do que uma vez.
    """
    from app.utils.sec import decrypt_data, encrypt_data

    columns = {c["name"] for c in inspect(engine).get_columns("forms")}
    with engine.begin() as connection:
        for column in ("first_name", "surname"):
            if column not in columns:
                connection.execute(text(f"ALTER TABLE forms ADD COLUMN {column} VARCHAR"))
        if "full_name" not in columns:
            return

        for form_id, full_name in connection.execute(text("SELECT id, full_name FROM forms")).all():
            # "\x00" marcava os rascunhos sem nome.
            words = (decrypt_data(full_name) or "").replace("\x00", "").split()
            connection.execute(
                text("UPDATE forms SET first_name = :first_name, surname = :surname WHERE id = :id"),
                {
                    "id": form_id,
                    "first_name": encrypt_data(" ".join(words[:-1]) or None),
                    "surname": encrypt_data(words[-1] if words else None),
                },
            )
        connection.execute(text("ALTER TABLE forms DROP COLUMN full_name"))


def ensure_user_profile_columns():
    columns = {"check_in_time", "check_out_time"}
    existing_columns = {
        column["name"] for column in inspect(engine).get_columns("users")
    }
    missing_columns = columns - existing_columns

    if not missing_columns:
        return

    with engine.begin() as connection:
        for column in missing_columns:
            connection.execute(text(f"ALTER TABLE users ADD COLUMN {column} VARCHAR"))


def ensure_submission_tracking_columns():
    if "submissions" not in inspect(engine).get_table_names():
        return

    existing_columns = {
        column["name"] for column in inspect(engine).get_columns("submissions")
    }
    if "reservation_id" not in existing_columns:
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE submissions ADD COLUMN reservation_id INTEGER")
            )

    with engine.begin() as connection:
        duplicate_file_numbers = connection.execute(
            text(
                "SELECT COUNT(*) FROM ("
                "SELECT user_id, file_number FROM submissions "
                "GROUP BY user_id, file_number HAVING COUNT(*) > 1"
                ")"
            )
        ).scalar_one()
        if duplicate_file_numbers:
            raise RuntimeError(
                "Cannot enable unique SIBA file numbers: existing duplicate "
                "submissions need manual reconciliation."
            )
        connection.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "uq_submissions_active_reservation "
                "ON submissions (user_id, reservation_id) "
                "WHERE status IN ('Sending', 'Unknown')"
            )
        )
        connection.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "uq_submissions_user_file_number "
                "ON submissions (user_id, file_number)"
            )
        )


def ensure_reservation_statuses() -> list[int]:
    """
    Converte os estados antigos para Pending / Checked-in / Checked-out.
    Devolve as reservas migradas para Checked-in que já tinham check_out: a saída
    pode já ter seguido no primeiro envio e têm de ser revistas à mão.
    """
    if not {"reservations", "submissions"} <= set(inspect(engine).get_table_names()):
        return []

    old_status = (
        "(status IS NULL OR status NOT IN ('Pending', 'Checked-in', 'Checked-out'))"
    )
    was_sent = (
        "EXISTS (SELECT 1 FROM submissions "
        "WHERE submissions.reservation_id = reservations.id "
        "AND submissions.user_id = reservations.user_id "
        "AND submissions.status IN ('Sent', 'Superseded'))"
    )
    with engine.begin() as connection:
        to_review = list(
            connection.execute(
                text(
                    "SELECT id FROM reservations "
                    f"WHERE {old_status} AND {was_sent} "
                    "AND check_out IS NOT NULL ORDER BY id"
                )
            ).scalars()
        )
        connection.execute(
            text(f"UPDATE reservations SET status = :new WHERE {old_status} AND {was_sent}"),
            {"new": ReservationStatus.CHECKED_IN.value},
        )
        connection.execute(
            text(f"UPDATE reservations SET status = :new WHERE {old_status}"),
            {"new": ReservationStatus.PENDING.value},
        )

    if to_review:
        logger.warning(
            "Reservas migradas para Checked-in que já tinham check-out; "
            "confirme no SIBA se a saída já seguiu: %s",
            ", ".join(map(str, to_review)),
        )
    return to_review


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()