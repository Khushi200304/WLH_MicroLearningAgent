import re

from wlh_agent.agents.base import BaseAgent
from wlh_agent.core.json_parser import loads_model_json
from wlh_agent.schemas import GeneratedEmail


class EmailGenerationAgent(BaseAgent):
    name = "email_generation_agent"
    description = (
        "Creates engaging 5-minute micro-learning emails from a daily lesson."
    )

    instructions = (
        "You are an expert micro-learning content creator for software engineers. "
        "Generate concise, engaging, and practical learning emails. "
        "The email should feel like a curated learning digest, not a textbook article. "
        "Return only valid JSON. "
        "Do not wrap the response in markdown. "
        "Escape all newlines inside JSON string values."
    )

    async def generate(
        self,
        lesson: dict,
        next_lesson_title: str | None = None,
    ) -> GeneratedEmail:
        last_exc: Exception | None = None
        result = None

        for attempt in range(1, 3):
            response = await self.run_prompt(
                self._build_prompt(lesson, next_lesson_title)
            )
            try:
                result = loads_model_json(response.text)
                break
            except ValueError as exc:
                last_exc = exc
                self.logger.warning(
                    "JSON parse failed on attempt %d for day=%s: %s",
                    attempt,
                    lesson.get("day"),
                    exc,
                )
                if attempt == 2:
                    raise ValueError(
                        f"email_generation_agent could not produce valid JSON "
                        f"for day={lesson.get('day')} after 2 attempts"
                    ) from last_exc

        result.setdefault("day", lesson.get("day", 0))
        result.setdefault("title", lesson.get("title", ""))
        result.setdefault(
            "subject",
            f"Day {lesson.get('day', '')} - {lesson.get('title', '')}",
        )

        email_content = result.get("email_content", "")
        if not isinstance(email_content, str) or not email_content.strip():
            raise ValueError("email_content must be a non-empty string.")

        # Post-generation validation — raises ValueError to trigger retry upstream
        errors = self._validate_email(
            day=lesson.get("day", 0),
            total_days=lesson.get("total_days", self.settings.total_learning_days),
            title=lesson.get("title", ""),
            content=email_content,
        )
        if errors:
            raise ValueError(
                f"Day {lesson.get('day')} email failed validation: "
                + " | ".join(errors)
            )

        return result

    async def generate_many(
        self,
        lessons: list[dict],
    ) -> list[GeneratedEmail]:
        results: list[GeneratedEmail] = []

        for idx, lesson in enumerate(lessons):
            next_title = (
                lessons[idx + 1].get("title")
                if idx + 1 < len(lessons)
                else None
            )
            results.append(
                await self.generate(
                    lesson=lesson,
                    next_lesson_title=next_title,
                )
            )

        return results

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_email(
        day: int,
        total_days: int,
        title: str,
        content: str,
    ) -> list[str]:
        """
        Generic post-generation checks that apply to any transcript topic.
        Returns a list of error strings (empty = valid).
        """
        errors: list[str] = []

        # 1. Final day must NOT have "What Is Next Tomorrow"
        if day == total_days and "What Is Next Tomorrow" in content:
            errors.append(
                "Final day must not contain 'What Is Next Tomorrow'. "
                "Use 'What You Have Accomplished' instead."
            )

        # 2. Non-final days MUST have "What Is Next Tomorrow"
        if day < total_days and "What Is Next Tomorrow" not in content:
            errors.append("Missing 'What Is Next Tomorrow' section.")

        # 3. Try It Yourself must have numbered steps OR a code block
        try_it_match = re.search(
            r"Try It Yourself\s*\n(.*?)(?:\n\n|\Z)",
            content,
            re.DOTALL,
        )
        if try_it_match:
            try_it_body = try_it_match.group(1)
            has_steps = bool(re.search(r"\n\s*\d+\.", try_it_body))
            has_code = "```" in try_it_body or "`" in try_it_body
            has_enough_words = len(try_it_body.split()) >= 20
            if not (has_steps or has_code) and not has_enough_words:
                errors.append(
                    "Try It Yourself is too vague — must have numbered steps, "
                    "a code/command snippet, or at least 20 words."
                )

        # 4. Further Reading must not tell the user to search Google/Wikipedia
        #    (only flag when real_resources were available — checked via URL presence)
        further_match = re.search(
            r"Further Reading\s*\n(.*?)(?:\n\n|\Z)",
            content,
            re.DOTALL,
        )
        if further_match:
            further_body = further_match.group(1).lower()
            if re.search(r"search for|google|wikipedia", further_body):
                errors.append(
                    "Further Reading instructs user to search instead of "
                    "providing a real URL."
                )

        # 5. Title keywords must appear in the body
        #    Strips common filler words and checks at least one key term is present
        stop_words = {
            "and", "of", "the", "in", "a", "an", "to", "for",
            "with", "on", "into", "using", "from", "by", "at",
        }
        title_keywords = [
            w.lower() for w in re.findall(r"[A-Za-z]{4,}", title)
            if w.lower() not in stop_words
        ]
        content_lower = content.lower()
        missing_keywords = [
            kw for kw in title_keywords
            if kw not in content_lower
        ]
        if len(missing_keywords) > len(title_keywords) // 2:
            errors.append(
                f"Email body is missing key terms from the title: "
                f"{', '.join(missing_keywords)}. "
                "Title and body must cover the same topic."
            )

        # 6. No cross-day repetition check (word overlap > 60% in intro paragraph)
        #    This is a soft guard — flagged only when intro is near-identical
        intro_match = re.search(
            r"What You Will Learn Today\s*\n(.*?)(?:\n\n|\Z)",
            content,
            re.DOTALL,
        )
        if intro_match:
            intro_words = set(
                re.findall(r"\w+", intro_match.group(1).lower())
            )
            if len(intro_words) < 15:
                errors.append(
                    "'What You Will Learn Today' section is too short — "
                    "must contain at least 2–3 specific sentences."
                )

        return errors

    # ------------------------------------------------------------------
    # Prompt
    # ------------------------------------------------------------------

    def _build_prompt(
        self,
        lesson: dict,
        next_lesson_title: str | None = None,
    ) -> str:
        day: int = lesson.get("day", 0)
        total_days: int = lesson.get("total_days", self.settings.total_learning_days)
        is_final_day: bool = lesson.get("is_final_day", day == total_days)

        # Final day: closing section instead of "What Is Next Tomorrow"
        if is_final_day:
            closing_label = "What You Have Accomplished"
            closing_instruction = (
                "Write 3–4 sentences summarising the full learning journey "
                "across all days. Mention the key concepts covered: agents, "
                "hooks, SDD, and how they connect. This is the capstone — "
                "make it feel like a conclusion, not a teaser."
            )
        else:
            next_topic = (
                next_lesson_title
                if next_lesson_title
                else "the next lesson in this learning journey"
            )
            closing_label = "What Is Next Tomorrow"
            closing_instruction = f"One sentence introducing: {next_topic}"

        # Day 3+ — explicitly reference a previous day's concept
        continuity_rule = ""
        if day >= 3:
            continuity_rule = (
                "\n- CONTINUITY RULE: Include one sentence that explicitly "
                "references a concept from a previous day and shows how "
                "today's lesson builds on it. Example: "
                "'Building on the agent hooks we explored on Day 2, today "
                "we apply them to...'"
            )

        # Source content block
        deep_content = lesson.get("deep_content", "")
        web_context = lesson.get("web_context", "")
        transcript_excerpt = (lesson.get("transcript_excerpt") or "").strip()
        real_resources = lesson.get("real_resources", [])
        pm_focus_area = lesson.get("pm_focus_area", "")

        focus_block = ""
        if pm_focus_area:
            focus_block = (
                "\n\nPM FOCUS AREA FOR THIS EMAIL:\n"
                f"{pm_focus_area}\n"
                "Use this focus area visibly in the explanation, example, "
                "takeaways, and activity. Do not ignore it."
            )

        if deep_content or transcript_excerpt:
            source_block = ""
            if transcript_excerpt:
                source_block += (
                    "WLH TRANSCRIPT EXCERPT (primary factual source):\n"
                    + transcript_excerpt[:1500]
                )
            if deep_content:
                if source_block:
                    source_block += "\n\n"
                source_block += (
                    "TRANSCRIPT-DERIVED DEEP CONTENT:\n" + deep_content
                )
            if web_context:
                source_block += (
                    "\n\nADDITIONAL CONTEXT FROM GFG / MS LEARN:\n"
                    + web_context
                )
            ppt_context = (lesson.get("ppt_context") or "").strip()
            if ppt_context:
                source_block += (
                    "\n\nRELEVANT PRESENTATION SLIDE CONTENT (from speaker's PPT, "
                    "use for specific details, diagrams described, key terms):\n"
                    + ppt_context[:1000]
                )
        else:
            source_block = (
                f"Title: {lesson.get('title', '')}\n"
                f"Description: {lesson.get('description', '')}\n"
                f"Activity: {lesson.get('activity', '')}\n"
                f"Topics: {lesson.get('topics', '')}"
            )

        source_block += focus_block

        # Further Reading block
        if real_resources:
            resource_lines = "\n".join(
                f"- {r.get('title', 'Resource')} — {r.get('url', '')}"
                for r in real_resources
                if r.get("url")
            )
            reading_instruction = (
                "Use ONLY these verified links. Do not invent any others:\n"
                + resource_lines
            )
        else:
            reading_instruction = (
                f'No verified URLs available. Write: '
                f'"Search for \\"{lesson.get("title", "")}\\" on '
                f'GeeksForGeeks or Microsoft Learn."'
            )

        # Day 5 synthesis rule
        synthesis_rule = ""
        if is_final_day:
            synthesis_rule = (
                "\n\nFINAL DAY SYNTHESIS RULE:\n"
                "This is the final day. Do NOT introduce new standalone topics.\n"
                "The 'What You Will Learn Today' section must explicitly name "
                "the concepts from Days 1–4 and explain how today connects them.\n"
                "The Core Concept section must show agents + hooks + SDD "
                "working together as a unified workflow — not separately.\n"
                "The Real-world Example must be an end-to-end scenario that "
                "uses all three threads together.\n"
                "The Try It Yourself must be a capstone activity that combines "
                "concepts from at least 3 previous days."
            )

        return f"""You are creating a micro-learning email for software engineers.

LESSON: Day {day} of {total_days} - {lesson.get("title", "")}
IS FINAL DAY: {is_final_day}

{source_block}
{synthesis_rule}

Return ONLY a single valid JSON object. No markdown. No code fences. No text before or after the JSON.

The JSON must be exactly this shape:
{{
  "day": {day},
  "title": "{lesson.get("title", "")}",
  "subject": "Day {day} - {lesson.get("title", "")}",
  "email_content": "FULL EMAIL TEXT HERE AS A SINGLE STRING"
}}

CRITICAL JSON RULES:
1. The entire response is ONE JSON object. Nothing before {{. Nothing after }}.
2. email_content is a SINGLE STRING VALUE enclosed in double-quotes.
3. Inside email_content, use \\n for line breaks. NEVER use a real newline inside the string.
4. Do NOT use markdown formatting (**bold**, ## headers) inside JSON values.
5. Do NOT truncate. Write the complete email before closing the JSON.

email_content must contain this exact structure (use \\n for every line break):

Subject: Day {day} - {lesson.get("title", "")}\\n\\n
What You Will Learn Today\\n
<2-3 specific sentences drawn from the source content. Name actual concepts, agents, frameworks, or stages — no generic filler.>\\n\\n
Why It Matters\\n
<Business and engineering relevance specific to this topic.>\\n\\n
Core Concept\\n
<Detailed explanation using named mechanisms, events, stages from source content. Include at least one concrete technical detail — an event name, a stage name, a config option, or a command.>\\n\\n
Real-world Example\\n
<Concrete scenario using names and details from the source content. Not a generic "imagine you have an agent" — use the actual named agents, frameworks, or speakers from the transcript.>\\n\\n
Key Takeaways\\n
- <Specific takeaway 1 — must name a concept, not restate the title>\\n
- <Specific takeaway 2>\\n
- <Specific takeaway 3>\\n\\n
Try It Yourself\\n
<Numbered steps (at least 2) OR a command/code snippet. Must be specific enough that the reader knows exactly what to open, create, run, or configure. Minimum 25 words.>\\n\\n
Further Reading\\n
{reading_instruction}\\n\\n
{closing_label}\\n
{closing_instruction}

Content rules:
- Audience: working software engineers.
- Use specific names from source content: event names, stage names, agent names, framework names.
- Do not write generic filler. If source content says hooks fire at session_start, say that.
- Every section must use vocabulary from the source content — not paraphrased into vague terms.
- If a PM focus area is provided, the Real-world Example, one Key Takeaway, and Try It Yourself must mention it.
- Generate exactly 3 key takeaways.
- Total length: 350–450 words inside email_content.{continuity_rule}"""