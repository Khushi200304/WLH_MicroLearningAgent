import json
import sqlite3
from pathlib import Path
from uuid import uuid4

from wlh_agent.schemas import GeneratedEmail


class SQLiteStore:
    def __init__(self, database_file: Path):
        self.database_file = database_file

    def initialize(self) -> None:
        self.database_file.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'admin',
                    team_name TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    session_name TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'generated'
                        CHECK(status IN ('generated', 'in_review', 'completed')),
                    docs_path TEXT NOT NULL DEFAULT '',
                    submitted_for_review_at TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS generated_emails (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    day INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    email_content TEXT NOT NULL,
                    subject TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_generated_emails_session_day
                ON generated_emails(session_id, day)
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS session_context (
                    session_id TEXT PRIMARY KEY,
                    enriched_plan_json TEXT NOT NULL,
                    raw_transcript TEXT NOT NULL DEFAULT '',
                    generic_emails_json TEXT NOT NULL DEFAULT '[]',
                    extracted_topics_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS send_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pm_team_email_id INTEGER,
                    recipient_email TEXT NOT NULL,
                    send_type TEXT NOT NULL CHECK(send_type IN ('team', 'generic', 'scheduled')),
                    sent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    error TEXT NOT NULL DEFAULT ''
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS scheduled_emails (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    day INTEGER,
                    days_of_week TEXT NOT NULL DEFAULT 'mon,tue,wed,thu',
                    send_time TEXT NOT NULL DEFAULT '09:00',
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    last_sent_at TEXT
                )
                """
            )
            # Migration: add subject column if missing (old DBs)
            existing = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(generated_emails)"
                ).fetchall()
            }
            if "subject" not in existing:
                connection.execute(
                    "ALTER TABLE generated_emails ADD COLUMN subject TEXT NOT NULL DEFAULT ''"
                )
            if "topic_day" not in existing:
                connection.execute(
                    "ALTER TABLE generated_emails ADD COLUMN topic_day INTEGER"
                )
            if "track_index" not in existing:
                connection.execute(
                    "ALTER TABLE generated_emails ADD COLUMN track_index INTEGER"
                )
            if "track_topic" not in existing:
                connection.execute(
                    "ALTER TABLE generated_emails ADD COLUMN track_topic TEXT NOT NULL DEFAULT ''"
                )

            session_context_columns = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(session_context)"
                ).fetchall()
            }
            if "extracted_topics_json" not in session_context_columns:
                connection.execute(
                    "ALTER TABLE session_context ADD COLUMN extracted_topics_json TEXT NOT NULL DEFAULT '[]'"
                )
            if "transcripts_json" not in session_context_columns:
                connection.execute(
                    "ALTER TABLE session_context ADD COLUMN transcripts_json TEXT NOT NULL DEFAULT '[]'"
                )

            session_columns = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(sessions)"
                ).fetchall()
            }
            if "session_name" not in session_columns:
                connection.execute(
                    "ALTER TABLE sessions ADD COLUMN session_name TEXT NOT NULL DEFAULT ''"
                )

            # Migration: add 'scheduled' to send_log send_type if needed
            # SQLite CHECK constraints are not enforced on existing data,
            # so we just ensure the table accepts the new value on creation.

    # ─── Users ───────────────────────────────────────────────────────────

    def create_user(
        self,
        username: str,
        password_hash: str,
        role: str,
        team_name: str = "",
    ) -> dict:
        self.initialize()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO users (username, password_hash, role, team_name)
                VALUES (?, ?, ?, ?)
                """,
                (username, password_hash, role, team_name),
            )
            user_id = cursor.lastrowid
        return self.get_user_by_id(user_id)

    def get_user_by_username(self, username: str) -> dict | None:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, username, password_hash, role, team_name, created_at FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        if not row:
            return None
        return self._row_to_user(row)

    def get_user_by_id(self, user_id: int) -> dict | None:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, username, password_hash, role, team_name, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        if not row:
            return None
        return self._row_to_user(row)

    def user_exists(self, username: str) -> bool:
        return self.get_user_by_username(username) is not None

    @staticmethod
    def _row_to_user(row) -> dict:
        return {
            "id": row[0],
            "username": row[1],
            "password_hash": row[2],
            "role": row[3],
            "team_name": row[4],
            "created_at": row[5],
        }

    # ─── Sessions ────────────────────────────────────────────────────────

    def create_session(
        self,
        docs_path: str,
        session_id: str | None = None,
        session_name: str = "",
    ) -> dict:
        self.initialize()
        session_id = session_id or str(uuid4())
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO sessions (session_id, session_name, status, docs_path)
                VALUES (?, ?, 'generated', ?)
                """,
                (session_id, session_name, docs_path),
            )
        return self.get_session(session_id)

    def update_session_name(self, session_id: str, session_name: str) -> dict | None:
        self.initialize()
        cleaned = (session_name or "").strip()
        with self._connect() as connection:
            connection.execute(
                "UPDATE sessions SET session_name = ? WHERE session_id = ?",
                (cleaned, session_id),
            )
        return self.get_session(session_id)

    def get_session(self, session_id: str) -> dict | None:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT session_id, session_name, status, docs_path,
                       submitted_for_review_at, created_at
                FROM sessions WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()
        if not row:
            return None
        return {
            "session_id": row[0],
            "session_name": row[1] or "",
            "status": row[2],
            "docs_path": row[3],
            "submitted_for_review_at": row[4],
            "created_at": row[5],
        }

    def list_sessions(self, status: str | None = None) -> list[dict]:
        self.initialize()
        with self._connect() as connection:
            if status:
                rows = connection.execute(
                    """
                    SELECT s.session_id, s.session_name, s.status, s.docs_path,
                           s.submitted_for_review_at, s.created_at, COUNT(g.id) AS email_count
                    FROM sessions s
                    LEFT JOIN generated_emails g ON g.session_id = s.session_id
                    WHERE s.status = ?
                    GROUP BY s.session_id
                    ORDER BY s.created_at DESC
                    """,
                    (status,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT s.session_id, s.session_name, s.status, s.docs_path,
                           s.submitted_for_review_at, s.created_at, COUNT(g.id) AS email_count
                    FROM sessions s
                    LEFT JOIN generated_emails g ON g.session_id = s.session_id
                    GROUP BY s.session_id
                    ORDER BY s.created_at DESC
                    """
                ).fetchall()
        return [
            {
                "session_id": r[0],
                "session_name": r[1] or "",
                "status": r[2],
                "docs_path": r[3],
                "submitted_for_review_at": r[4],
                "created_at": r[5],
                "email_count": r[6],
            }
            for r in rows
        ]

    def ensure_session_record(self, session_id: str, docs_path: str = "") -> dict:
        existing = self.get_session(session_id)
        if existing:
            return existing
        return self.create_session(docs_path, session_id)

    # ─── Session context ─────────────────────────────────────────────────

    def save_session_context(
        self,
        session_id: str,
        enriched_plan: dict,
        raw_transcript: str,
        generic_emails: list[dict],
        extracted_topics: list[dict] | None = None,
        transcripts: list[dict] | None = None,
    ) -> None:
        self.initialize()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO session_context (
                    session_id, enriched_plan_json, raw_transcript,
                    generic_emails_json, extracted_topics_json, transcripts_json
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    enriched_plan_json = excluded.enriched_plan_json,
                    raw_transcript = excluded.raw_transcript,
                    generic_emails_json = excluded.generic_emails_json,
                    extracted_topics_json = excluded.extracted_topics_json,
                    transcripts_json = excluded.transcripts_json
                """,
                (
                    session_id,
                    json.dumps(enriched_plan),
                    raw_transcript,
                    json.dumps(generic_emails),
                    json.dumps(extracted_topics or []),
                    json.dumps(transcripts or []),
                ),
            )

    def get_session_context(self, session_id: str) -> dict | None:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT session_id, enriched_plan_json, raw_transcript,
                       generic_emails_json, extracted_topics_json,
                       transcripts_json, created_at
                FROM session_context WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()
        if not row:
            return None
        return {
            "session_id": row[0],
            "enriched_plan": json.loads(row[1]),
            "raw_transcript": row[2],
            "generic_emails": json.loads(row[3]),
            "extracted_topics": json.loads(row[4]),
            "transcripts": json.loads(row[5] or "[]"),
            "created_at": row[6],
        }

    # ─── Generated emails ─────────────────────────────────────────────────

    def save_generated_emails(
        self,
        session_id: str,
        emails: list[GeneratedEmail],
    ) -> None:
        self.initialize()
        self.ensure_session_record(session_id)
        rows = [
            (
                session_id,
                int(email.get("day", 0)),
                email.get("title", ""),
                email.get("email_content", ""),
                email.get("subject", f"Day {email.get('day', '')} - {email.get('title', '')}"),
                int(email.get("topic_day")) if email.get("topic_day") is not None else None,
                int(email.get("track_index")) if email.get("track_index") is not None else None,
                email.get("track_topic", ""),
            )
            for email in emails
        ]
        with self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO generated_emails (
                    session_id, day, title, email_content, subject,
                    topic_day, track_index, track_topic
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

    def count_generated_emails(self, session_id: str) -> int:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) FROM generated_emails WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        return int(row[0])

    def get_all_sessions(self) -> list[dict]:
        """Return distinct sessions with metadata ordered by most recent."""
        sessions = self.list_sessions()
        if sessions:
            return sessions
        self.initialize()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT session_id, COUNT(*) AS email_count, MIN(created_at) AS created_at
                FROM generated_emails
                GROUP BY session_id
                ORDER BY created_at DESC
                """
            ).fetchall()
        return [
            {
                "session_id": r[0],
                "email_count": r[1],
                "created_at": r[2],
                "status": "generated",
                "docs_path": "",
                "submitted_for_review_at": None,
            }
            for r in rows
        ]

    def get_emails_by_session(self, session_id: str) -> list[dict]:
        self.initialize()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, session_id, day, title, subject, email_content, created_at,
                       topic_day, track_index, track_topic
                FROM generated_emails
                WHERE session_id = ?
                ORDER BY day ASC
                """,
                (session_id,),
            ).fetchall()
        return [
            {
                "id": r[0],
                "session_id": r[1],
                "day": r[2],
                "title": r[3],
                "subject": r[4],
                "email_content": r[5],
                "created_at": r[6],
                "topic_day": r[7],
                "track_index": r[8],
                "track_topic": r[9] or "",
            }
            for r in rows
        ]

    def get_emails_by_topic_day(self, session_id: str, topic_day: int) -> list[dict]:
        """Return all emails for a learning day across every topic track."""
        self.initialize()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, session_id, day, title, subject, email_content, created_at,
                       topic_day, track_index, track_topic
                FROM generated_emails
                WHERE session_id = ? AND COALESCE(topic_day, day) = ?
                ORDER BY track_index ASC, day ASC
                """,
                (session_id, topic_day),
            ).fetchall()
        return [
            {
                "id": r[0],
                "session_id": r[1],
                "day": r[2],
                "title": r[3],
                "subject": r[4],
                "email_content": r[5],
                "created_at": r[6],
                "topic_day": r[7],
                "track_index": r[8],
                "track_topic": r[9] or "",
            }
            for r in rows
        ]

    def get_email(self, session_id: str, day: int) -> dict | None:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, session_id, day, title, subject, email_content, created_at,
                       topic_day, track_index, track_topic
                FROM generated_emails
                WHERE session_id = ? AND day = ?
                """,
                (session_id, day),
            ).fetchone()
        if not row:
            return None
        return {
            "id": row[0],
            "session_id": row[1],
            "day": row[2],
            "title": row[3],
            "subject": row[4],
            "email_content": row[5],
            "created_at": row[6],
            "topic_day": row[7],
            "track_index": row[8],
            "track_topic": row[9] or "",
        }

    def get_latest_session_emails(self) -> list[dict]:
        sessions = self.get_all_sessions()
        if not sessions:
            return []
        return self.get_emails_by_session(sessions[0]["session_id"])

    # ─── Send log ────────────────────────────────────────────────────────

    def log_send(
        self,
        recipient_email: str,
        send_type: str,
        pm_team_email_id: int | None = None,
        error: str = "",
    ) -> None:
        self.initialize()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO send_log (pm_team_email_id, recipient_email, send_type, error)
                VALUES (?, ?, ?, ?)
                """,
                (pm_team_email_id, recipient_email, send_type, error),
            )

    # ─── Scheduled emails ────────────────────────────────────────────────

    def create_scheduled_email(
        self,
        session_id: str,
        day: int | None,
        days_of_week: str,
        send_time: str,
    ) -> dict:
        self.initialize()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO scheduled_emails (session_id, day, days_of_week, send_time, active)
                VALUES (?, ?, ?, ?, 1)
                """,
                (session_id, day, days_of_week, send_time),
            )
            schedule_id = cursor.lastrowid
        return self.get_scheduled_email(schedule_id)

    def get_scheduled_email(self, schedule_id: int) -> dict | None:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, session_id, day, days_of_week, send_time, active,
                       created_at, last_sent_at
                FROM scheduled_emails WHERE id = ?
                """,
                (schedule_id,),
            ).fetchone()
        if not row:
            return None
        return self._row_to_scheduled_email(row)

    def list_scheduled_emails(self) -> list[dict]:
        self.initialize()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT se.id, se.session_id, se.day, se.days_of_week, se.send_time,
                       se.active, se.created_at, se.last_sent_at, s.session_name
                FROM scheduled_emails se
                LEFT JOIN sessions s ON s.session_id = se.session_id
                ORDER BY se.created_at DESC
                """
            ).fetchall()
        return [self._row_to_scheduled_email(r) for r in rows]

    def get_active_schedules_for_day(self, day_name: str) -> list[dict]:
        """Get active schedules that include the given day (e.g. 'mon')."""
        self.initialize()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, session_id, day, days_of_week, send_time, active,
                       created_at, last_sent_at
                FROM scheduled_emails
                WHERE active = 1 AND days_of_week LIKE ?
                """,
                (f"%{day_name}%",),
            ).fetchall()
        return [self._row_to_scheduled_email(r) for r in rows]

    def delete_scheduled_email(self, schedule_id: int) -> bool:
        self.initialize()
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM scheduled_emails WHERE id = ?",
                (schedule_id,),
            )
        return cursor.rowcount > 0

    def update_schedule_last_sent(self, schedule_id: int) -> None:
        self.initialize()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE scheduled_emails
                SET last_sent_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (schedule_id,),
            )

    @staticmethod
    def _row_to_scheduled_email(row) -> dict:
        return {
            "id": row[0],
            "session_id": row[1],
            "day": row[2],
            "days_of_week": row[3],
            "send_time": row[4],
            "active": bool(row[5]),
            "created_at": row[6],
            "last_sent_at": row[7],
            "session_name": (row[8] or "") if len(row) > 8 else "",
        }

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database_file)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
