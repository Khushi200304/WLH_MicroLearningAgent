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


def speaker_assignments(
    extracted_topics: list[ExtractedTopic],
    total_days: int,
) -> dict:
    """
    Build dynamic speaker→day mapping for N transcripts and fixed total_days.

    - Days 1..min(N, total_days): one transcript (speaker) each, in upload order.
    - Days min(N, total_days)+1 .. total_days: synthesis / overflow days.
    - When N > total_days: subtopics from transcripts total_days+1..N go to overflow.
    """
    n = len(extracted_topics)
    speaker_day_count = min(n, total_days)
    synthesis_days = list(range(speaker_day_count + 1, total_days + 1))

    assignments: list[dict] = []
    for i in range(speaker_day_count):
        topic = extracted_topics[i]
        assignments.append({
            "day": i + 1,
            "transcript_index": i + 1,
            "file_name": topic.get("file_name", ""),
            "speaker_name": topic.get("speaker_name", ""),
            "presentation_title": topic.get("presentation_title", ""),
            "main_topic": topic.get("main_topic", ""),
        })

    overflow_subtopics: list[dict] = []
    for topic in extracted_topics[speaker_day_count:]:
        for sub in topic.get("key_subtopics", []) or []:
            if not isinstance(sub, dict):
                continue
            overflow_subtopics.append({
                "from_speaker": topic.get("speaker_name", ""),
                "from_file": topic.get("file_name", ""),
                "title": sub.get("title", ""),
                "description": sub.get("description", ""),
            })

    return {
        "num_transcripts": n,
        "total_days": total_days,
        "speaker_day_count": speaker_day_count,
        "synthesis_day_count": len(synthesis_days),
        "speaker_assignments": assignments,
        "synthesis_days": synthesis_days,
        "overflow_subtopics": overflow_subtopics,
    }


class LearningPlannerAgent(BaseAgent):
    name = "learning_planner_agent"
    description = (
        "Creates a multi-day WLH micro-learning plan from extracted topics "
        "with one speaker per day when transcripts are available."
    )

    instructions = (
        "You are a micro-learning instructional design agent. "
        "Map each WLH transcript to its own learning day when possible. "
        "Use synthesis days for connecting threads and covering overflow subtopics. "
        "Return only valid JSON."
    )

    def __init__(self, settings: Settings):
        super().__init__(settings)
        self.total_days = settings.total_learning_days

    async def generate(
        self,
        extracted_topics: list[ExtractedTopic],
        focus_areas: list[str],
    ) -> LearningPlan:
        if not extracted_topics:
            raise ValueError("No extracted topics provided.")

        plan_context = speaker_assignments(extracted_topics, self.total_days)

        response = await self.run_prompt(
            self._build_prompt(extracted_topics, focus_areas, plan_context)
        )

        result = loads_model_json(response.text)

        lessons = ensure_list_of_dicts(
            result.get("daily_lessons", []),
            "daily_lessons",
        )

        if len(lessons) != self.total_days:
            raise ValueError(
                f"Expected {self.total_days} daily lessons, got {len(lessons)}."
            )

        lessons = self._normalise_lessons(lessons, plan_context, extracted_topics)
        self._warn_if_lessons_weak(lessons)

        result.setdefault("theme", "")
        result.setdefault(
            "selected_learning_topic",
            extracted_topics[0].get("main_topic", "") if extracted_topics else "",
        )
        result["daily_lessons"] = lessons
        result["total_days"] = self.total_days
        result["speaker_day_count"] = plan_context["speaker_day_count"]

        return result

    def _normalise_lessons(
        self,
        lessons: list[dict],
        plan_context: dict,
        extracted_topics: list[ExtractedTopic],
    ) -> list[dict]:
        speaker_day_count = plan_context["speaker_day_count"]

        for lesson in lessons:
            day = int(lesson.get("day", 0))
            topics = lesson.get("topics")

            if not isinstance(topics, list):
                lesson["topics"] = [
                    {
                        "topic": lesson.get("title", ""),
                        "subtopics": [],
                        "key_takeaway": lesson.get("description", ""),
                    }
                ]
            else:
                for topic_entry in topics:
                    if not isinstance(topic_entry.get("subtopics"), list):
                        topic_entry["subtopics"] = []

            lesson["total_days"] = self.total_days
            lesson["is_final_day"] = day == self.total_days
            lesson["is_speaker_day"] = day <= speaker_day_count

            if day <= speaker_day_count and day - 1 < len(extracted_topics):
                source = extracted_topics[day - 1]
                lesson["speaker_name"] = source.get("speaker_name", "")
                lesson["source_file_name"] = source.get("file_name", "")
                lesson["source_transcript_index"] = day

        return lessons

    @staticmethod
    def _warn_if_lessons_weak(lessons: list[dict]) -> None:
        seen_descriptions: list[set[str]] = []

        for lesson in lessons:
            day = lesson.get("day", "?")

            if not lesson.get("title", "").strip():
                logger.warning("Day %s: empty title from learning planner", day)
            if len((lesson.get("activity") or "").split()) < 15:
                logger.warning("Day %s: activity may be too short", day)

            desc_words = set(re.findall(r"\w+", (lesson.get("description") or "").lower()))
            for prev in seen_descriptions:
                overlap = len(desc_words & prev) / max(len(desc_words), 1)
                if overlap > 0.70:
                    logger.warning(
                        "Day %s: description overlaps heavily with another day",
                        day,
                    )
            seen_descriptions.append(desc_words)

    def _build_prompt(
        self,
        extracted_topics: list[ExtractedTopic],
        focus_areas: list[str],
        plan_context: dict,
    ) -> str:
        n = plan_context["num_transcripts"]
        total = plan_context["total_days"]
        speaker_days = plan_context["speaker_day_count"]
        synthesis = plan_context["synthesis_days"]
        overflow = plan_context["overflow_subtopics"]

        speaker_rules = []
        for item in plan_context["speaker_assignments"]:
            speaker_rules.append(
                f"- Day {item['day']} MUST be anchored on Transcript {item['transcript_index']} "
                f"({item['speaker_name']} — {item['presentation_title'] or item['main_topic']}). "
                f"Cover that speaker's main_topic and ALL key_subtopics from that transcript. "
                f"Do not blend in the next speaker's primary topic."
            )

        synthesis_rules = []
        if synthesis:
            synthesis_rules.append(
                f"- Days {synthesis[0]}–{synthesis[-1]} are SYNTHESIS days (no new standalone speaker)."
            )
            synthesis_rules.append(
                "- Synthesis days must connect concepts from earlier speaker days and cover "
                "subtopics that did not get their own speaker day."
            )
            if n < total:
                synthesis_rules.append(
                    f"- Only {n} transcript(s) were provided; use synthesis days to deepen "
                    "and connect material rather than repeating Day 1 verbatim."
                )
            synthesis_rules.append(
                f"- Day {total} is the CAPSTONE: show how all threads work together."
            )

        overflow_block = ""
        if overflow:
            overflow_block = (
                "\nOverflow subtopics (from extra transcripts — must appear across "
                f"synthesis days {synthesis or [total]}):\n"
                + json.dumps(overflow, indent=2, ensure_ascii=False)
            )

        day_templates = ",\n    ".join(
            f'{{ "day": {d}, "title": "", "description": "", "activity": "", "topics": [] }}'
            for d in range(1, total + 1)
        )

        return f"""
Create a {total}-day micro-learning path from these extracted WLH topics.

NUM TRANSCRIPTS (speakers/sessions): {n}
SPEAKER DAYS (locked): Days 1–{speaker_days} (one transcript per day, in order)
SYNTHESIS DAYS: {synthesis or "none — every day is a speaker day"}
TOTAL LESSONS REQUIRED: exactly {total}

Focus Areas:
{json.dumps(focus_areas, indent=2, ensure_ascii=False)}

Extracted Topics (index = transcript order):
{json.dumps(extracted_topics, indent=2, ensure_ascii=False)}

Speaker-to-day mapping (MANDATORY):
{chr(10).join(speaker_rules) if speaker_rules else "- No speaker-only days; synthesize across all transcripts."}

Synthesis rules:
{chr(10).join(synthesis_rules) if synthesis_rules else "- All days map to speakers; no synthesis days."}
{overflow_block}

Planning rules:
- Stay grounded in extracted topics. Do not invent concepts.
- If focus areas are provided, every lesson must reflect at least one.
- Each day needs a structured "topics" array with at least one topic and 2+ subtopics.
- Activities must be specific (commands, files, configs, or numbered steps), 20+ words.
- Do not repeat the same description across days (>50% overlap).
- Speaker days: depth on THAT speaker only. Synthesis days: connect + overflow.

Return this exact JSON shape:

{{
  "theme": "",
  "selected_learning_topic": "",
  "daily_lessons": [
    {day_templates}
  ]
}}

Before returning, verify:
- Exactly {total} lessons with day 1..{total}
- Days 1–{speaker_days} each match their assigned transcript
- Day {total} is a capstone when synthesis days exist
"""
