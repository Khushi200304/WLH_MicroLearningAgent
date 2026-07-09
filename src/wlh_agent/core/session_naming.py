"""Derive human-readable WLH session names from upload filenames and topics."""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime
from pathlib import Path

_MONTH_NAMES = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)
_MONTH_PATTERN = "|".join(_MONTH_NAMES)
_WEEK_PERIOD_RE = re.compile(
    rf"(?P<period>(?:{_MONTH_PATTERN})\s+week\s+\d+)",
    re.IGNORECASE,
)
_SEPARATOR_RE = re.compile(r"\s*[-–—_|]\s*")
_FILENAME_NOISE_RE = re.compile(
    r"^(?:wlh|maq\s*wlh|weekly\s+learning\s+hour)\s*[-–—_:]?\s*",
    re.IGNORECASE,
)
_ISO_DATE_PREFIX_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})\s*[-–—]\s*(?P<rest>.+)$"
)
_NUMERIC_CODE_RE = re.compile(r"^\d{1,6}$")


def _period_from_iso_date(date_str: str) -> str:
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        return date_str
    week_num = (dt.day - 1) // 7 + 1
    return f"{dt.strftime('%B')} Week {week_num}"


def _split_filename_parts(stem: str) -> list[str]:
    return [part.strip() for part in _SEPARATOR_RE.split(stem) if part.strip()]


def _parse_dated_wlh_stem(stem: str) -> tuple[str | None, str | None]:
    """
    Parse MAQ WLH filenames such as:
    '2026-06-27 - 935 - Microsoft Rayfin Backend as a Service - Aasim Khan'
    """
    match = _ISO_DATE_PREFIX_RE.match(stem)
    if not match:
        return None, None

    period = _period_from_iso_date(match.group("date"))
    parts = _split_filename_parts(match.group("rest"))
    if not parts:
        return period, None

    if parts and _NUMERIC_CODE_RE.match(parts[0]):
        parts = parts[1:]
    if not parts:
        return period, None

    if len(parts) >= 2:
        topic = " - ".join(parts[:-1])
        return period, _normalize_topic(topic)

    return period, _normalize_topic(parts[0])


def _clean_stem(filename: str) -> str:
    stem = Path(filename).stem.strip()
    if stem.lower().endswith("-en-us"):
        stem = stem[: -len("-en-us")].strip()
    stem = _FILENAME_NOISE_RE.sub("", stem).strip()
    return stem


def _normalize_period(period: str) -> str:
    match = re.match(r"([a-z]+)\s+week\s+(\d+)", period.strip(), re.IGNORECASE)
    if not match:
        return period.strip().title()
    month = match.group(1).lower()
    if month in _MONTH_NAMES:
        month_label = month.capitalize()
    else:
        month_label = match.group(1).capitalize()
    return f"{month_label} Week {match.group(2)}"


def _normalize_topic(topic: str) -> str:
    cleaned = topic.strip().strip("-_–—| ")
    if not cleaned:
        return ""
    if cleaned.isupper() and len(cleaned) > 4:
        return cleaned.title()
    return cleaned


def _unique_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        key = value.casefold()
        if not value or key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def _most_common(values: list[str]) -> str | None:
    if not values:
        return None
    counter = Counter(values)
    return counter.most_common(1)[0][0]


def parse_wlh_filename(filename: str) -> tuple[str | None, str | None]:
    """Parse a WLH upload filename into (period, topic), e.g. June Week 4, Azure AI."""
    stem = _clean_stem(filename)
    if not stem:
        return None, None

    dated = _parse_dated_wlh_stem(stem)
    if dated[0]:
        return dated

    period_match = _WEEK_PERIOD_RE.search(stem)
    if period_match:
        period = _normalize_period(period_match.group("period"))
        before = stem[: period_match.start()].strip(" -_–—|")
        after = stem[period_match.end() :].strip(" -_–—|")
        if after:
            return period, _normalize_topic(after)
        if before:
            return period, _normalize_topic(before)
        return period, None

    parts = [part.strip() for part in _SEPARATOR_RE.split(stem, maxsplit=1) if part.strip()]
    if len(parts) == 2:
        left, right = parts
        left_match = _WEEK_PERIOD_RE.search(left)
        right_match = _WEEK_PERIOD_RE.search(right)
        if left_match:
            return _normalize_period(left_match.group("period")), _normalize_topic(right)
        if right_match:
            return _normalize_period(right_match.group("period")), _normalize_topic(left)
        return None, _normalize_topic(stem)

    return None, _normalize_topic(stem)


def period_from_upload_dir(upload_dir: Path) -> str | None:
    """Read WLH period (e.g. June Week 4) from uploaded PPT/DOCX filenames."""
    ppt_names = sorted(path.name for path in (upload_dir / "ppts").glob("*.pptx"))
    docx_names = sorted(path.name for path in (upload_dir / "transcripts").glob("*.docx"))
    periods: list[str] = []
    for name in ppt_names + docx_names:
        period, _ = parse_wlh_filename(name)
        if period:
            periods.append(period)
    return _most_common(periods)


def build_session_name(
    *,
    ppt_filenames: list[str] | None = None,
    docx_filenames: list[str] | None = None,
    main_topics: list[str] | None = None,
    upload_dir: Path | str | None = None,
    period: str | None = None,
) -> str:
    """
    Build a display name like:
    'June Week 4 — Azure AI Agents, Power BI Dashboards'
    """
    if upload_dir is not None:
        upload_path = Path(upload_dir)
        ppt_filenames = ppt_filenames or sorted(
            path.name for path in (upload_path / "ppts").glob("*.pptx")
        )
        docx_filenames = docx_filenames or sorted(
            path.name for path in (upload_path / "transcripts").glob("*.docx")
        )

    periods: list[str] = []
    file_topics: list[str] = []
    for name in ppt_filenames or []:
        parsed_period, topic = parse_wlh_filename(name)
        if parsed_period:
            periods.append(parsed_period)
        if topic:
            file_topics.append(topic)

    if not file_topics:
        for name in docx_filenames or []:
            _, topic = parse_wlh_filename(name)
            if topic:
                file_topics.append(topic)

    resolved_period = (period or _most_common(periods) or "").strip() or None

    topics: list[str] = []
    if main_topics:
        topics = _unique_preserve_order(
            [_normalize_topic(topic) for topic in main_topics if topic and topic.strip()]
        )
    if not topics:
        topics = _unique_preserve_order(file_topics)

    if resolved_period and topics:
        return f"{resolved_period} — {', '.join(topics)}"
    if resolved_period:
        return resolved_period
    if topics:
        return ", ".join(topics)
    return "WLH Session"
