"""Sessions routes: /api/sessions — history of pipeline runs."""
from fastapi import APIRouter, Depends

from api.auth import require_admin
from wlh_agent.config import load_settings
from wlh_agent.db.sqlite_store import SQLiteStore

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _store() -> SQLiteStore:
    settings = load_settings()
    return SQLiteStore(settings.database_file)


@router.get("")
def list_sessions(current_user: dict = Depends(require_admin)):
    """Return all pipeline sessions ordered newest first."""
    return _store().get_all_sessions()
