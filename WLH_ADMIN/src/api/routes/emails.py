"""Emails routes: list and view generated micro-learning emails."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from api.auth import require_admin
from wlh_agent.config import load_settings
from wlh_agent.db.sqlite_store import SQLiteStore

router = APIRouter(prefix="/api/emails", tags=["emails"])


def _store() -> SQLiteStore:
    settings = load_settings()
    return SQLiteStore(settings.database_file)


@router.get("")
def list_emails(
    session_id: Optional[str] = None,
    current_user: dict = Depends(require_admin),
):
    store = _store()
    if session_id:
        return store.get_emails_by_session(session_id)
    return store.get_latest_session_emails()


@router.get("/{session_id}/{day}")
def get_email(
    session_id: str,
    day: int,
    current_user: dict = Depends(require_admin),
):
    email = _store().get_email(session_id, day)
    if not email:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email not found for session={session_id} day={day}",
        )
    return email
