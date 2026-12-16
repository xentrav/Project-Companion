"""Offline text-to-speech using the Windows built-in voices (SAPI5) via pyttsx3."""
import re


def _com_init():
    """pyttsx3's Windows voices use COM, which must be initialised in every thread that uses it."""
    try:
        import pythoncom
        pythoncom.CoInitialize()
        return pythoncom
    except Exception:
        return None


def _com_done(pythoncom):
    if pythoncom is not None:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def list_voices():
    import pyttsx3
    com = _com_init()
    try:
        engine = pyttsx3.init()
        try:
            return [(v.id, v.name) for v in engine.getProperty("voices")]
        finally:
            try:
                engine.stop()
            except Exception:
                pass
    finally:
        _com_done(com)


def speak(cfg, text, should_stop=None):
    """Speak text sentence by sentence so it can be interrupted via should_stop()."""
    import pyttsx3
    com = _com_init()
    try:
        engine = pyttsx3.init()
        try:
            engine.setProperty("rate", int(cfg.get("tts_rate", 175)))
            engine.setProperty("volume", float(cfg.get("tts_volume", 1.0)))
            if cfg.get("tts_voice_id"):
                engine.setProperty("voice", cfg["tts_voice_id"])
            for sentence in re.split(r"(?<=[.!?])\s+", text):
                if should_stop and should_stop():
                    break
                if sentence.strip():
                    engine.say(sentence)
                    engine.runAndWait()
        finally:
            try:
                engine.stop()
            except Exception:
                pass
    finally:
        _com_done(com)
