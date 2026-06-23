import json
from pathlib import Path
from typing import Any


class JsonArtifactStore:
    def __init__(self, output_dir: Path):
        self.output_dir = output_dir

    def write(self, file_name: str, data: Any) -> Path:
        path = self.output_dir / file_name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            json.dump(data, file, indent=4, ensure_ascii=False)
        return path

