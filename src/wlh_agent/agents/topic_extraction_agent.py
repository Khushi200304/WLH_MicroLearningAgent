import asyncio
import json

from wlh_agent.agents.base import BaseAgent
from wlh_agent.core.json_parser import loads_model_json
from wlh_agent.schemas import ExtractedTopic, TranscriptRecord, coerce_list_of_dicts


class TopicExtractionAgent(BaseAgent):
    name = "topic_extraction_agent"
    description = "Extracts topic metadata from WLH transcripts."
    instructions = (
        "You are a Weekly Learning Hour topic extraction agent. "
        "Use only the supplied transcript as your source of truth. "
        "Extract every named concept, tool, agent, event, stage, framework, "
        "metric, quantified result, and real-world example — do not summarise "
        "or compress. Preserve specific names and numbers exactly as spoken. "
        "Return only valid JSON. Do not wrap the response in markdown. "
        "Escape all newlines inside JSON string values."
    )

    async def extract(self, transcript_data: TranscriptRecord) -> ExtractedTopic:
        transcript = transcript_data.get("transcript", "")
        max_chars = self.settings.max_transcript_chars
        chunks = []
        if len(transcript) > max_chars:
            for i in range(0, len(transcript), max_chars):
                chunks.append(transcript[i:i+max_chars])
        else:
            chunks = [transcript]

        merged_result = {
            "file_name": transcript_data.get("file_name", ""),
            "speaker_name": transcript_data.get("speaker_name", ""),
            "presentation_title": "",
            "main_topic": "",
            "five_line_summary": "",
            "named_entities": [],
            "quantified_results": [],
            "demos": [],
            "best_practices": [],
            "key_subtopics": []
        }

        for i, chunk in enumerate(chunks):
            if i > 0:
                await asyncio.sleep(2)  # Delay to avoid rate limits between chunks

            chunk_data = dict(transcript_data)
            chunk_data["transcript"] = chunk
            prompt = self._build_prompt(chunk_data)
            
            response = await self.run_prompt(prompt)
            result = loads_model_json(response.text)

            if not merged_result["presentation_title"] and result.get("presentation_title"):
                merged_result["presentation_title"] = result["presentation_title"]
            if not merged_result["main_topic"] and result.get("main_topic"):
                merged_result["main_topic"] = result["main_topic"]
            if not merged_result["five_line_summary"] and result.get("five_line_summary"):
                merged_result["five_line_summary"] = result["five_line_summary"]
            
            merged_result["named_entities"].extend(result.get("named_entities", []))
            merged_result["quantified_results"].extend(result.get("quantified_results", []))
            merged_result["demos"].extend(coerce_list_of_dicts(result.get("demos", []), "demos"))
            merged_result["best_practices"].extend(result.get("best_practices", []))
            merged_result["key_subtopics"].extend(
                coerce_list_of_dicts(result.get("key_subtopics", []), "key_subtopics")
            )

        # Deduplicate
        merged_result["named_entities"] = list(dict.fromkeys(merged_result["named_entities"]))
        merged_result["quantified_results"] = list(dict.fromkeys(merged_result["quantified_results"]))
        merged_result["best_practices"] = list(dict.fromkeys(merged_result["best_practices"]))

        # Validate that extraction is not too shallow
        self._validate_extraction(merged_result, transcript_data.get("file_name", ""))

        return merged_result

    async def extract_many(
        self, transcripts: list[TranscriptRecord]
    ) -> list[ExtractedTopic]:
        results: list[ExtractedTopic] = []
        for transcript_data in transcripts:
            results.append(await self.extract(transcript_data))
        return results

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_extraction(result: dict, file_name: str) -> None:
        """
        Raise ValueError if the extraction is too shallow.
        These are generic checks — they apply to any transcript.
        """
        errors: list[str] = []

        subtopics = result.get("key_subtopics", [])

        # 1. Must extract at least 2 subtopics per transcript
        if len(subtopics) < 2:
            errors.append(
                f"Only {len(subtopics)} subtopics extracted — expected at least 2. "
                "Every major section of the transcript must become a subtopic."
            )

        # 2. Every subtopic must have specific_details populated
        for st in subtopics:
            if not st.get("specific_details"):
                errors.append(
                    f"Subtopic '{st.get('title', '?')}' has no specific_details. "
                    "Named concepts, tools, events, or examples must be listed."
                )
            if not st.get("key_concepts"):
                errors.append(
                    f"Subtopic '{st.get('title', '?')}' has no key_concepts list."
                )

        # 3. named_entities must not be empty
        if not result.get("named_entities"):
            errors.append(
                "named_entities is empty — all named tools, agents, frameworks, "
                "events, and stages from the transcript must be listed here."
            )

        if errors:
            raise ValueError(
                f"Shallow extraction for '{file_name}': " + " | ".join(errors)
            )

    # ------------------------------------------------------------------
    # Prompt
    # ------------------------------------------------------------------

    def _build_prompt(self, transcript_data: TranscriptRecord) -> str:
        transcript = transcript_data.get("transcript", "")

        safe_payload = dict(transcript_data)
        safe_payload["transcript"] = transcript

        return f"""
Extract ALL learning content from this transcript. Do not summarise or compress.
Every named concept, tool, agent, event, stage, framework, number, and example
must be preserved exactly as spoken.

Input:
{json.dumps(safe_payload, indent=2, ensure_ascii=False)}

Return this exact JSON shape:

{{
  "file_name": "{transcript_data.get("file_name", "")}",
  "speaker_name": "{transcript_data.get("speaker_name", "")}",
  "presentation_title": "",
  "main_topic": "",

  "named_entities": [
    "<every named tool, agent, framework, event, stage, platform, or command mentioned>"
  ],

  "quantified_results": [
    "<every specific number, percentage, time saving, or measurable outcome mentioned>"
  ],

  "key_subtopics": [
    {{
      "title": "<section or concept name>",
      "description": "<2-3 sentence explanation of what this section covers>",
      "key_concepts": [
        "<specific concept, mechanism, or principle — one per item, named exactly as spoken>"
      ],
      "specific_details": [
        "<a concrete detail, example, command, config property, stage name, or number from this section>"
      ],
      "real_world_example": "<a specific scenario, demo, or case study from the transcript if one exists>"
    }}
  ],

  "demos": [
    {{
      "title": "<demo name>",
      "what_was_shown": "<what the speaker demonstrated step by step>",
      "outcome": "<what result or output was produced>"
    }}
  ],

  "best_practices": [
    "<specific recommendation or best practice stated by the speaker>"
  ],

  "five_line_summary": "<5 sentences covering the full arc of the presentation>"
}}

Extraction rules — follow ALL of these:

1. NAMED ENTITIES: List every named thing — tool names, agent names, event names,
   stage names, framework names, CLI commands, platform names, file names.
   Example: session_start, pre_tool_use, Speckit, Cloud CLI, GV, May, Hotel Analyzer.
   Never group them as "various tools" or "multiple agents" — list each one separately.

2. SUBTOPICS: Create one subtopic entry for every major section the speaker covers.
   Minimum 2 subtopics per excerpt. If the speaker covers 7 topics, extract 7.
   Never merge two different sections into one subtopic.

3. KEY CONCEPTS per subtopic: List every distinct concept from that section.
   If the speaker lists 6 production use cases, all 6 must appear as separate
   key_concept entries — not collapsed into "production use cases".

4. SPECIFIC DETAILS per subtopic: Include the concrete specifics:
   - Lifecycle event names (session_start, pre_tool_use, on_error...)
   - Config property names (type, command, cwd, timeout, bash, windows, osx...)
   - Stage names (Constitution, Specify, Clarify, Plan, Tasks, Validate, Implement...)
   - Actual numbers (30% size reduction, 12 reviewer agents, 37 tasks, 5 clarifying questions...)
   - File names or paths (session.log, .github/hooks/, copilot/ folder...)

5. QUANTIFIED RESULTS: Extract every number and outcome with units.
   Examples: "30% model size reduction", "migrations from weeks to days",
   "12 theme-specific reviewer agents", "delivered in 1 day", "37 tasks generated".

6. DEMOS: If the speaker showed a live demo, extract it separately with
   what was shown step by step and what the output was.

7. BEST PRACTICES: If the speaker explicitly stated recommendations or best
   practices, list each one as a separate item — do not merge them.

8. FIVE LINE SUMMARY: Must name specific tools/concepts from the transcript.
   Bad:  "The speaker discussed agent hooks and their benefits."
   Good: "Shahid explains why AI agent instructions fail (context dilution,
          novel task framing, adversarial inputs) and how hooks — YAML configs
          at session_start, pre_tool_use, and on_error — solve this..."

9. DO NOT INVENT: Only extract what the speaker actually said.
   Do not add concepts from general knowledge.
"""