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
    title: str
    description: str
    activity: str


class LearningPlan(TypedDict, total=False):
    theme: str
    selected_learning_topic: str
    daily_lessons: list[DailyLesson]


class GeneratedEmail(TypedDict, total=False):
    session_id: str
    day: int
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


def ensure_list_of_dicts(value: Any, field_name: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError(f"{field_name} must be a list.")
    if not all(isinstance(item, dict) for item in value):
        raise ValueError(f"{field_name} must contain only objects.")
    return value
