from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .api import router
from .change_tracking import bump_revision
from .config import settings
from .database import SessionLocal
from .notifications import refresh_notifications
from .seed import seed

BASE_DIR = Path(__file__).resolve().parent
scheduler = BackgroundScheduler(timezone="Europe/Minsk")


def scheduled_refresh() -> None:
    with SessionLocal() as db:
        refresh_notifications(db)


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed()
    scheduled_refresh()
    scheduler.add_job(scheduled_refresh, "cron", hour=7, minute=0, id="document-deadlines", replace_existing=True)
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title=settings.app_name, lifespan=lifespan)


@app.middleware("http")
async def track_shared_changes(request: Request, call_next):
    response = await call_next(request)
    shared_prefixes = ("/api/drivers", "/api/vehicles", "/api/documents", "/api/waybills", "/api/notifications")
    if request.method in {"POST", "PUT", "DELETE", "PATCH"} and response.status_code < 400 and request.url.path.startswith(shared_prefixes):
        with SessionLocal() as db:
            bump_revision(db)
            db.commit()
    return response


app.include_router(router)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={"app_name": settings.app_name})


@app.get("/health")
def health():
    return {"status": "ok"}
