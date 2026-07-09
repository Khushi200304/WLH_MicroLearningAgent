"""
Generate AI voiceover MP3 files for the WLH Admin demo video.

Uses Microsoft Edge TTS (free, no API key).

Usage:
  pip install edge-tts
  python demo/generate_voiceover.py
  python demo/generate_voiceover.py --voice en-IN-NeerjaNeural
  python demo/generate_voiceover.py --list-voices
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

try:
    import edge_tts
except ImportError:
    print("Install edge-tts first: pip install edge-tts", file=sys.stderr)
    sys.exit(1)

DEMO_DIR = Path(__file__).resolve().parent
SEGMENTS_FILE = DEMO_DIR / "voiceover_segments.json"
OUTPUT_DIR = DEMO_DIR / "audio"
FULL_TRACK = DEMO_DIR / "wlh_admin_demo_voiceover.mp3"

# Professional voices (change with --voice)
DEFAULT_VOICE = "en-IN-NeerjaNeural"
DEFAULT_RATE = "+5%"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


async def list_voices(filter_text: str = "en-") -> None:
    voices = await edge_tts.list_voices()
    for v in voices:
        if filter_text.lower() in v["ShortName"].lower():
            print(f"{v['ShortName']:30}  {v['Gender']:8}  {v['Locale']}")


async def synthesize_segment(
    segment_id: str,
    text: str,
    voice: str,
    rate: str,
    out_dir: Path,
) -> Path:
    out_path = out_dir / f"{segment_id}.mp3"
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(str(out_path))
    print(f"  wrote {out_path.name}")
    return out_path


async def merge_with_ffmpeg(segment_paths: list[Path], output: Path) -> bool:
    """Concatenate MP3 segments using ffmpeg if available."""
    import shutil
    import subprocess
    import tempfile

    if not shutil.which("ffmpeg"):
        return False

    list_file = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            list_file = Path(f.name)
            for p in segment_paths:
                escaped = str(p.resolve()).replace("'", "'\\''")
                f.write(f"file '{escaped}'\n")

        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-c",
            "copy",
            str(output),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        print(f"\nMerged full track: {output}")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        print(f"\nCould not merge with ffmpeg: {exc}", file=sys.stderr)
        return False
    finally:
        if list_file and list_file.exists():
            list_file.unlink()


async def main() -> None:
    parser = argparse.ArgumentParser(description="Generate WLH Admin demo voiceover")
    parser.add_argument("--voice", default=DEFAULT_VOICE, help="Edge TTS voice name")
    parser.add_argument("--rate", default=DEFAULT_RATE, help="Speech rate, e.g. +5%% or -10%%")
    parser.add_argument("--list-voices", action="store_true", help="List English voices and exit")
    parser.add_argument(
        "--pause-ms",
        type=int,
        default=800,
        help="Silence between segments in merged track (ffmpeg only)",
    )
    args = parser.parse_args()

    if args.list_voices:
        await list_voices()
        return

    if not SEGMENTS_FILE.exists():
        print(f"Missing {SEGMENTS_FILE}", file=sys.stderr)
        sys.exit(1)

    segments = json.loads(SEGMENTS_FILE.read_text(encoding="utf-8"))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Voice: {args.voice}")
    print(f"Generating {len(segments)} segments into {OUTPUT_DIR}\n")

    paths: list[Path] = []
    for seg in segments:
        seg_id = seg["id"]
        text = seg["text"].strip()
        if not text:
            continue
        path = await synthesize_segment(seg_id, text, args.voice, args.rate, OUTPUT_DIR)
        paths.append(path)

    merged = await merge_with_ffmpeg(paths, FULL_TRACK)
    if not merged:
        print("\nSegment MP3s are ready. To merge manually:")
        print("  Install ffmpeg, then re-run this script")
        print("  Or import segments into CapCut / Clipchamp in order (01 → 08)")

    # Write SRT-style cue file for video editors
    cues_path = DEMO_DIR / "voiceover_cues.txt"
    lines = ["WLH Admin Demo — sync screen actions to these segments\n"]
    for seg in segments:
        lines.append(f"[{seg['id']}] Screen: {seg['screen']}")
        lines.append(seg["text"])
        lines.append("")
    cues_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Cue sheet: {cues_path}")


if __name__ == "__main__":
    asyncio.run(main())
