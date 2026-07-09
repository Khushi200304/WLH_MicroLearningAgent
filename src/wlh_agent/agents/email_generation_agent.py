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
        "Test Yourself sections use multiple-choice questions (A–D) with all answers grouped in an Answers block at the end. "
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
        validation_feedback = ""

        for attempt in range(1, 4):
            prompt = self._build_prompt(lesson, next_lesson_title)
            if validation_feedback:
                prompt += (
                    "\n\nPRIOR ATTEMPT FAILED VALIDATION — fix ALL of these:\n"
                    + validation_feedback
                )

            response = await self.run_prompt(prompt)
            try:
                result = loads_model_json(response.text)
            except ValueError as exc:
                last_exc = exc
                self.logger.warning(
                    "JSON parse failed on attempt %d for day=%s: %s",
                    attempt,
                    lesson.get("day"),
                    exc,
                )
                if attempt == 3:
                    raise ValueError(
                        f"email_generation_agent could not produce valid JSON "
                        f"for day={lesson.get('day')} after 3 attempts"
                    ) from last_exc
                continue

            result.setdefault("day", lesson.get("day", 0))
            result.setdefault("topic_day", lesson.get("topic_day", lesson.get("day", 0)))
            result.setdefault("track_index", lesson.get("track_index"))
            result.setdefault("track_topic", lesson.get("track_topic", ""))
            result.setdefault("title", lesson.get("title", ""))
            track_topic = lesson.get("track_topic", "")
            topic_day = lesson.get("topic_day", lesson.get("day", 0))
            default_subject = (
                f"{track_topic} — Day {topic_day} - {lesson.get('title', '')}"
                if track_topic
                else f"Day {topic_day} - {lesson.get('title', '')}"
            )
            result.setdefault("subject", default_subject)

            email_content = result.get("email_content", "")
            if not isinstance(email_content, str) or not email_content.strip():
                validation_feedback = "email_content must be a non-empty string."
                if attempt == 3:
                    raise ValueError(validation_feedback)
                continue

            real_resources = lesson.get("real_resources") or []
            if real_resources:
                email_content = self._ensure_further_reading(email_content, real_resources)

            email_content = self._repair_mcq_section(
                email_content,
                lesson_title=str(lesson.get("title", "")),
                track_topic=str(lesson.get("track_topic", "")),
            )
            result["email_content"] = email_content

            errors = self._validate_email(
                day=int(lesson.get("topic_day", lesson.get("day", 0))),
                total_days=lesson.get("total_days", self.settings.max_learning_days),
                title=lesson.get("title", ""),
                content=email_content,
                has_real_resources=bool(lesson.get("real_resources")),
            )
            if errors:
                validation_feedback = " | ".join(errors)
                self.logger.warning(
                    "Validation failed on attempt %d for day=%s: %s",
                    attempt,
                    lesson.get("day"),
                    validation_feedback,
                )
                if attempt == 3:
                    raise ValueError(
                        f"Day {lesson.get('day')} email failed validation: "
                        + validation_feedback
                    )
                continue

            return result

        raise ValueError(
            f"email_generation_agent failed for day={lesson.get('day')}"
        )

    async def generate_many(
        self,
        lessons: list[dict],
    ) -> list[GeneratedEmail]:
        results: list[GeneratedEmail] = []

        for idx, lesson in enumerate(lessons):
            next_title = self._next_lesson_in_track(lessons, idx)
            results.append(
                await self.generate(
                    lesson=lesson,
                    next_lesson_title=next_title,
                )
            )

        return results

    @staticmethod
    def _next_lesson_in_track(lessons: list[dict], current_index: int) -> str | None:
        current = lessons[current_index]
        track_index = current.get("track_index")
        topic_day = int(current.get("topic_day", current.get("day", 0)))
        total_in_track = int(current.get("total_days", 0))

        if total_in_track and topic_day >= total_in_track:
            return None

        for lesson in lessons[current_index + 1:]:
            if track_index is not None and lesson.get("track_index") != track_index:
                continue
            return lesson.get("title")
        return None

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    @staticmethod
    def _split_quiz_and_answers(quiz_body: str) -> tuple[str, str]:
        match = re.search(
            r"(?:^|\n)(Answers?(?:\s+Key)?):\s*\n",
            quiz_body,
            re.IGNORECASE,
        )
        if match:
            return quiz_body[: match.start()].strip(), quiz_body[match.end() :].strip()
        return quiz_body.strip(), ""

    @staticmethod
    def _count_mcq_questions(quiz_body: str) -> int:
        """Count MCQ question blocks (numbered question + A–D options)."""
        questions_text, _ = EmailGenerationAgent._split_quiz_and_answers(quiz_body)
        blocks = re.split(r"(?:^|\n)(?=\d+\.)", questions_text.strip())
        count = 0
        for block in blocks:
            if not block.strip():
                continue
            options = len(re.findall(r"^[ABCD][\.\)]", block, re.MULTILINE | re.IGNORECASE))
            if options >= 3:
                count += 1
        return count

    @staticmethod
    def _mcq_block_has_question_text(block: str) -> bool:
        """Return True when a numbered MCQ block includes question text before options."""
        block = block.strip()
        if not block:
            return False

        block_lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not block_lines:
            return False

        first_match = re.match(r"^(\d+)\.\s*(.*)$", block_lines[0])
        if not first_match:
            return False

        same_line_text = first_match.group(2).strip()
        if same_line_text and not re.match(
            r"^[ABCD][\.\)]", same_line_text, re.IGNORECASE
        ):
            return True

        for line in block_lines[1:]:
            if re.match(r"^[ABCD][\.\)]", line, re.IGNORECASE):
                break
            if line:
                return True
        return False

    @staticmethod
    def _mcq_blocks_missing_questions(quiz_body: str) -> list[str]:
        """List MCQ blocks that have options but no question sentence."""
        questions_text, _ = EmailGenerationAgent._split_quiz_and_answers(quiz_body)
        blocks = re.split(r"(?:^|\n)(?=\d+\.)", questions_text.strip())
        missing: list[str] = []
        for block in blocks:
            if not block.strip():
                continue
            options = len(re.findall(r"^[ABCD][\.\)]", block, re.MULTILINE | re.IGNORECASE))
            if options < 3:
                continue
            if not EmailGenerationAgent._mcq_block_has_question_text(block):
                number = re.match(r"^(\d+)\.", block.strip())
                label = number.group(1) if number else "?"
                missing.append(label)
        return missing

    @staticmethod
    def _default_mcq_question(number: str, track_topic: str, lesson_title: str) -> str:
        subject = lesson_title.strip() or track_topic.strip() or "today's lesson"
        templates = [
            f"Which of the following is correct regarding {subject}?",
            f"Which statement best applies to {subject}?",
            f"Based on this lesson, which of the following about {subject} is accurate?",
        ]
        idx = (max(int(number), 1) - 1) % len(templates)
        return templates[idx]

    @staticmethod
    def _repair_mcq_block(block: str, lesson_title: str, track_topic: str) -> str:
        """Insert a question sentence when the model outputs only 'N.' before options."""
        block = block.strip()
        if not block or EmailGenerationAgent._mcq_block_has_question_text(block):
            return block

        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            return block

        first_match = re.match(r"^(\d+)\.\s*(.*)$", lines[0])
        if not first_match:
            return block

        number = first_match.group(1)
        body_lines: list[str] = []
        if first_match.group(2).strip():
            body_lines.append(first_match.group(2).strip())
        body_lines.extend(lines[1:])

        option_start = next(
            (
                i
                for i, line in enumerate(body_lines)
                if re.match(r"^[ABCD][\.\)]", line, re.IGNORECASE)
            ),
            None,
        )
        if option_start is None:
            return block

        question = EmailGenerationAgent._default_mcq_question(
            number, track_topic, lesson_title
        )
        repaired = [f"{number}. {question}", *body_lines[option_start:]]
        return "\n".join(repaired)

    @staticmethod
    def _repair_mcq_section(
        content: str,
        lesson_title: str,
        track_topic: str,
    ) -> str:
        """Auto-fix MCQ blocks where the model omitted the question sentence."""
        match = re.search(
            r"Test Yourself\s*\n(.*?)(?=\n\nFurther Reading|\n\nWhat Is Next|\n\nWhat You Have|\Z)",
            content,
            re.DOTALL,
        )
        if not match:
            return content

        quiz_body = match.group(1)
        questions_text, answers_text = EmailGenerationAgent._split_quiz_and_answers(
            quiz_body
        )
        blocks = re.split(r"(?:^|\n)(?=\d+\.)", questions_text.strip())
        repaired_blocks: list[str] = []
        for block in blocks:
            if not block.strip():
                continue
            repaired_blocks.append(
                EmailGenerationAgent._repair_mcq_block(
                    block, lesson_title, track_topic
                )
            )

        if not repaired_blocks:
            return content

        new_questions = "\n\n".join(repaired_blocks)
        new_quiz = new_questions
        if answers_text.strip():
            new_quiz += "\n\nAnswers:\n" + answers_text.strip()

        return content[: match.start(1)] + new_quiz + content[match.end(1) :]

    @staticmethod
    def _count_mcq_answers(quiz_body: str) -> int:
        """Count answer lines in Answers section (or inline Answer: fallback)."""
        _, answers_text = EmailGenerationAgent._split_quiz_and_answers(quiz_body)
        if answers_text:
            return len(re.findall(r"^\d+\.\s+", answers_text, re.MULTILINE))
        return len(re.findall(r"^Answer:\s*", quiz_body, re.MULTILINE | re.IGNORECASE))

    @staticmethod
    def _ensure_further_reading(content: str, real_resources: list[dict]) -> str:
        """Replace Further Reading with verified URLs from enrichment (LLM often omits them)."""
        lines: list[str] = []
        for resource in real_resources:
            url = (resource.get("url") or "").strip()
            if not url:
                continue
            title = (resource.get("title") or "Resource").strip()
            lines.append(f"- {title} — {url}")

        if not lines:
            return content

        new_section = "Further Reading\n" + "\n".join(lines)
        match = re.search(
            r"Further Reading\s*\n.*?(?=\n\n(?:What Is Next Tomorrow|What You Have Accomplished)|\Z)",
            content,
            re.DOTALL,
        )
        if match:
            return content[: match.start()] + new_section + content[match.end() :]

        for label in ("What Is Next Tomorrow", "What You Have Accomplished"):
            idx = content.find(label)
            if idx != -1:
                return content[:idx] + new_section + "\n\n" + content[idx:]

        return content.rstrip() + "\n\n" + new_section

    @staticmethod
    def _validate_email(
        day: int,
        total_days: int,
        title: str,
        content: str,
        has_real_resources: bool = True,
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
            r"Try It Yourself\s*\n(.*?)(?:\n\nTest Yourself|\n\nFurther Reading|\Z)",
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

        # 4. Test Yourself must have MCQ quiz questions with answers
        if "Test Yourself" not in content:
            errors.append("Missing 'Test Yourself' MCQ quiz section.")
        else:
            quiz_match = re.search(
                r"Test Yourself\s*\n(.*?)(?:\n\nFurther Reading|\n\nWhat Is Next|\n\nWhat You Have|\Z)",
                content,
                re.DOTALL,
            )
            if quiz_match:
                quiz_body = quiz_match.group(1)
                question_count = EmailGenerationAgent._count_mcq_questions(quiz_body)
                answer_count = EmailGenerationAgent._count_mcq_answers(quiz_body)
                if question_count < 2:
                    errors.append(
                        "Test Yourself must include at least 2 MCQs. Each MCQ needs "
                        "a numbered question and four options (A–D)."
                    )
                elif answer_count < 2:
                    errors.append(
                        "Test Yourself must end with an Answers: section listing "
                        "at least 2 numbered answers (e.g. 1. B) explanation)."
                    )
                elif answer_count < question_count:
                    errors.append(
                        "Answers section must include one numbered answer for each MCQ."
                    )
                else:
                    missing_questions = EmailGenerationAgent._mcq_blocks_missing_questions(
                        quiz_body
                    )
                    if missing_questions:
                        errors.append(
                            "Each MCQ must include the question on the same line as the number "
                            f"(e.g. '1. What is X?'). Missing question text for: "
                            f"{', '.join(missing_questions)}."
                        )

        # 5. Further Reading must include real URLs when enrichment provided them
        if has_real_resources:
            further_match = re.search(
                r"Further Reading\s*\n(.*?)(?:\n\n(?:What Is Next Tomorrow|What You Have Accomplished)|\Z)",
                content,
                re.DOTALL,
            )
            if further_match:
                further_body = further_match.group(1)
                if not re.search(r"https?://", further_body):
                    errors.append(
                        "Further Reading must list verified URLs from enrichment resources."
                    )
            else:
                errors.append("Missing 'Further Reading' section.")

        # 6. Title keywords must appear in the body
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

        # 7. No cross-day repetition check (word overlap > 60% in intro paragraph)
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
        topic_day: int = int(lesson.get("topic_day", lesson.get("day", 0)))
        total_days: int = int(lesson.get("total_days", self.settings.max_learning_days))
        is_final_day: bool = lesson.get("is_final_day", topic_day == total_days)
        track_topic: str = lesson.get("track_topic", "")
        previous_titles: list[str] = lesson.get("previous_day_titles") or []

        if is_final_day:
            closing_label = "What You Have Accomplished"
            closing_instruction = (
                f"Write 3–4 sentences summarising the full {total_days}-day journey "
                f"on '{track_topic or lesson.get('title', '')}'. "
                "Mention key concepts covered across all days in THIS topic track only. "
                "This is the capstone — make it feel like a conclusion, not a teaser."
            )
        else:
            next_topic = (
                next_lesson_title
                if next_lesson_title
                else f"Day {topic_day + 1} in the {track_topic or 'learning'} track"
            )
            closing_label = "What Is Next Tomorrow"
            closing_instruction = f"One sentence introducing: {next_topic}"

        continuity_rule = ""
        if topic_day >= 2:
            prior = ", ".join(previous_titles) if previous_titles else "the previous day"
            continuity_rule = (
                f"\n- CONTINUITY RULE: This is Day {topic_day} of {total_days} "
                f"in the '{track_topic}' track. The learner has already completed: "
                f"{prior}. Do NOT re-introduce the topic from scratch. "
                "Include at least one sentence that explicitly builds on a concept "
                "from a previous day in this same track."
            )
        if topic_day >= 3:
            continuity_rule += (
                "\n- Reference and reinforce concepts taught on earlier days "
                "in this track. Later examples should connect back to prior lessons."
            )

        isolation_rule = ""
        if track_topic:
            isolation_rule = (
                f"\n- TOPIC ISOLATION: Cover ONLY '{track_topic}'. "
                "Do not mention, compare, or blend content from any other WLH topic."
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
                "Use ONLY these verified links (copy each line exactly as shown):\n"
                + resource_lines
                + "\nDo NOT tell the reader to search Google or Wikipedia."
            )
        else:
            reading_instruction = (
                f'No verified URLs available. Write: '
                f'"Search for \\"{lesson.get("title", "")}\\" on '
                f'GeeksForGeeks or Microsoft Learn."'
            )

        synthesis_rule = ""
        if is_final_day:
            synthesis_rule = (
                "\n\nFINAL DAY SYNTHESIS RULE:\n"
                f"This is Day {total_days} — the capstone for '{track_topic or lesson.get('title', '')}'.\n"
                "Do NOT introduce new standalone topics unrelated to this track.\n"
                f"The 'What You Will Learn Today' section must explicitly name concepts "
                f"from Days 1–{total_days - 1} in this track and explain how today connects them.\n"
                "The Try It Yourself must be a capstone activity combining concepts "
                "from at least 2 previous days in this track."
            )

        subject_line = (
            f"{track_topic} — Day {topic_day} - {lesson.get('title', '')}"
            if track_topic
            else f"Day {topic_day} - {lesson.get('title', '')}"
        )

        return f"""You are creating a micro-learning email for software engineers.

LESSON: Day {topic_day} of {total_days} in track "{track_topic or lesson.get('title', '')}" - {lesson.get("title", "")}
GLOBAL SEQUENCE DAY: {lesson.get("day", topic_day)}
IS FINAL DAY IN TRACK: {is_final_day}

{source_block}
{synthesis_rule}

Return ONLY a single valid JSON object. No markdown. No code fences. No text before or after the JSON.

The JSON must be exactly this shape:
{{
  "day": {lesson.get("day", topic_day)},
  "title": "{lesson.get("title", "")}",
  "subject": "{subject_line}",
  "email_content": "FULL EMAIL TEXT HERE AS A SINGLE STRING"
}}

CRITICAL JSON RULES:
1. The entire response is ONE JSON object. Nothing before {{. Nothing after }}.
2. email_content is a SINGLE STRING VALUE enclosed in double-quotes.
3. Inside email_content, use \\n for line breaks. NEVER use a real newline inside the string.
4. Do NOT use markdown formatting (**bold**, ## headers) inside JSON values.
5. Do NOT truncate. Write the complete email before closing the JSON.

email_content must contain this exact structure (use \\n for every line break):

Subject: {subject_line}\\n\\n
What You Will Learn Today\\n
<2-3 specific sentences drawn from the source content. Name actual concepts from THIS topic — no generic filler.>\\n\\n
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
Test Yourself\\n
<MCQ quiz with EXACTLY 3 questions first, then ALL answers grouped at the end. Format:\\n
CRITICAL: Put the full question on the SAME LINE as the number — never a blank line after the number.\\n
1. <question ending with ?>\\n
A) <option>\\n
B) <option>\\n
C) <option>\\n
D) <option>\\n\\n
2. <full question on this line?>\\n
A) ...\\nB) ...\\nC) ...\\nD) ...\\n\\n
3. <full question on this line?>\\n
A) ...\\nB) ...\\nC) ...\\nD) ...\\n\\n
Answers:\\n
1. <letter>) <short explanation>\\n
2. <letter>) <short explanation>\\n
3. <letter>) <short explanation>>\\n\\n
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
- Test Yourself MCQs must cover distinct concepts from Core Concept and Key Takeaways — not repeat the title verbatim.
- Each MCQ must have exactly 4 plausible options (A–D); only one correct answer.
- Generate exactly 3 key takeaways and exactly 3 MCQ questions.
- Put ALL answers only in the Answers: block at the end — not under individual questions.
- Total length: 450–550 words inside email_content.{continuity_rule}{isolation_rule}"""