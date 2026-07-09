import asyncio
import json
import re

from wlh_agent.agents.base import BaseAgent
from wlh_agent.core.json_parser import loads_model_json
from wlh_agent.core.transcript_chunker import (
    build_lesson_keywords,
    extract_lesson_transcript,
)
from wlh_agent.core.vector_store import PptVectorStore
from wlh_agent.core.web_fetcher import (
    fetch_gfg_for_all_lessons,
    fetch_ms_learn_for_all_lessons,
    fetch_wikipedia_for_all_lessons,
)
from wlh_agent.schemas import EnrichedLesson, ExtractedTopic, LearningPlan, TranscriptRecord


class KnowledgeEnrichmentAgent(BaseAgent):
    name = "knowledge_enrichment_agent"
    description = (
        "Extracts deep, specific content from the source transcript for each lesson "
        "and fetches real web resources from GFG, MS Learn, and Wikipedia."
    )
    instructions = (
        "You are a learning content specialist for software engineers. "
        "You receive transcript excerpts and web content. "
        "Extract specific, detailed, accurate content — names, mechanisms, steps, examples. "
        "Be specific, not generic. Return only valid JSON. No markdown code blocks."
    )

    async def enrich_all(
        self,
        learning_plan: LearningPlan,
        transcript_text: str,
        transcripts: list[TranscriptRecord] | None = None,
        extracted_topics: list[ExtractedTopic] | None = None,
        vector_store: PptVectorStore | None = None,
        session_id: str = "",
    ) -> list[EnrichedLesson]:
        lessons = learning_plan.get("daily_lessons", [])
        main_topic = learning_plan.get("selected_learning_topic", "")
        transcripts = transcripts or []
        extracted_topics = extracted_topics or []

        chunk_size = self.settings.max_transcript_chunk
        min_score = self.settings.web_relevance_min_score

        lesson_contexts: list[tuple[dict, str, list[str]]] = []
        keywords_by_day: dict[int, list[str]] = {}

        for lesson in lessons:
            day = int(lesson.get("day", 0))
            if transcripts and extracted_topics:
                target_transcript = _resolve_lesson_transcript(
                    lesson, transcripts, extracted_topics
                )
                if target_transcript:
                    chunk, matched = extract_lesson_transcript(
                        lesson, [target_transcript], extracted_topics, chunk_size
                    )
                else:
                    chunk, matched = extract_lesson_transcript(
                        lesson, transcripts, extracted_topics, chunk_size
                    )
                keywords = build_lesson_keywords(lesson, matched)
            else:
                chunk = transcript_text[: self.settings.max_transcript_chars]
                keywords = build_lesson_keywords(lesson, None)

            day = int(lesson.get("day", 0))
            keywords_by_day[day] = keywords
            lesson_contexts.append((lesson, chunk, keywords))

        self.logger.info(
            "Enrichment inputs: lessons=%d main_topic='%s' chunked=%s",
            len(lessons),
            main_topic,
            bool(transcripts and extracted_topics),
        )

        gfg_by_day, ms_by_day, wiki_by_day = await asyncio.gather(
            fetch_gfg_for_all_lessons(
                lessons, main_topic, keywords_by_day, min_score
            ),
            fetch_ms_learn_for_all_lessons(
                lessons, main_topic, keywords_by_day, min_score
            ),
            fetch_wikipedia_for_all_lessons(lessons, main_topic),
        )

        enriched = []
        for lesson, transcript_chunk, keywords in lesson_contexts:
            day = lesson.get("day", 0)
            gfg = gfg_by_day.get(day, [])
            ms = ms_by_day.get(day, [])
            wiki = wiki_by_day.get(day, {})
            self.logger.info(
                "Enrichment fetch day=%s title='%s' keywords=%s gfg=%d ms=%d",
                day,
                lesson.get("title", ""),
                keywords[:5],
                len(gfg),
                len(ms),
            )
            result = await self._enrich_one(lesson, transcript_chunk, gfg, ms, wiki)
            ppt_context = ""
            if vector_store and session_id:
                query_string = (
                    f"{lesson.get('title', '')} "
                    f"{lesson.get('description', '')} "
                    f"{' '.join(keywords)}"
                ).strip()
                ppt_context = vector_store.query(
                    session_id=session_id,
                    query_text=query_string,
                    n_results=5,
                )
            result["ppt_context"] = ppt_context
            self._log_enrichment_result(result)
            enriched.append(result)

        return enriched

    async def _enrich_one(
        self,
        lesson: dict,
        transcript_chunk: str,
        gfg_resources: list[dict],
        ms_resources: list[dict],
        wiki_result: dict,
    ) -> EnrichedLesson:
        prompt = _build_prompt(
            lesson,
            transcript_chunk,
            gfg_resources,
            ms_resources,
            wiki_result,
            self.settings.deep_content_max_words,
        )
        try:
            response = await self.run_prompt(prompt)
            llm_result = loads_model_json(response.text)
        except Exception as exc:
            self.logger.warning("Enrichment failed day=%d: %s", lesson.get("day"), exc)
            llm_result = {"deep_content": "", "web_context": ""}

        return _assemble(
            lesson, llm_result, gfg_resources, ms_resources, wiki_result, transcript_chunk
        )

    def _log_enrichment_result(self, lesson: EnrichedLesson) -> None:
        deep_words = len((lesson.get("deep_content") or "").split())
        web_words = len((lesson.get("web_context") or "").split())
        resources = len(lesson.get("real_resources", []))
        excerpt_chars = len(lesson.get("transcript_excerpt") or "")
        self.logger.info(
            "Enrichment output day=%s excerpt_chars=%d deep_words=%d web_words=%d resources=%d",
            lesson.get("day"),
            excerpt_chars,
            deep_words,
            web_words,
            resources,
        )
        if deep_words < 60:
            self.logger.warning(
                "Enrichment day=%s has limited transcript-derived deep_content (%d words)",
                lesson.get("day"),
                deep_words,
            )
        if resources and web_words < 25:
            self.logger.warning(
                "Enrichment day=%s fetched resources but web_context is short (%d words)",
                lesson.get("day"),
                web_words,
            )


def _resolve_lesson_transcript(
    lesson: dict,
    transcripts: list[TranscriptRecord],
    extracted_topics: list[ExtractedTopic],
) -> TranscriptRecord | None:
    source_file = lesson.get("source_file_name")
    if source_file:
        for transcript in transcripts:
            if transcript.get("file_name") == source_file:
                return transcript

    track_index = int(lesson.get("track_index") or 0)
    if track_index > 0 and track_index - 1 < len(transcripts):
        return transcripts[track_index - 1]

    topic_file = ""
    if track_index > 0 and track_index - 1 < len(extracted_topics):
        topic_file = extracted_topics[track_index - 1].get("file_name", "")
    if topic_file:
        for transcript in transcripts:
            if transcript.get("file_name") == topic_file:
                return transcript

    return None


def _build_prompt(
    lesson: dict,
    transcript_text: str,
    gfg_resources: list[dict],
    ms_resources: list[dict],
    wiki_result: dict,
    deep_content_max_words: int = 400,
) -> str:
    if gfg_resources:
        gfg_block = "\n".join(
            f"  - {r['title']} — {r['url']}"
            + (f"\n    Excerpt: {r['excerpt'][:700]}" if r.get("excerpt") else "")
            for r in gfg_resources
        )
    else:
        gfg_block = "None fetched."

    if ms_resources:
        ms_block = "MICROSOFT LEARN:\n" + "\n\n".join(
            f"  [{r['title']}] {r['url']}\n  {r.get('content', '')[:1200]}"
            for r in ms_resources
        )
    else:
        ms_block = ""

    wiki_block = ""
    if wiki_result and wiki_result.get("extract"):
        wiki_block = (
            "WIKIPEDIA:\n"
            f"  Title: {wiki_result.get('title', '')}\n"
            f"  URL: {wiki_result.get('url', '')}\n"
            f"  Extract: {wiki_result.get('extract', '')}"
        )

    return f"""You are extracting rich learning content for a micro-learning email.

LESSON:
{json.dumps(lesson, indent=2, ensure_ascii=False)}

SOURCE TRANSCRIPT EXCERPT (PRIMARY — this day's WLH session section):
{transcript_text}

GEEKSFORGEEKS RESOURCES (filtered for relevance to this lesson):
{gfg_block}

{ms_block}

{wiki_block}

YOUR JOB:
Extract and synthesize content that will power a 5-minute-read micro-learning email.

1. deep_content ({deep_content_max_words} words):
   Start from the transcript excerpt — names, mechanisms, steps, speaker examples.
   Then ADD depth from web sources where they extend the transcript (patterns, docs,
   official definitions, production guidance) without repeating generic intro material.
   Do NOT pad with generic AI tutorials, Java, SDLC, or unrelated software-dev content.
   Include when present: named concepts, framework/stage/event names, numbered steps,
   failure scenarios, mechanism details, and speaker-specific examples.

2. web_context (150-250 words):
   Summarize ONLY what GFG/MS Learn added BEYOND what the transcript already covers.
   Include as much detailed technical depth, examples, and specifics as possible from the web sources.
   Mention source names only when they contributed useful, relevant context.
   Empty string "" if web fetches returned nothing useful.

Return ONLY valid JSON — no markdown, no code fences, no trailing commas:
{{
  "deep_content": "string with up to {deep_content_max_words} words — transcript first, web extends",
  "web_context": "150-250 word summary of web-only additions, or empty string"
}}"""


def _build_web_context_fallback(
    gfg_resources: list[dict],
    ms_resources: list[dict],
    wiki_result: dict,
) -> str:
    parts: list[str] = []
    for r in gfg_resources:
        excerpt = (r.get("excerpt") or "").strip()
        title = r.get("title", "article")
        if excerpt:
            parts.append(f"GeeksForGeeks ({title}): {excerpt[:200]}")
        elif r.get("url"):
            parts.append(f"GeeksForGeeks ({title}): {r['url']}")
    for r in ms_resources:
        content = (r.get("content") or "").strip()
        title = r.get("title", "module")
        if content:
            parts.append(f"Microsoft Learn ({title}): {content[:200]}")
        elif r.get("url"):
            parts.append(f"Microsoft Learn ({title}): {r['url']}")
    if wiki_result and wiki_result.get("extract"):
        parts.append(f"Wikipedia: {wiki_result['extract'][:200]}")
    if not parts:
        return ""
    combined = " ".join(parts)
    words = combined.split()
    return " ".join(words[:110])


def _build_deep_content_fallback(
    lesson: dict,
    transcript_text: str,
    web_context: str,
) -> str:
    title = lesson.get("title", "")
    description = lesson.get("description", "")
    tokens = {
        w
        for w in re.findall(r"\b[a-zA-Z0-9]{4,}\b", f"{title} {description}".lower())
        if w not in {"introduction", "understanding", "creating", "advanced", "learn", "delve"}
    }
    sentences = re.split(r"(?<=[.!?])\s+", transcript_text.strip())
    matched = [
        s.strip()
        for s in sentences
        if s.strip() and any(token in s.lower() for token in tokens)
    ]
    source_summary = " ".join(matched[:4])[:900]
    parts = [
        f"{title}: {description}".strip(": "),
        source_summary,
        web_context,
    ]
    return " ".join(part for part in parts if part).strip()


def _assemble(
    lesson: dict,
    llm_result: dict,
    gfg_resources: list[dict],
    ms_resources: list[dict],
    wiki_result: dict,
    transcript_chunk: str,
) -> EnrichedLesson:
    web_context = (llm_result.get("web_context") or "").strip()
    if not web_context:
        web_context = _build_web_context_fallback(gfg_resources, ms_resources, wiki_result)

    real_resources = []

    for r in gfg_resources:
        if r.get("url", "").startswith("https://www.geeksforgeeks.org"):
            real_resources.append({
                "title": r.get("title", "GeeksForGeeks"),
                "url": r["url"],
                "source": "geeksforgeeks",
            })

    for r in ms_resources:
        if r.get("url", ""):
            real_resources.append({
                "title": r.get("title", "Microsoft Learn"),
                "url": r["url"],
                "source": "microsoft_learn",
            })

    if wiki_result and wiki_result.get("url"):
        real_resources.append({
            "title": f"Wikipedia: {wiki_result.get('title', '')}",
            "url": wiki_result["url"],
            "source": "wikipedia",
        })

    deep_content = (llm_result.get("deep_content") or "").strip()
    if len(deep_content.split()) < 40:
        deep_content = _build_deep_content_fallback(lesson, transcript_chunk, web_context)

    return {
        **lesson,
        "deep_content": deep_content,
        "web_context": web_context,
        "transcript_excerpt": transcript_chunk,
        "real_resources": real_resources,
        "ppt_context": lesson.get("ppt_context", ""),
    }
