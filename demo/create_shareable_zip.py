"""Create a shareable WLH_admin.zip excluding secrets and heavy generated data."""
from __future__ import annotations

import fnmatch
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / "WLH_admin.zip"

EXCLUDE_DIR_NAMES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "output",
    "uploads",
    "chroma_db",
    "chroma",
    "chromadb",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
}

EXCLUDE_FILE_NAMES = {
    ".env",
    "recipients.json",
    "wlh_agent.db",
}

EXCLUDE_FILE_PATTERNS = (
    "*.pyc",
    "*.pyo",
    "*.db",
    "*.sqlite",
    "*.sqlite3",
)


def should_exclude(path: Path, rel: Path) -> bool:
    if rel.name in EXCLUDE_FILE_NAMES:
        return True
    for part in rel.parts:
        if part in EXCLUDE_DIR_NAMES:
            return True
    for pattern in EXCLUDE_FILE_PATTERNS:
        if fnmatch.fnmatch(rel.name, pattern):
            return True
    return False


def main() -> None:
    if OUT.exists():
        OUT.unlink()

    file_count = 0
    with zipfile.ZipFile(OUT, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(ROOT.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT)
            if should_exclude(path, rel):
                continue
            arcname = Path("WLH_admin") / rel
            zf.write(path, arcname.as_posix())
            file_count += 1

    size_mb = OUT.stat().st_size / (1024 * 1024)
    print(f"Created: {OUT}")
    print(f"Files:   {file_count}")
    print(f"Size:    {size_mb:.2f} MB")
    print(f"Built:   {datetime.now().isoformat(timespec='seconds')}")


if __name__ == "__main__":
    main()
