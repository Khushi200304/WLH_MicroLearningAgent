import json
import re

from wlh_agent.agents.base import BaseAgent
from wlh_agent.core.json_parser import loads_model_json
from wlh_agent.schemas import (
    ExtractedTopic,
    LearningPlan,
    ensure_list_of_dicts,
)

_TOTAL_DAYS = 5


class LearningPlannerAgent(BaseAgent):
    name = "learning_planner_agent"
    description = (
        "Creates a 5-day WLH micro-learning plan "
        "from a single selected main topic and its subtopics."
    )

    instructions = (
        "You are a micro-learning instructional design agent. "
        "Use the selected WLH topic and its subtopics as the primary source of truth. "
        "Use the provided focus areas to prioritize, organize, and refine "
        "the learning journey. Generate exactly 5 practical daily learning "
        "lessons that progressively explore the subtopics. "
        "Each day must extract ALL relevant details from the "
        "source material — do not compress or omit. "
        "Return only valid JSON. "
        "Do not wrap the response in markdown. "
        "Escape all newlines inside JSON string values."
    )

    async def generate(
        self,
        extracted_topics: list[ExtractedTopic],
        focus_areas: list[str],
    ) -> LearningPlan:
        # We assume the caller passes a list containing exactly ONE topic (the chosen one).
        if not extracted_topics:
            raise ValueError("No extracted topics provided.")
        
        selected_topic = extracted_topics[0]

        response = await self.run_prompt(
            self._build_prompt(selected_topic, focus_areas)
        )

        result = loads_model_json(response.text)

        lessons = ensure_list_of_dicts(
            result.get("daily_lessons", []),
            "daily_lessons",
        )

        if len(lessons) != _TOTAL_DAYS:
            raise ValueError(
                f"Expected {_TOTAL_DAYS} daily lessons, got {len(lessons)}."
            )

        lessons = self._normalise_lessons(lessons)
        self._validate_lessons(lessons)

        result.setdefault("theme", selected_topic.get("main_topic", ""))
        result.setdefault("selected_learning_topic", selected_topic.get("main_topic", ""))
        result["daily_lessons"] = lessons
        result["total_days"] = _TOTAL_DAYS

        return result

    # ------------------------------------------------------------------
    # Normalisation
    # ------------------------------------------------------------------

    @staticmethod
    def _normalise_lessons(lessons: list[dict]) -> list[dict]:
        """Guarantee every lesson has a well-formed topics list."""
        for lesson in lessons:
            topics = lesson.get("topics")

            if not isinstance(topics, list):
                # Fallback: wrap legacy description as a single topic entry
                lesson["topics"] = [
                    {
                        "topic": lesson.get("title", ""),
                        "subtopics": [],
                        "key_takeaway": lesson.get("description", ""),
                    }
                ]
            else:
                for t in topics:
                    if not isinstance(t.get("subtopics"), list):
                        t["subtopics"] = []

            # Stamp day metadata so email writer always has it
            lesson["total_days"] = _TOTAL_DAYS
            lesson["is_final_day"] = lesson.get("day") == _TOTAL_DAYS

        return lessons

    # ------------------------------------------------------------------
    # Post-generation validation
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_lessons(lessons: list[dict]) -> None:
        """
        Raise ValueError if any structural rule is violated.
        These catch LLM output issues before they reach the email writer.
        """
        seen_descriptions: list[str] = []

        for lesson in lessons:
            day = lesson.get("day", "?")

            # 1. Every lesson needs a non-empty title and description
            if not lesson.get("title", "").strip():
                raise ValueError(f"Day {day}: title is empty.")
            if not lesson.get("description", "").strip():
                raise ValueError(f"Day {day}: description is empty.")

            # 2. Activity must not be a single vague sentence
            activity = lesson.get("activity", "")
            if len(activity.split()) < 15:
                raise ValueError(
                    f"Day {day}: activity is too vague (< 15 words). "
                    "Must contain specific, actionable steps."
                )

            # 3. At least one topic with at least 2 subtopics
            topics = lesson.get("topics", [])
            if not topics:
                raise ValueError(f"Day {day}: topics list is empty.")
            for t in topics:
                if len(t.get("subtopics", [])) < 2:
                    raise ValueError(
                        f"Day {day}, topic '{t.get('topic', '')}': "
                        "must have at least 2 subtopics."
                    )

            # 4. Detect near-duplicate descriptions across days (>70% word overlap)
            desc_words = set(re.findall(r"\w+", lesson["description"].lower()))
            for prev_words in seen_descriptions:
                overlap = len(desc_words & prev_words) / max(len(desc_words), 1)
                if overlap > 0.70:
                    raise ValueError(
                        f"Day {day}: description is too similar to a previous "
                        "day's description. Each day must cover distinct content."
                    )
            seen_descriptions.append(desc_words)

    # ------------------------------------------------------------------
    # Prompt
    # ------------------------------------------------------------------

    @staticmethod
    def _build_prompt(
        selected_topic: ExtractedTopic,
        focus_areas: list[str],
    ) -> str:

        return f"""
Create a 5-day micro-learning path based strictly on this SINGLE selected WLH topic and its subtopics.

Focus Areas (if any):
{json.dumps(focus_areas, indent=2, ensure_ascii=False)}

Selected Topic:
{json.dumps(selected_topic, indent=2, ensure_ascii=False)}

Your task:

1. Analyze the 'key_subtopics' provided in the Selected Topic.
2. Structure a coherent 5-day learning journey that progressively teaches these subtopics.
3. Use focus areas (if provided) to prioritize, sequence, and frame each lesson.

Content rules:

- Stay grounded in the selected topic's subtopics. Do not invent entirely new concepts outside of the provided scope.
- If focus areas are provided, treat them as mandatory PM requirements.
- Emphasize practical workplace application throughout.
- IMPORTANT: Break down the subtopics logically across the 5 days. Ensure Day 5 acts as a comprehensive summary and capstone application of all the subtopics combined.

Progression rules:

- Day 1: Introduction and foundational subtopics.
- Day 2-4: Deep dive into the remaining core subtopics and examples.
- Day 5: Synthesis, capstone project, or complete workflow demonstrating how all subtopics work together.
- Do not introduce new subtopics on Day 5 that were not covered or implied earlier.

Depth and repetition rules:

- Each day must go DEEPER into its assigned subtopics.
- Two lessons must not have descriptions with more than 50% word overlap.

Activity rules:

- Every "activity" field must be specific and action-oriented.
- Include at least one concrete step: a command, a config snippet, a specific file to create, or a named tool to open.
- Minimum 20 words per activity. Vague one-liners are not acceptable.

Return this exact JSON shape:

{{
  "theme": "<the main theme based on the topic>",
  "selected_learning_topic": "<the main topic title>",
  "daily_lessons": [
    {{
      "day": 1,
      "title": "",
      "description": "",
      "activity": "",
      "topics": [
        {{
          "topic": "<subtopic name being covered>",
          "subtopics": [
            "<specific concept, tool, or example>",
            "<specific concept, tool, or example>"
          ],
          "key_takeaway": "<one sentence: what the learner must remember>"
        }}
      ]
    }},
    {{
      "day": 2,
      "title": "",
      "description": "",
      "activity": "",
      "topics": []
    }},
    {{
      "day": 3,
      "title": "",
      "description": "",
      "activity": "",
      "topics": []
    }},
    {{
      "day": 4,
      "title": "",
      "description": "",
      "activity": "",
      "topics": []
    }},
    {{
      "day": 5,
      "title": "",
      "description": "",
      "activity": "",
      "topics": []
    }}
  ]
}}

Final checklist before returning:
- Exactly 5 lessons? ✓
- Day 5 acts as a capstone and connects the threads? ✓
- No two days have descriptions with > 50% word overlap? ✓
- Every activity is specific with at least one concrete step? ✓
- Every topic has at least 2 subtopics? ✓
"""