"""Pure voice-command parsing (no Qt/audio imports, so it is easy to test)."""
import re

APP_RE = r"(claude|chat\s?g\s?p\s?t)"


def norm_app(word):
    return "claude" if "claude" in word.lower() else "chatgpt"


def parse(text, has_buffer, sleep_phrases):
    """Return (kind, value). kind is one of: sleep, open, read, ask, text."""
    t = text.lower().strip()
    if any(p in t for p in sleep_phrases):
        return ("sleep", None)
    m = re.match(rf"^(?:open|launch|switch to)\s+{APP_RE}\b", t)
    if m and not has_buffer:
        return ("open", norm_app(m.group(1)))
    if not has_buffer and re.fullmatch(r"(?:read|say) (?:that|it)(?: again)?|repeat that", t):
        return ("read", None)
    m = re.match(rf"^ask\s+{APP_RE}\s*(.*)$", t)
    if m:
        return ("ask", (norm_app(m.group(1)), m.group(2).strip()))
    return ("text", t)
