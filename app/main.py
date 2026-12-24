from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.routes import checkin, dashboard, reservations, profile, login, notifications, forms
from app.core.templates import templates
from app.db.session import (
    engine,
    Base,
    ensure_user_profile_columns,
    ensure_submission_tracking_columns,
    ensure_reservation_statuses,
    drop_reservation_guest_name,
    split_guest_full_name,
    SessionLocal,
)
from app.exceptions.expiredSession import SessionExpiredException
from app.models.reservations import Reservation
from app.services.dataDeletion import deleteOneYearData

Base.metadata.create_all(bind=engine) 
ensure_user_profile_columns()
ensure_submission_tracking_columns()
ensure_reservation_statuses()
#drop_reservation_guest_name()
split_guest_full_name()
with SessionLocal() as db:
    deleteOneYearData(db)

app = FastAPI(title=settings.PROJECT_NAME, version=settings.PROJECT_VERSION)
BASE_DIR = Path(__file__).resolve().parent #base do proj

# Templates
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static") 

app.include_router(checkin.router)
app.include_router(dashboard.router)
app.include_router(reservations.router)
app.include_router(profile.router)
app.include_router(login.router)
#app.include_router(register.router)
app.include_router(notifications.router)
app.include_router(forms.router)
#app.include_router(submissionsSiba.router)


@app.exception_handler(SessionExpiredException)
async def session_expired_handler(request: Request, exc: SessionExpiredException):
    return templates.TemplateResponse(
        request=request,
        name="session_expired.html",
        context={"titulo": "Sessão Expirada"},
        status_code=401,
    )


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html", 
        context={"titulo": "Bem-vindo ao SIBA"}
    )

@app.get("/health")
async def health_check():
    return {"status": "ok"}



if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000)