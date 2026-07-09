"""Helpers for persisting WLH session display names."""
from __future__ import annotations

from pathlib import Path

from wlh_agent.core.session_naming import build_session_name, period_from_upload_dir
from wlh_agent.db.sqlite_store import SQLiteStore


def refresh_session_name(
    store: SQLiteStore,
    session_id: str,
    docs_path: str | Path,
    main_topics: list[str] | None = None,
) -> str:
    upload_dir = Path(docs_path)
    period = period_from_upload_dir(upload_dir)
    session_name = build_session_name(
        upload_dir=upload_dir,
        main_topics=main_topics,
        period=period,
    )
    store.update_session_name(session_id, session_name)
    return session_name


def _needs_name_refresh(session: dict, docs_path: Path) -> bool:
    name = (session.get("session_name") or "").strip()
    if not name or name == "WLH Session":
        return True
    period = period_from_upload_dir(docs_path)
    return bool(period and "Week" not in name)


def _main_topics_from_context(store: SQLiteStore, session_id: str) -> list[str] | None:
    context = store.get_session_context(session_id) or {}
    enriched = context.get("enriched_plan") or {}
    tracks = enriched.get("topic_tracks") or []
    if tracks:
        topics = [track.get("main_topic", "") for track in tracks if track.get("main_topic")]
        if topics:
            return topics

    extracted = context.get("extracted_topics") or []
    topics = [topic.get("main_topic", "") for topic in extracted if topic.get("main_topic")]
    return topics or None


def backfill_session_names(store: SQLiteStore, sessions: list[dict]) -> list[dict]:
    for session in sessions:
        docs_path = session.get("docs_path") or ""
        if not docs_path:
            continue
        upload_dir = Path(docs_path)
        if not _needs_name_refresh(session, upload_dir):
            continue
        main_topics = _main_topics_from_context(store, session["session_id"])
        session["session_name"] = refresh_session_name(
            store,
            session["session_id"],
            docs_path,
            main_topics=main_topics,
        )
    return sessions
