"""Turns a reply into spoken-friendly chunks that end on sentence boundaries (pure text; easy to test)."""
import re

CODE_NOTE = "Code block skipped."


def clean_line(line):
    line = re.sub(r"https?://\S+", "link", line)
    line = re.sub(r"`([^`]*)`", r"\1", line)
    line = re.sub(r"^\s*(?:[#>]+|[-*\u2022]+)\s+", "", line)   # heading / quote / bullet markers
    line = re.sub(r"[*_#>|~]", "", line)
    return re.sub(r"\s+", " ", line).strip()


def split_sentences(text):
    """Sentences, also breaking at line ends so list items and headings stay separate."""
    out = []
    for line in re.sub(r"```.*?```", f"\n{CODE_NOTE}\n", text, flags=re.S).splitlines():
        line = clean_line(line)
        if not line:
            continue
        marker = re.match(r"^(\d+[.)])\s+(.*)$", line)          # "1. Apples": keep the number with its item
        prefix, body = (marker.group(1), marker.group(2)) if marker else ("", line)
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", body) if p.strip()]
        if prefix and parts:
            parts[0] = f"{prefix} {parts[0]}"
        out.extend(parts)
    return out


def speech_chunks(text, chunk_chars=700):
    """Chunks of about chunk_chars characters, each ending at the end of a sentence."""
    chunk_chars = max(50, int(chunk_chars))
    chunks, current = [], ""
    for sentence in split_sentences(text):
        while len(sentence) > chunk_chars * 1.5:                  # one huge run-on sentence: cut at a space
            cut = sentence.rfind(" ", 0, chunk_chars)
            cut = cut if cut > 0 else chunk_chars
            piece, sentence = sentence[:cut].strip(), sentence[cut:].strip()
            if current:
                chunks.append(current)
                current = ""
            chunks.append(piece)
        if current and len(current) + 1 + len(sentence) > chunk_chars:
            chunks.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks
