"""Scheduler: send scheduled generic emails on configured weekdays/times."""
import logging
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from wlh_agent.config import Settings, load_settings
from wlh_agent.db.sqlite_store import SQLiteStore

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None

DAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DAY_NUMBER_MAP = {"mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5}


def _current_day_name() -> str | None:
    """Return lowercase day name (mon-fri) or None for weekends."""
    weekday = datetime.now().weekday()
    if weekday > 4:
        return None
    return DAY_NAMES[weekday]


def send_scheduled_emails(settings: Settings | None = None) -> dict:
    """Check scheduled_emails table and send any emails due now."""
    settings = settings or load_settings()
    store = SQLiteStore(settings.database_file)

    day_name = _current_day_name()
    if day_name is None:
        logger.info("Weekend — no scheduled emails to send.")
        return {"skipped": True, "reason": "weekend"}

    now = datetime.now()
    current_time = now.strftime("%H:%M")

    schedules = store.get_active_schedules_for_day(day_name)
    if not schedules:
        return {"day": day_name, "sent_count": 0, "results": []}

    try:
        from send_email import load_cc_recipients, load_recipients, send_email_via_smtp
    except ImportError as exc:
        logger.error("send_email import failed: %s", exc)
        return {"error": str(exc)}

    try:
        recipients = load_recipients()
        cc_recipients = load_cc_recipients()
    except FileNotFoundError as exc:
        logger.error("recipients.json not found: %s", exc)
        return {"error": str(exc)}
    except ValueError as exc:
        logger.error("Invalid recipients.json: %s", exc)
        return {"error": str(exc)}

    if not recipients:
        logger.warning("No recipients in recipients.json")
        return {"day": day_name, "sent_count": 0, "error": "no recipients"}

    sent_count = 0
    error_count = 0
    results = []

    for schedule in schedules:
        # Check if the scheduled time matches current time
        if schedule["send_time"] != current_time:
            continue

        session_id = schedule["session_id"]
        topic_day = schedule.get("day")
        weekday_topic_day: int | None = None

        # Determine which emails to send (topic_day across all tracks)
        if topic_day is not None:
            emails_to_send = store.get_emails_by_topic_day(session_id, topic_day)
        else:
            weekday_topic_day = DAY_NUMBER_MAP.get(day_name)
            if weekday_topic_day:
                emails_to_send = store.get_emails_by_topic_day(
                    session_id, weekday_topic_day
                )
            else:
                emails_to_send = []

        for email_data in emails_to_send:
            for index, recipient in enumerate(recipients):
                try:
                    send_email_via_smtp(
                        email_data,
                        [recipient],
                        settings=settings,
                        cc=cc_recipients if index == 0 else [],
                    )
                    store.log_send(
                        recipient_email=recipient,
                        send_type="scheduled",
                    )
                    sent_count += 1
                except Exception as exc:
                    error_count += 1
                    store.log_send(
                        recipient_email=recipient,
                        send_type="scheduled",
                        error=str(exc),
                    )
                    logger.error("Failed to send scheduled email to %s: %s", recipient, exc)

            results.append({
                "schedule_id": schedule["id"],
                "session_id": session_id,
                "topic_day": email_data.get("topic_day") or topic_day or weekday_topic_day,
                "day": email_data.get("day"),
                "track_topic": email_data.get("track_topic", ""),
                "recipients_count": len(recipients),
            })

        # Update last_sent_at
        store.update_schedule_last_sent(schedule["id"])

    logger.info(
        "Scheduled email job complete: day=%s, sent=%d, errors=%d",
        day_name, sent_count, error_count,
    )
    return {
        "day": day_name,
        "time": current_time,
        "sent_count": sent_count,
        "error_count": error_count,
        "results": results,
    }


def start_scheduler(settings: Settings | None = None) -> BackgroundScheduler:
    global _scheduler
    settings = settings or load_settings()

    if _scheduler and _scheduler.running:
        return _scheduler

    _scheduler = BackgroundScheduler(timezone=settings.scheduler_timezone)
    _scheduler.add_job(
        send_scheduled_emails,
        CronTrigger(
            minute="*",
            day_of_week="mon-fri",
        ),
        kwargs={"settings": settings},
        id="scheduled_generic_email_send",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(
        "Email scheduler started — checks every minute on weekdays (%s)",
        settings.scheduler_timezone,
    )
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        _scheduler = None
