import logging
import re
from pathlib import Path

from docx import Document
try:
    from pptx import Presentation
except ImportError:
    Presentation = None

from wlh_agent.schemas import TranscriptRecord


class TranscriptProcessingAgent:
    name = "transcript_processing_agent"
    description = "Extracts clean transcript text and speaker metadata from WLH source files and parses corresponding presentation slides."

    def __init__(self):
        self.logger = logging.getLogger(f"wlh_agent.{self.name}")

    def extract_from_docx(self, file_path: str | Path) -> TranscriptRecord:
        path = Path(file_path).resolve()
        document = Document(path)

        lines: list[str] = []
        for paragraph in document.paragraphs:
            text = self._clean_transcript_line(paragraph.text.strip())
            if text:
                lines.append(text)

        speaker_name = self._extract_speaker_name(lines[0]) if lines else ""
        transcript_content = "\n".join(lines)

        return {
            "file_name": path.name,
            "speaker_name": speaker_name,
            "transcript": transcript_content,
            "path": str(path),
        }

    def _extract_text_from_pptx(self, file_path: Path) -> str:
        if Presentation is None:
            self.logger.warning("python-pptx not installed, skipping PPTX parsing")
            return ""

        try:
            prs = Presentation(file_path)
            slides_text = []
            for i, slide in enumerate(prs.slides):
                slide_content = []
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text:
                        slide_content.append(shape.text.strip())
                if slide_content:
                    slides_text.append(f"Slide {i + 1}:\n" + "\n".join(slide_content))
            return "\n\n".join(slides_text)
        except Exception as exc:
            self.logger.warning("failed to extract text from PPTX %s: %s", file_path.name, exc)
            return ""

    @staticmethod
    def _topic_title_from_filename(file_path: Path) -> str:
        stem = file_path.stem
        if stem.endswith("-en-US"):
            stem = stem[: -len("-en-US")]
        return stem.strip() or file_path.name

    def _ppt_record_from_path(self, ppt_path: Path) -> dict | None:
        slides_text = self._extract_text_from_pptx(ppt_path)
        if not slides_text.strip():
            return None
        return {
            "file_name": ppt_path.name,
            "topic_title": self._topic_title_from_filename(ppt_path),
            "slides_text": slides_text,
        }

    def extract_ppt_records(self, folder_path: str | Path) -> list[dict]:
        folder = Path(folder_path).resolve()
        if not folder.exists():
            raise FileNotFoundError(f"Docs folder does not exist: {folder}")

        ppts_dir = folder / "ppts"
        if not ppts_dir.exists():
            return []

        records: list[dict] = []
        for ppt_path in sorted(ppts_dir.glob("*.pptx")):
            record = self._ppt_record_from_path(ppt_path)
            if record:
                records.append(record)
        return records

    def extract_from_folder(
        self, folder_path: str | Path
    ) -> tuple[list[TranscriptRecord], list[dict]]:
        folder = Path(folder_path).resolve()
        results: list[TranscriptRecord] = []

        if not folder.exists():
            raise FileNotFoundError(f"Docs folder does not exist: {folder}")

        transcripts_dir = folder / "transcripts"
        docs_dir = transcripts_dir if transcripts_dir.exists() else folder

        for file_path in sorted(docs_dir.glob("*.docx")):
            try:
                results.append(self.extract_from_docx(file_path))
            except Exception as exc:
                self.logger.warning("failed to extract %s: %s", file_path.name, exc)

        ppt_records = self.extract_ppt_records(folder)
        return results, ppt_records

    @staticmethod
    def _clean_transcript_line(text: str) -> str:
        return re.sub(r"^\d+:\d{2}\s*", "", text).strip()

    @staticmethod
    def _extract_speaker_name(first_line: str) -> str:
        match = re.search(r"-\s*([^-]+?)(?:\s*-en-US)?$", first_line)
        if match:
            return match.group(1).strip()
        return ""
