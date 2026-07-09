import re
from pathlib import Path

text = Path(__file__).with_name("clipchamp-voiceover-script.txt").read_text(encoding="utf-8")
blocks = [b.strip() for b in text.split("\n\n") if b.strip() and not b.strip().startswith("[")]
total = 0
for i, block in enumerate(blocks, 1):
    words = len(re.findall(r"[A-Za-z0-9']+", block))
    secs = round(words / 135 * 60)
    total += words
    print(f"Section {i}: {words} words (~{secs}s)")
print(f"TOTAL: {total} words (~{round(total/135*60)}s = {round(total/135*60)//60}:{round(total/135*60)%60:02d})")
