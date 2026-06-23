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

    def extract_from_docx(self, file_path: str | Path, ppt_text: str = "") -> TranscriptRecord:
        path = Path(file_path).resolve()
        document = Document(path)

        lines: list[str] = []
        for paragraph in document.paragraphs:
            text = self._clean_transcript_line(paragraph.text.strip())
            if text:
                lines.append(text)

        speaker_name = self._extract_speaker_name(lines[0]) if lines else ""
        
        transcript_content = "\n".join(lines)
        if ppt_text:
            transcript_content = f"=== TRANSCRIPT ===\n{transcript_content}\n\n=== PRESENTATION SLIDES ===\n{ppt_text}"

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

    def extract_from_folder(self, folder_path: str | Path) -> list[TranscriptRecord]:
        folder = Path(folder_path).resolve()
        results: list[TranscriptRecord] = []

        if not folder.exists():
            raise FileNotFoundError(f"Docs folder does not exist: {folder}")

        # Check for transcripts subdir (new structure) or use root folder (old structure)
        transcripts_dir = folder / "transcripts"
        docs_dir = transcripts_dir if transcripts_dir.exists() else folder
        ppts_dir = folder / "ppts"

        for file_path in sorted(docs_dir.glob("*.docx")):
            try:
                ppt_text = ""
                # Check for corresponding PPTX file
                if ppts_dir.exists():
                    ppt_name = file_path.with_suffix(".pptx").name
                    ppt_path = ppts_dir / ppt_name
                    if ppt_path.exists():
                        ppt_text = self._extract_text_from_pptx(ppt_path)

                results.append(self.extract_from_docx(file_path, ppt_text))
            except Exception as exc:
                self.logger.warning("failed to extract %s: %s", file_path.name, exc)

        return results

    @staticmethod
    def _clean_transcript_line(text: str) -> str:
        return re.sub(r"^\d+:\d{2}\s*", "", text).strip()

    @staticmethod
    def _extract_speaker_name(first_line: str) -> str:
        match = re.search(r"-\s*([^-]+?)(?:\s*-en-US)?$", first_line)
        if match:
            return match.group(1).strip()
        return ""

