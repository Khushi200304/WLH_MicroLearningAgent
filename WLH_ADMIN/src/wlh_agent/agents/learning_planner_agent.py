import json
import logging
import re

from wlh_agent.agents.base import BaseAgent
from wlh_agent.config import Settings
from wlh_agent.core.json_parser import loads_model_json
from wlh_agent.schemas import (
    ExtractedTopic,
    LearningPlan,
    ensure_list_of_dicts,
)

logger = logging.getLogger("wlh_agent.learning_planner_agent")


class LearningPlannerAgent(BaseAgent):
    name = "learning_planner_agent"
    description = (
        "Creates independent multi-day micro-learning tracks — one per selected topic."
    )

    instructions = (
        "You are a micro-learning instructional design agent. "
        "Each selected topic becomes its own continuous curriculum (3–5 days). "
        "Choose the day count based on content depth. "
        "Never blend content from different topics. Return only valid JSON."
    )

    def __init__(self, settings: Settings):
        super().__init__(settings)
        self.min_days = settings.min_learning_days
        self.max_days = settings.max_learning_days

    async def generate(
        self,
        extracted_topics: list[ExtractedTopic],
        focus_areas: list[str],
    ) -> LearningPlan:
        if not extracted_topics:
            raise ValueError("No extracted topics provided.")

        topic_tracks: list[dict] = []
        all_lessons: list[dict] = []
        global_day = 1

        for track_index, topic in enumerate(extracted_topics, start=1):
            track = await self._generate_topic_track(
                topic=topic,
                focus_areas=focus_areas,
                track_index=track_index,
                global_day_start=global_day,
            )
            topic_tracks.append(track)
            all_lessons.extend(track["daily_lessons"])
            global_day += track["track_days"]

        themes = [t.get("main_topic", "") for t in extracted_topics if t.get("main_topic")]
        result: LearningPlan = {
            "theme": " | ".join(themes) if themes else "",
            "selected_learning_topic": (
                extracted_topics[0].get("main_topic", "") if len(extracted_topics) == 1 else ""
            ),
            "topic_tracks": topic_tracks,
            "daily_lessons": all_lessons,
            "min_learning_days": self.min_days,
            "max_learning_days": self.max_days,
            "track_count": len(extracted_topics),
            "total_lessons": len(all_lessons),
        }
        return result

    async def _generate_topic_track(
        self,
        topic: ExtractedTopic,
        focus_areas: list[str],
        track_index: int,
        global_day_start: int,
    ) -> dict:
        last_exc: Exception | None = None
        result = None

        for attempt in range(1, 4):
            response = await self.run_prompt(
                self._build_single_topic_prompt(topic, focus_areas, track_index)
            )
            try:
                result = loads_model_json(response.text)
                break
            except ValueError as exc:
                last_exc = exc
                logger.warning(
                    "JSON parse failed on attempt %d for topic '%s': %s",
                    attempt,
                    topic.get("main_topic", ""),
                    exc,
                )
                if attempt == 3:
                    raise ValueError(
                        f"learning_planner_agent could not produce valid JSON "
                        f"for topic '{topic.get('main_topic', '')}' after 3 attempts"
                    ) from last_exc

        lessons = ensure_list_of_dicts(
            result.get("daily_lessons", []),
            "daily_lessons",
        )
        track_days = int(result.get("track_days", len(lessons)))

        if not (self.min_days <= len(lessons) <= self.max_days):
            raise ValueError(
                f"Topic '{topic.get('main_topic', '')}': expected "
                f"{self.min_days}–{self.max_days} daily lessons, got {len(lessons)}."
            )
        if track_days != len(lessons):
            logger.warning(
                "Topic '%s': track_days=%d but daily_lessons has %d items; using lesson count",
                topic.get("main_topic", ""),
                track_days,
                len(lessons),
            )
            track_days = len(lessons)

        lessons = self._normalise_track_lessons(
            lessons=lessons,
            topic=topic,
            track_index=track_index,
            global_day_start=global_day_start,
            track_days=track_days,
        )
        self._warn_if_lessons_weak(lessons)

        return {
            "track_index": track_index,
            "track_days": track_days,
            "track_days_rationale": result.get("track_days_rationale", ""),
            "main_topic": topic.get("main_topic", ""),
            "speaker_name": topic.get("speaker_name", ""),
            "presentation_title": topic.get("presentation_title", ""),
            "file_name": topic.get("file_name", ""),
            "daily_lessons": lessons,
        }

    def _normalise_track_lessons(
        self,
        lessons: list[dict],
        topic: ExtractedTopic,
        track_index: int,
        global_day_start: int,
        track_days: int,
    ) -> list[dict]:
        main_topic = topic.get("main_topic", "")
        previous_titles: list[str] = []

        for offset, lesson in enumerate(lessons):
            topic_day = offset + 1
            global_day = global_day_start + offset

            lesson["day"] = global_day
            lesson["topic_day"] = topic_day
            lesson["track_index"] = track_index
            lesson["track_topic"] = main_topic
            lesson["total_days"] = track_days
            lesson["is_final_day"] = topic_day == track_days
            lesson["is_speaker_day"] = True
            lesson["speaker_name"] = topic.get("speaker_name", "")
            lesson["source_file_name"] = topic.get("file_name", "")
            lesson["source_transcript_index"] = track_index
            lesson["previous_day_titles"] = list(previous_titles)

            topics = lesson.get("topics")
            if not isinstance(topics, list):
                lesson["topics"] = [
                    {
                        "topic": lesson.get("title", main_topic),
                        "subtopics": [],
                        "key_takeaway": lesson.get("description", ""),
                    }
                ]
            else:
                for topic_entry in topics:
                    if not isinstance(topic_entry.get("subtopics"), list):
                        topic_entry["subtopics"] = []

            previous_titles.append(lesson.get("title", ""))

        return lessons

    @staticmethod
    def _warn_if_lessons_weak(lessons: list[dict]) -> None:
        seen_descriptions: list[set[str]] = []

        for lesson in lessons:
            day = lesson.get("topic_day", lesson.get("day", "?"))

            if not lesson.get("title", "").strip():
                logger.warning("Day %s: empty title from learning planner", day)
            if len((lesson.get("activity") or "").split()) < 15:
                logger.warning("Day %s: activity may be too short", day)

            desc_words = set(re.findall(r"\w+", (lesson.get("description") or "").lower()))
            for prev in seen_descriptions:
                overlap = len(desc_words & prev) / max(len(desc_words), 1)
                if overlap > 0.70:
                    logger.warning(
                        "Day %s: description overlaps heavily with another day in track",
                        day,
                    )
            seen_descriptions.append(desc_words)

    def _build_single_topic_prompt(
        self,
        topic: ExtractedTopic,
        focus_areas: list[str],
        track_index: int,
    ) -> str:
        min_d = self.min_days
        max_d = self.max_days
        main_topic = topic.get("main_topic", "")
        subtopics = topic.get("key_subtopics", []) or []
        subtopic_count = len(subtopics)
        summary = topic.get("five_line_summary", "") or ""

        subtopic_block = ""
        if subtopics:
            subtopic_block = (
                "\nKey subtopics to distribute across the track (do not dump all on Day 1):\n"
                + json.dumps(subtopics, indent=2, ensure_ascii=False)
            )

        return f"""
Create a micro-learning track for ONE topic only (Track {track_index}).

TOPIC (sole source — do not reference any other session or speaker):
{json.dumps(topic, indent=2, ensure_ascii=False)}
{subtopic_block}

Focus Areas:
{json.dumps(focus_areas, indent=2, ensure_ascii=False)}

STEP 1 — Decide track length (mandatory):
Choose track_days as an integer between {min_d} and {max_d} based on content richness:
- {min_d} days: focused topic with few subtopics or a single clear narrative arc
- 4 days: moderate depth — several subtopics that benefit from staged progression
- {max_d} days: rich topic with many subtopics, dense transcript, or concepts needing hands-on buildup

Signals for this topic:
- key_subtopics count: {subtopic_count}
- five_line_summary length: {len(summary)} chars

Set track_days_rationale to 1–2 sentences explaining your choice.

STEP 2 — Build exactly track_days lessons with continuous progression:
- Day 1: Introduce the topic and establish foundations (learner is new to this topic).
- Middle days: Each builds on the previous day; no repeated intros; deeper concepts,
  examples, or applications within this topic only.
- Final day: Capstone — advanced topics, best practices, or hands-on synthesis for THIS topic.

ISOLATION RULES (mandatory):
- This track covers ONLY: "{main_topic}"
- Never mention, compare, or blend content from other WLH sessions or topics.
- Each day is a chapter in a single course — not a standalone article.

Planning rules:
- Stay grounded in this topic's transcript content. Do not invent unrelated concepts.
- If focus areas are provided, every lesson must reflect at least one.
- Each day needs a structured "topics" array with at least one topic and 2+ subtopics.
- Activities must be specific (commands, files, configs, or numbered steps), 20+ words.
- Spread key_subtopics across days with natural progression — not all on Day 1.
- daily_lessons must contain EXACTLY track_days items with day numbers 1..track_days.

Return ONLY valid JSON in this shape (daily_lessons length must equal track_days):

{{
  "track_days": <integer {min_d}-{max_d}>,
  "track_days_rationale": "",
  "theme": "{main_topic}",
  "selected_learning_topic": "{main_topic}",
  "daily_lessons": [
    {{ "day": 1, "title": "", "description": "", "activity": "", "topics": [] }}
  ]
}}

Before returning, verify:
- track_days is between {min_d} and {max_d}
- len(daily_lessons) == track_days
- All content belongs to "{main_topic}" only
- Final day is a capstone, not a re-introduction
"""
