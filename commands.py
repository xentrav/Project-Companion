"""Pure voice-command parsing (no Qt/audio imports, so it is easy to test)."""
import difflib
import re

APP_RE = r"(claude|chat\s?g\s?p\s?t)"
_FILLER = r"(?:(?:ok|okay|please|now|hey|companion)\s+)*"
_TAIL = r"(?:\s+(?:please|now|companion))*"


def norm_app(word):
    return "claude" if "claude" in word.lower() else "chatgpt"


def _clean(text):
    return re.sub(r"[^\w\s]", "", text.lower()).strip()


def _core(t):
    """Strip filler words ('okay', 'please', ...) from both ends."""
    t = re.sub(rf"^{_FILLER}", "", t)
    return re.sub(rf"{_TAIL}$", "", t).strip()


def is_phrase(text, phrases):
    """True only if the WHOLE utterance is one of the phrases (optionally with filler like 'okay'/'please').
    Small mishearings are tolerated ('go to sleeps'). 'how do I shut down windows' is NOT a match."""
    core = _core(_clean(text))
    for phrase in phrases:
        phrase = phrase.lower().strip()
        if not phrase:
            continue
        if core == phrase or difflib.SequenceMatcher(None, core, phrase).ratio() >= 0.85:
            return True
    return False


def ends_with_phrase(text, phrases):
    """If the utterance ends with one of the phrases, return what came before it (may be ''), else None."""
    t = _clean(text)
    for phrase in phrases:
        phrase = phrase.lower().strip()
        if phrase and t.endswith(" " + phrase):
            return t[: -len(phrase)].strip()
    return None


def contains_wake(text, wake):
    """True only if the complete wake phrase appears as consecutive words in a FINAL recognition result."""
    target = wake.lower().split()
    words = [w for w in text.lower().split() if w != "[unk]"]
    n = len(target)
    return n > 0 and any(words[i:i + n] == target for i in range(len(words) - n + 1))


def parse(text, has_buffer, sleep_phrases, shutdown_phrases=(), send_phrases=(), cancel_phrases=()):
    """Return (kind, value). kind is one of: shutdown, cancel, send, open, read, more, ask, text.
    'shutdown' covers both the sleep and shut-down phrases (they both switch the app fully off)."""
    t = text.lower().strip()
    if is_phrase(t, list(shutdown_phrases) + list(sleep_phrases)):
        return ("shutdown", None)
    if is_phrase(t, cancel_phrases):
        return ("cancel", None)
    if is_phrase(t, send_phrases):
        return ("send", "")
    head = ends_with_phrase(t, send_phrases)
    if head is not None:
        return ("send", head)
    m = re.match(rf"^(?:open|launch|switch to)\s+{APP_RE}\b", t)
    if m and not has_buffer:
        return ("open", norm_app(m.group(1)))
    if not has_buffer and re.fullmatch(r"(?:read|say) (?:that|it)(?: again)?|repeat that", t):
        return ("read", None)
    if not has_buffer and re.fullmatch(r"(?:read|tell me) more|(?:keep reading|continue(?: reading)?|go on|carry on)", _clean(t)):
        return ("more", None)
    m = re.match(rf"^ask\s+{APP_RE}\s*(.*)$", t)
    if m:
        return ("ask", (norm_app(m.group(1)), m.group(2).strip()))
    return ("text", t)


_QUESTION_WORDS = ("what", "why", "how", "who", "whom", "whose", "when", "where", "which", "can", "could",
                   "would", "will", "should", "is", "are", "am", "do", "does", "did", "was", "were", "have", "has")


def tidy(text):
    """Speech recognition gives lowercase text with no punctuation; make it read like a typed message."""
    t = re.sub(r"\s+", " ", text).strip()
    if not t:
        return t
    t = re.sub(r"\bi\b", "I", t)
    t = t[0].upper() + t[1:]
    if t[-1] not in ".?!":
        t += "?" if t.split()[0].lower().strip("'") in _QUESTION_WORDS else "."
    return t
