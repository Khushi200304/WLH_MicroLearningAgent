"""ChromaDB vector store for PPT slide content (per-session RAG)."""
from __future__ import annotations

import logging
import re
from pathlib import Path

logger = logging.getLogger("wlh_agent.vector_store")

_COLLECTION_NAME = "ppt_slides"
_SLIDE_SPLIT_RE = re.compile(r"(?=\n\nSlide |\nSlide )")


def _sanitize_id_part(value: str) -> str:
    return re.sub(r"[^\w\-]", "_", value.strip()) or "unknown"


def _split_slides(slides_text: str) -> list[str]:
    text = slides_text.strip()
    if not text:
        return []
    parts = _SLIDE_SPLIT_RE.split(text)
    chunks = [p.strip() for p in parts if p.strip()]
    return chunks if chunks else [text]


class PptVectorStore:
    def __init__(self, persist_dir: Path):
        import chromadb
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

        persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(persist_dir))
        self._collection = self._client.get_or_create_collection(
            name=_COLLECTION_NAME,
            embedding_function=DefaultEmbeddingFunction(),
        )

    def ingest_slides(self, session_id: str, topic_title: str, slides_text: str) -> int:
        chunks = _split_slides(slides_text)
        if not chunks:
            return 0

        safe_session = _sanitize_id_part(session_id)
        safe_topic = _sanitize_id_part(topic_title)
        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict] = []

        for i, chunk in enumerate(chunks):
            ids.append(f"{safe_session}_{safe_topic}_{i}")
            documents.append(chunk)
            metadatas.append({
                "session_id": session_id,
                "topic_title": topic_title,
                "slide_index": i,
            })

        self._collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
        return len(chunks)

    def query(self, session_id: str, query_text: str, n_results: int = 5) -> str:
        if not query_text.strip():
            return ""
        if self._collection.count() == 0:
            return ""

        try:
            result = self._collection.query(
                query_texts=[query_text],
                n_results=n_results,
                where={"session_id": session_id},
            )
        except Exception as exc:
            logger.warning("ChromaDB query failed for session %s: %s", session_id, exc)
            return ""

        documents = result.get("documents") or [[]]
        if not documents or not documents[0]:
            return ""
        return "\n---\n".join(documents[0])

    def delete_session(self, session_id: str) -> None:
        try:
            self._collection.delete(where={"session_id": session_id})
        except Exception as exc:
            logger.warning("ChromaDB delete_session failed for %s: %s", session_id, exc)


def try_create_ppt_vector_store(persist_dir: Path) -> PptVectorStore | None:
    try:
        return PptVectorStore(persist_dir)
    except Exception as exc:
        logger.warning("ChromaDB unavailable: %s", exc)
        return None
