from typing import Any, TypedDict


class TranscriptRecord(TypedDict, total=False):
    file_name: str
    speaker_name: str
    transcript: str
    path: str


class KeySubtopic(TypedDict, total=False):
    title: str
    description: str


class ExtractedTopic(TypedDict, total=False):
    file_name: str
    speaker_name: str
    presentation_title: str
    main_topic: str
    key_subtopics: list[KeySubtopic]
    five_line_summary: str


class DailyLesson(TypedDict, total=False):
    day: int
    topic_day: int
    track_index: int
    track_topic: str
    title: str
    description: str
    activity: str
    total_days: int
    is_final_day: bool
    previous_day_titles: list[str]
    source_file_name: str


class TopicTrack(TypedDict, total=False):
    track_index: int
    track_days: int
    track_days_rationale: str
    main_topic: str
    speaker_name: str
    presentation_title: str
    file_name: str
    daily_lessons: list[DailyLesson]


class LearningPlan(TypedDict, total=False):
    theme: str
    selected_learning_topic: str
    daily_lessons: list[DailyLesson]
    topic_tracks: list[TopicTrack]
    min_learning_days: int
    max_learning_days: int
    track_count: int
    total_lessons: int


class GeneratedEmail(TypedDict, total=False):
    session_id: str
    day: int
    topic_day: int
    track_index: int
    track_topic: str
    title: str
    subject: str
    email_content: str


class ResourceLink(TypedDict, total=False):
    title: str
    url: str
    source: str  # "geeksforgeeks" | "wikipedia"


class EnrichedLesson(TypedDict, total=False):
    day: int
    title: str
    description: str
    activity: str
    deep_content: str
    web_context: str
    transcript_excerpt: str
    real_resources: list[ResourceLink]
    ppt_context: str


class EnrichedLearningPlan(TypedDict, total=False):
    theme: str
    selected_learning_topic: str
    daily_lessons: list[EnrichedLesson]
    topic_tracks: list[TopicTrack]
    min_learning_days: int
    max_learning_days: int
    track_count: int
    total_lessons: int


def ensure_list_of_dicts(value: Any, field_name: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError(f"{field_name} must be a list.")
    if not all(isinstance(item, dict) for item in value):
        raise ValueError(f"{field_name} must contain only objects.")
    return value


def coerce_list_of_dicts(value: Any, field_name: str) -> list[dict[str, Any]]:
    """Normalize LLM output: accept dict items or coerce bare strings to dicts."""
    if not isinstance(value, list):
        return []
    result: list[dict[str, Any]] = []
    for item in value:
        if isinstance(item, dict):
            result.append(item)
        elif isinstance(item, str) and item.strip():
            text = item.strip()
            if field_name == "demos":
                result.append({
                    "title": text,
                    "what_was_shown": "",
                    "outcome": "",
                })
            elif field_name == "key_subtopics":
                result.append({
                    "title": text,
                    "description": "",
                    "key_concepts": [],
                    "specific_details": [],
                })
            else:
                result.append({"title": text})
    return result
