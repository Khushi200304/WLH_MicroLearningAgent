import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    project_root: Path
    docs_dir: Path
    uploads_dir: Path
    output_dir: Path
    chroma_persist_dir: Path
    database_file: Path
    scheduler_send_hour: int
    scheduler_timezone: str
    ollama_model: str
    ollama_base_url: str
    groq_model: str
    groq_base_url: str
    groq_api_key: str | None
    llm_provider_order: tuple[str, ...]
    max_transcript_chars: int
    max_transcript_chunk: int
    web_relevance_min_score: float
    deep_content_max_words: int
    min_learning_days: int
    max_learning_days: int
    log_level: str
    smtp_host: str
    smtp_port: int
    smtp_username: str | None
    smtp_password: str | None
    smtp_from_email: str | None
    smtp_use_tls: bool
    smtp_use_ssl: bool


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_path(value: str | os.PathLike[str], project_root: Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return (project_root / path).resolve()


def load_settings(env_file: Path | None = None) -> Settings:
    env_path = env_file or PROJECT_ROOT / ".env"
    load_dotenv(env_path, override=True)

    provider_order = tuple(
        provider.strip().lower()
        for provider in os.getenv("LLM_PROVIDER_ORDER", "groq").split(",")
        if provider.strip()
    )

    return Settings(
        project_root=PROJECT_ROOT,
        docs_dir=_resolve_path(os.getenv("DOCS_DIR", "docs"), PROJECT_ROOT),
        uploads_dir=_resolve_path(os.getenv("UPLOADS_DIR", "uploads"), PROJECT_ROOT),
        output_dir=_resolve_path(os.getenv("OUTPUT_DIR", "output"), PROJECT_ROOT),
        chroma_persist_dir=_resolve_path(
            os.getenv("CHROMA_PERSIST_DIR", "./chroma_db"),
            PROJECT_ROOT,
        ),
        scheduler_send_hour=int(os.getenv("SCHEDULER_SEND_HOUR", "9")),
        scheduler_timezone=os.getenv("SCHEDULER_TIMEZONE", "Asia/Kolkata"),
        database_file=_resolve_path(
            os.getenv("DATABASE_FILE", "wlh_agent.db"),
            PROJECT_ROOT,
        ),
        ollama_model=os.getenv("OLLAMA_MODEL", "gemma3:latest"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
        groq_model=os.getenv(
            "GROQ_MODEL",
            os.getenv("MODEL_NAME", "llama-3.3-70b-versatile"),
        ),
        groq_base_url=os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
        groq_api_key=os.getenv("GROQ_API_KEY"),
        llm_provider_order=provider_order or ("groq",),
        max_transcript_chars=int(os.getenv("MAX_TRANSCRIPT_CHARS", "8000")),
        max_transcript_chunk=int(os.getenv("MAX_TRANSCRIPT_CHUNK", "3000")),
        web_relevance_min_score=float(os.getenv("WEB_RELEVANCE_MIN_SCORE", "0.15")),
        deep_content_max_words=int(os.getenv("DEEP_CONTENT_MAX_WORDS", "180")),
        min_learning_days=int(os.getenv("MIN_LEARNING_DAYS", "3")),
        max_learning_days=int(os.getenv("MAX_LEARNING_DAYS", "5")),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        smtp_host=os.getenv("SMTP_HOST", ""),
        smtp_port=int(os.getenv("SMTP_PORT", "587")),
        smtp_username=os.getenv("SMTP_USERNAME"),
        smtp_password=(os.getenv("SMTP_PASSWORD") or "").replace(" ", "") or None,
        smtp_from_email=os.getenv("SMTP_FROM_EMAIL"),
        smtp_use_tls=_env_bool("SMTP_USE_TLS", True),
        smtp_use_ssl=_env_bool("SMTP_USE_SSL", False),
    )
