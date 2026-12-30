"""Cuts a document into sections and pieces. Used by ingest.py and by uploads."""
import os
import re

from dotenv import load_dotenv

load_dotenv()

# all-MiniLM-L6-v2 reads about 256 tokens (roughly 1,000 characters) and ignores the rest
MAX_CHARS = int(os.getenv("CHUNK_CHARS", "1000"))
HEADING = re.compile(r"^#{2,6} +(.+)$", re.M)


def split_sections(text):
    """Returns (heading, content) pairs. Level 1 is the page title and is skipped."""
    text = "\n".join(
        line for line in text.splitlines() if not line.startswith(("Source:", "License:"))
    )
    matches = list(HEADING.finditer(text))
    sections = []
    first = text[: matches[0].start()] if matches else text
    first = re.sub(r"^# .+$", "", first, flags=re.M).strip()
    if first:
        sections.append(("Introduction", first))
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        content = text[match.end():end].strip()
        if content:
            sections.append((match.group(1).strip(), content))
    return sections


def split_long(content):
    """Cuts content into pieces of at most MAX_CHARS, breaking between lines."""
    pieces, current = [], ""
    for line in content.splitlines():
        while len(line) > MAX_CHARS:
            if current:
                pieces.append(current)
                current = ""
            pieces.append(line[:MAX_CHARS])
            line = line[MAX_CHARS:]
        if current and len(current) + len(line) + 1 > MAX_CHARS:
            pieces.append(current)
            current = ""
        current = f"{current}\n{line}" if current else line
    if current.strip():
        pieces.append(current)
    return pieces
