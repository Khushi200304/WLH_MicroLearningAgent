"""
Day-specific transcript chunking and keyword extraction for enrichment and web search.

Uses extracted WLH topics (no extra LLM calls) to align each lesson with the best
source transcript and the most relevant paragraph window.
"""
from __future__ import annotations

import re
from typing import Any

from wlh_agent.schemas import ExtractedTopic, TranscriptRecord

_STOP_WORDS = {
    "introduction", "to", "the", "and", "of", "a", "an", "in", "for", "with",
    "on", "at", "by", "from", "into", "about", "how", "what", "core", "concepts",
    "practical", "application", "advanced", "real", "world", "integration",
    "lesson", "learners", "will", "explore", "including", "their", "using",
    "software", "development", "through", "this", "that", "are", "can", "be",
}


def _tokenize(text: str, min_len: int = 3) -> set[str]:
    return {
        w
        for w in re.findall(rf"\b[a-z0-9]{{{min_len},}}\b", text.lower())
        if w not in _STOP_WORDS
    }


def _score_overlap(text: str, keywords: set[str]) -> float:
    if not keywords:
        return 0.0
    tokens = _tokenize(text)
    if not tokens:
        return 0.0
    return len(keywords & tokens) / len(keywords)


def match_topic_to_lesson(
    lesson: dict[str, Any],
    extracted_topics: list[ExtractedTopic],
) -> ExtractedTopic | None:
    """Pick the extracted topic whose subtopics best match this daily lesson."""
    if not extracted_topics:
        return None

    lesson_text = " ".join(
        str(lesson.get(k, "")) for k in ("title", "description", "activity")
    )
    lesson_kw = _tokenize(lesson_text)

    best: ExtractedTopic | None = None
    best_score = 0.0

    for topic in extracted_topics:
        parts = [
            topic.get("main_topic", ""),
            topic.get("presentation_title", ""),
            topic.get("five_line_summary", ""),
        ]
        for sub in topic.get("key_subtopics", []) or []:
            if isinstance(sub, dict):
                parts.append(sub.get("title", ""))
                parts.append(sub.get("description", ""))

        score = _score_overlap(" ".join(parts), lesson_kw)
        if score > best_score:
            best_score = score
            best = topic

    return best if best_score > 0.05 else (extracted_topics[0] if extracted_topics else None)


def build_lesson_keywords(
    lesson: dict[str, Any],
    matched_topic: ExtractedTopic | None,
    max_keywords: int = 10,
) -> list[str]:
    """Terms for web search and relevance scoring — transcript-derived, not generic titles."""
    parts: list[str] = []

    if matched_topic:
        parts.append(matched_topic.get("main_topic", ""))
        parts.append(matched_topic.get("presentation_title", ""))
        for sub in matched_topic.get("key_subtopics", []) or []:
            if isinstance(sub, dict):
                parts.append(sub.get("title", ""))

    parts.extend([
        lesson.get("title", ""),
        lesson.get("description", ""),
    ])

    tokens: list[str] = []
    seen: set[str] = set()
    for part in parts:
        for token in _tokenize(part, min_len=4):
            if token not in seen:
                seen.add(token)
                tokens.append(token)
        if len(tokens) >= max_keywords:
            break

    return tokens[:max_keywords]


def extract_lesson_transcript(
    lesson: dict[str, Any],
    transcripts: list[TranscriptRecord],
    extracted_topics: list[ExtractedTopic],
    max_chars: int,
) -> tuple[str, ExtractedTopic | None]:
    """
    Return the best-matching transcript window for this lesson (up to max_chars).
    Falls back to the start of combined text when transcripts list is empty.
    """
    matched = match_topic_to_lesson(lesson, extracted_topics)
    keywords = set(build_lesson_keywords(lesson, matched, max_keywords=12))

    if not transcripts:
        return "", matched

    ranked: list[tuple[float, TranscriptRecord]] = []
    for record in transcripts:
        text = record.get("transcript", "")
        if not text.strip():
            continue
        score = _score_overlap(text, keywords)
        if matched and record.get("file_name") == matched.get("file_name"):
            score += 0.15
        ranked.append((score, record))

    ranked.sort(key=lambda x: x[0], reverse=True)
    if not ranked or ranked[0][0] <= 0:
        combined = "\n\n".join(r.get("transcript", "") for r in transcripts)
        return combined[:max_chars].strip(), matched

    best_text = ranked[0][1].get("transcript", "")
    return _best_window(best_text, keywords, max_chars), matched


def _best_window(text: str, keywords: set[str], max_chars: int) -> str:
    """Select paragraphs whose combined score is highest, up to max_chars."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs:
        paragraphs = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not paragraphs:
        return text[:max_chars].strip()

    scored = [(i, _score_overlap(p, keywords), p) for i, p in enumerate(paragraphs)]
    scored.sort(key=lambda x: x[1], reverse=True)

    if scored[0][1] <= 0:
        return text[:max_chars].strip()

    anchor = scored[0][0]
    selected_indices: set[int] = {anchor}
    total_len = len(paragraphs[anchor])

    lo, hi = anchor - 1, anchor + 1
    while total_len < max_chars and (lo >= 0 or hi < len(paragraphs)):
        candidates: list[tuple[float, int]] = []
        if lo >= 0 and lo not in selected_indices:
            candidates.append((_score_overlap(paragraphs[lo], keywords), lo))
        if hi < len(paragraphs) and hi not in selected_indices:
            candidates.append((_score_overlap(paragraphs[hi], keywords), hi))
        if not candidates:
            break
        candidates.sort(reverse=True)
        _, pick = candidates[0]
        selected_indices.add(pick)
        total_len += len(paragraphs[pick]) + 2
        if pick < anchor:
            lo = pick - 1
        else:
            hi = pick + 1

    ordered = [paragraphs[i] for i in sorted(selected_indices)]
    chunk = "\n\n".join(ordered)
    if len(chunk) > max_chars:
        chunk = chunk[:max_chars].rsplit(" ", 1)[0].strip()
    return chunk


def _distinctive_keywords(keywords: list[str]) -> set[str]:
    """Keywords used for web relevance — exclude short/generic tokens."""
    return {
        k.lower()
        for k in keywords
        if len(k) >= 4
    } | _tokenize(" ".join(keywords), min_len=4)


def count_keyword_hits(title: str, body: str, keywords: list[str]) -> int:
    """Count distinctive keyword overlaps between a web page and lesson terms."""
    kw_set = _distinctive_keywords(keywords)
    if not kw_set:
        return 0
    page_tokens = _tokenize(f"{title} {body}", min_len=4)
    return len(kw_set & page_tokens)


def score_web_relevance(
    title: str,
    body: str,
    keywords: list[str],
) -> float:
    """Score how well a web result matches lesson/transcript keywords (0.0–1.0)."""
    kw_set = _distinctive_keywords(keywords)
    if not kw_set:
        return 1.0
    return _score_overlap(f"{title} {body}", kw_set)


def passes_web_relevance(
    title: str,
    body: str,
    keywords: list[str],
    min_score: float = 0.15,
    min_hits: int = 2,
) -> bool:
    """Require multiple keyword hits or a strong overlap score."""
    if not keywords:
        return True
    hits = count_keyword_hits(title, body, keywords)
    score = score_web_relevance(title, body, keywords)
    return hits >= min_hits or score >= min_score
