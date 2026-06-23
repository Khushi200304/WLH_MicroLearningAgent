"""FastAPI application entry point for WLH Agent API."""
import sys
from contextlib import asynccontextmanager
from pathlib import Path

_SRC = Path(__file__).resolve().parent.parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.auth import seed_users
from api.routes.admin import router as admin_router
from api.routes.auth import router as auth_router
from api.routes.emails import router as emails_router
from api.routes.sessions import router as sessions_router
from wlh_agent.config import load_settings
from wlh_agent.scheduler.email_scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    seed_users()
    settings = load_settings()
    start_scheduler(settings)
    yield
    stop_scheduler()


app = FastAPI(
    title="WLH Micro-Learning API",
    description="Backend API for the Weekly Learning Hour Micro-Learning system",
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(emails_router)
app.include_router(sessions_router)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "WLH Micro-Learning API", "version": "3.0.0"}
