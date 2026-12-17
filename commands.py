"""Pure voice-command parsing (no Qt/audio imports, so it is easy to test)."""
import re

APP_RE = r"(claude|chat\s?g\s?p\s?t)"
_FILLER = r"(?:(?:ok|okay|please|now|hey|companion)\s+)*"
_TAIL = r"(?:\s+(?:please|now|companion))*"


def norm_app(word):
    return "claude" if "claude" in word.lower() else "chatgpt"


def is_phrase(text, phrases):
    """True only if the WHOLE utterance is one of the phrases (optionally with filler like 'okay'/'please').
    This stops 'how do I shut down windows' from shutting the app down."""
    t = re.sub(r"[^\w\s]", "", text.lower()).strip()
    for phrase in phrases:
        phrase = phrase.lower().strip()
        if phrase and re.fullmatch(_FILLER + re.escape(phrase) + _TAIL, t):
            return True
    return False


def contains_wake(text, wake):
    """True only if the complete wake phrase appears as consecutive words in a FINAL recognition result."""
    target = wake.lower().split()
    words = [w for w in text.lower().split() if w != "[unk]"]
    n = len(target)
    return n > 0 and any(words[i:i + n] == target for i in range(len(words) - n + 1))


def parse(text, has_buffer, sleep_phrases, shutdown_phrases=()):
    """Return (kind, value). kind is one of: shutdown, sleep, open, read, ask, text."""
    t = text.lower().strip()
    if is_phrase(t, shutdown_phrases):
        return ("shutdown", None)
    if is_phrase(t, sleep_phrases):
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
