from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .api import router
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
app.include_router(router)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={"app_name": settings.app_name})


@app.get("/health")
def health():
    return {"status": "ok"}

