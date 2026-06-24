"""
web_fetcher.py — fetches real learning resources from GFG and MS Learn.

Search strategy (v3):
  - Build DDGS queries from lesson-specific keywords (from extracted WLH subtopics).
  - Fetch GFG + MS Learn via Jina Reader.
  - Score each result against lesson keywords; drop weak matches.
  - Reject known false-positive titles (generic tutorials unrelated to the lesson).

Wikipedia:
  - Blocked at the corporate network level (403). Calls are skipped gracefully.
"""
import asyncio
import logging
import re

import httpx

from wlh_agent.core.transcript_chunker import (
    count_keyword_hits,
    passes_web_relevance,
    score_web_relevance,
)

try:
    from ddgs import DDGS
except ImportError:
    try:
        from duckduckgo_search import DDGS
    except ImportError:
        DDGS = None  # type: ignore[misc, assignment]

logger = logging.getLogger("wlh_agent.web_fetcher")

JINA_PREFIX = "https://r.jina.ai/"

_TOPIC_ALIASES: dict[str, str] = {
    "sdd": "spec driven development",
    "speckit": "spec kit spec driven development",
    "fmt": "functional mapping table",
    "fmp": "functional model page",
    "maf": "microsoft analytics framework",
    "wlh": "weekly learning hour",
    "llm": "large language model",
    "rag": "retrieval augmented generation",
    "api": "application programming interface",
}

_FALSE_POSITIVE_TERMS: set[str] = {
    "syntax directed",
    "compiler design",
    "compiler",
    "grammar",
    "android tutorial",
    "android development",
    ".net framework",
    "introduction to .net",
    "c# tutorial",
    "java tutorial",
    "introduction to java",
    "java agent programming",
    "spring boot",
    "microservices",
    "software development life cycle",
    "sdlc",
    "cloud security benchmark",
    "html tutorial",
    "css tutorial",
    "sql tutorial",
    "operating system",
    "data structure",
    "react hooks",
    "javascript hooks",
    "git hooks",
}


def _expand_aliases(text: str) -> str:
    lowered = text.lower()
    for abbrev, full_form in _TOPIC_ALIASES.items():
        lowered = re.sub(rf"\b{re.escape(abbrev)}\b", full_form, lowered)
    return lowered


_STOP_WORDS = {
    "introduction", "to", "the", "and", "of", "a", "an", "in", "for", "with",
    "on", "at", "by", "from", "into", "about", "how", "what", "core", "concepts",
    "practical", "application", "advanced", "real", "world", "integration",
    "usage", "understanding", "limitations", "default", "creating", "create",
    "learn", "tutorial", "guide", "overview", "beginners", "users", "software",
    "development", "through", "implementing", "autonomous",
}


def _keyword_set(text: str) -> set[str]:
    expanded = _expand_aliases(text.lower())
    return {
        w
        for w in re.findall(r"\b[a-z0-9]{3,}\b", expanded)
        if w not in _STOP_WORDS
    }


def _extract_keywords(text: str, max_words: int = 6) -> str:
    expanded = _expand_aliases(text.lower())
    words = [w for w in re.findall(r"\b[a-z0-9]+\b", expanded) if w not in _STOP_WORDS]
    return " ".join(words[:max_words])


def _build_search_queries(
    lesson_title: str,
    main_topic: str = "",
    search_keywords: list[str] | None = None,
) -> list[str]:
    queries: list[str] = []

    if search_keywords:
        specific = " ".join(search_keywords[:5])
        if specific:
            queries.append(specific)
        if len(search_keywords) > 3:
            queries.append(" ".join(search_keywords[:3]))

    title_kw = _extract_keywords(lesson_title, max_words=6)

    if main_topic:
        main_kw = _extract_keywords(main_topic, max_words=3)
        title_words = set(title_kw.split())
        extra = [w for w in main_kw.split() if w not in title_words]
        if extra:
            queries.append(f"{' '.join(title_kw.split()[:4])} {' '.join(extra[:2])}".strip())

    if title_kw:
        queries.append(title_kw)
        short = " ".join(title_kw.split()[:3])
        if short and short != title_kw:
            queries.append(short)

    if not queries:
        queries.append(_expand_aliases(lesson_title.lower())[:60])

    seen: set[str] = set()
    unique: list[str] = []
    for q in queries:
        q = q.strip()
        if q and q not in seen:
            seen.add(q)
            unique.append(q)
    return unique


def _build_search_query(lesson_title: str, main_topic: str = "") -> str:
    return _build_search_queries(lesson_title, main_topic)[0]


def _is_relevant_result(
    result_text: str,
    lesson_title: str,
    main_topic: str = "",
    search_keywords: list[str] | None = None,
) -> bool:
    result_lower = result_text.lower()
    topic_text = " ".join(
        part for part in (lesson_title, main_topic, " ".join(search_keywords or [])) if part
    ).strip()
    topic_lower = topic_text.lower()

    for fp_term in _FALSE_POSITIVE_TERMS:
        if fp_term in result_lower and fp_term not in topic_lower:
            logger.info(
                "Relevance filter: rejected '%s' (false-positive term: '%s')",
                result_text[:80],
                fp_term,
            )
            return False

    topic_tokens = _keyword_set(topic_text)
    if search_keywords:
        topic_tokens |= _keyword_set(" ".join(search_keywords))

    result_tokens = _keyword_set(result_text)
    overlap = result_tokens & topic_tokens
    if topic_tokens and len(overlap) == 0:
        logger.info(
            "Relevance filter: rejected '%s' (no topic token overlap)",
            result_text[:80],
        )
        return False
    return True


def _ddgs_search(query: str, max_results: int = 8) -> list[dict]:
    if DDGS is None:
        logger.warning(
            "DDGS not installed — run: pip install ddgs>=9.0.0 — GFG/MS Learn skipped"
        )
        return []
    try:
        return list(DDGS().text(query, max_results=max_results))
    except Exception as exc:
        logger.warning("DDGS search failed for '%s': %s", query, exc)
        return []


async def _jina_fetch(url: str, client: httpx.AsyncClient, max_chars: int = 1200) -> str:
    try:
        jina_url = JINA_PREFIX + url.replace("https://", "").replace("http://", "")
        resp = await client.get(
            jina_url,
            headers={"User-Agent": "Mozilla/5.0", "Accept": "text/plain"},
            timeout=20,
        )
        if resp.status_code == 200:
            return resp.text[:max_chars].strip()
        logger.info("Jina returned %d for '%s'", resp.status_code, url)
    except Exception as exc:
        logger.warning("Jina fetch failed for '%s': %s", url, exc)
    return ""


def _collect_gfg_urls(
    raw: list[dict],
    lesson_title: str,
    main_topic: str,
    search_keywords: list[str] | None,
    seen: set[str],
    max_results: int,
) -> list[tuple[str, str]]:
    gfg_urls: list[tuple[str, str]] = []
    for r in raw:
        url = r.get("href", "")
        title = r.get("title", lesson_title)
        relevance_text = f"{title} {r.get('body', '')}"
        if (
            "geeksforgeeks.org/" in url
            and "/search/" not in url
            and "/tag/" not in url
            and "/category/" not in url
            and url not in seen
            and _is_relevant_result(relevance_text, lesson_title, main_topic, search_keywords)
        ):
            seen.add(url)
            gfg_urls.append((title, url))
        if len(gfg_urls) >= max_results:
            break
    return gfg_urls


def _filter_fetched_results(
    results: list[dict],
    search_keywords: list[str],
    relevance_min_score: float,
    body_key: str,
) -> list[dict]:
    if not search_keywords:
        return results

    filtered: list[dict] = []
    for item in results:
        body = item.get(body_key, "") or ""
        title = item.get("title", "")
        if passes_web_relevance(title, body, search_keywords, relevance_min_score):
            filtered.append(item)
        else:
            hits = count_keyword_hits(title, body, search_keywords)
            score = score_web_relevance(title, body, search_keywords)
            logger.info(
                "Keyword relevance filter: rejected '%s' (hits=%d score=%.2f min=%.2f)",
                title or item.get("url", ""),
                hits,
                score,
                relevance_min_score,
            )
    return filtered


async def fetch_gfg_resources(
    lesson_title: str,
    main_topic: str = "",
    max_results: int = 6,
    search_keywords: list[str] | None = None,
    relevance_min_score: float = 0.15,
) -> list[dict]:
    loop = asyncio.get_event_loop()
    gfg_urls: list[tuple[str, str]] = []
    seen: set[str] = set()

    for query in _build_search_queries(lesson_title, main_topic, search_keywords):
        ddgs_query = f"{query} site:geeksforgeeks.org"
        logger.info("GFG query: %s", ddgs_query)
        raw = await loop.run_in_executor(None, lambda q=ddgs_query: _ddgs_search(q))
        gfg_urls.extend(
            _collect_gfg_urls(
                raw, lesson_title, main_topic, search_keywords, seen,
                max_results - len(gfg_urls),
            )
        )
        if len(gfg_urls) >= max_results:
            break

    if not gfg_urls:
        logger.info("GFG: no relevant results for lesson='%s'", lesson_title)
        return []

    results: list[dict] = []
    async with httpx.AsyncClient(follow_redirects=True) as client:
        for title, url in gfg_urls:
            excerpt = await _jina_fetch(url, client, max_chars=2500)
            results.append({
                "title": title,
                "url": url,
                "excerpt": excerpt,
                "source": "geeksforgeeks",
            })

    keywords = search_keywords or []
    results = _filter_fetched_results(
        results, keywords, relevance_min_score, body_key="excerpt"
    )

    logger.info("GFG: kept %d relevant articles for lesson='%s'", len(results), lesson_title)
    return results


def _collect_ms_urls(
    raw: list[dict],
    lesson_title: str,
    main_topic: str,
    search_keywords: list[str] | None,
    seen: set[str],
    max_results: int,
) -> list[tuple[str, str]]:
    ms_urls: list[tuple[str, str]] = []
    for r in raw:
        url = r.get("href", "")
        title = r.get("title", lesson_title)
        relevance_text = f"{title} {r.get('body', '')}"
        if (
            "learn.microsoft.com" in url
            and url not in seen
            and _is_relevant_result(relevance_text, lesson_title, main_topic, search_keywords)
        ):
            seen.add(url)
            ms_urls.append((title, url))
        if len(ms_urls) >= max_results:
            break
    return ms_urls


async def fetch_ms_learn_resources(
    lesson_title: str,
    main_topic: str = "",
    max_results: int = 4,
    search_keywords: list[str] | None = None,
    relevance_min_score: float = 0.15,
) -> list[dict]:
    loop = asyncio.get_event_loop()
    ms_urls: list[tuple[str, str]] = []
    seen: set[str] = set()

    for query in _build_search_queries(lesson_title, main_topic, search_keywords):
        ddgs_query = f"{query} site:learn.microsoft.com"
        logger.info("MS Learn query: %s", ddgs_query)
        raw = await loop.run_in_executor(None, lambda q=ddgs_query: _ddgs_search(q))
        ms_urls.extend(
            _collect_ms_urls(
                raw, lesson_title, main_topic, search_keywords, seen,
                max_results - len(ms_urls),
            )
        )
        if len(ms_urls) >= max_results:
            break

    if not ms_urls:
        logger.info("MS Learn: no relevant results for lesson='%s'", lesson_title)
        return []

    results: list[dict] = []
    async with httpx.AsyncClient(follow_redirects=True) as client:
        for title, url in ms_urls:
            content = await _jina_fetch(url, client, max_chars=4000)
            results.append({
                "title": title,
                "url": url,
                "content": content,
                "source": "microsoft_learn",
            })

    keywords = search_keywords or []
    results = _filter_fetched_results(
        results, keywords, relevance_min_score, body_key="content"
    )

    logger.info("MS Learn: kept %d pages for lesson='%s'", len(results), lesson_title)
    return results


async def fetch_wikipedia_summary(lesson_title: str) -> dict:  # noqa: ARG001
    logger.debug("Wikipedia fetch skipped (network block) for '%s'", lesson_title)
    return {}


async def fetch_gfg_for_all_lessons(
    lessons: list[dict],
    main_topic: str,
    keywords_by_day: dict[int, list[str]] | None = None,
    relevance_min_score: float = 0.15,
) -> dict[int, list[dict]]:
    async def _one(lesson: dict) -> tuple[int, list[dict]]:
        day = lesson["day"]
        kw = (keywords_by_day or {}).get(day, [])
        return (
            day,
            await fetch_gfg_resources(
                lesson_title=lesson.get("title", ""),
                main_topic=lesson.get("track_topic") or main_topic,
                search_keywords=kw,
                relevance_min_score=relevance_min_score,
            ),
        )

    pairs = await asyncio.gather(*[_one(l) for l in lessons], return_exceptions=True)
    return {
        day: res
        for pair in pairs
        if isinstance(pair, tuple)
        for day, res in [pair]
    }


async def fetch_ms_learn_for_all_lessons(
    lessons: list[dict],
    main_topic: str,
    keywords_by_day: dict[int, list[str]] | None = None,
    relevance_min_score: float = 0.15,
) -> dict[int, list[dict]]:
    async def _one(lesson: dict) -> tuple[int, list[dict]]:
        day = lesson["day"]
        kw = (keywords_by_day or {}).get(day, [])
        return (
            day,
            await fetch_ms_learn_resources(
                lesson_title=lesson.get("title", ""),
                main_topic=lesson.get("track_topic") or main_topic,
                search_keywords=kw,
                relevance_min_score=relevance_min_score,
            ),
        )

    pairs = await asyncio.gather(*[_one(l) for l in lessons], return_exceptions=True)
    return {
        day: res
        for pair in pairs
        if isinstance(pair, tuple)
        for day, res in [pair]
    }


async def fetch_wikipedia_for_all_lessons(
    lessons: list[dict],
    _main_topic: str,
) -> dict[int, dict]:
    return {lesson["day"]: {} for lesson in lessons}
