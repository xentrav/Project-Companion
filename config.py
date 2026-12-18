"""Settings storage. Everything lives in a local JSON file; nothing is sent anywhere."""
import json
import os
from copy import deepcopy
from pathlib import Path

CONFIG_VERSION = 5
BASE_DIR = Path(__file__).resolve().parent
MODEL_PREFERENCE = [
    "vosk-model-en-us-0.22-lgraph",   # more accurate (optional download)
    "vosk-model-en-us-0.22",
    "vosk-model-small-en-us-0.15",     # default small model
]

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "ProjectCompanion"
CONFIG_FILE = APP_DIR / "config.json"

DEFAULTS = {
    "config_version": CONFIG_VERSION,
    "first_run_done": False,      # the setup wizard runs once
    "wake_phrase": "hey companion",
    "sleep_phrases": ["go to sleep", "stop listening"],       # these and shutdown_phrases both switch fully OFF
    "shutdown_phrases": ["shut down", "turn off"],            # (microphone closed until you press Start)
    "send_phrases": ["send it", "send message", "send that"], # say one when your message is finished
    "cancel_phrases": ["cancel that", "never mind", "scratch that"],
    "endpoint_delay": 1.2,       # seconds of silence the recognizer waits before closing a phrase
    "model_path": "auto",         # "auto" = best model found in the models folder
    "mic_device": None,          # None = system default
    "mic_sensitivity": 0.75,     # 0..1, wake-word noise filter only (never applied while dictating)
    "mic_gain": 1.0,             # volume boost for quiet microphones (1.0 = none)
    "tidy_text": True,           # capitalise, fix "I", add . or ? before sending
    "tts_voice_id": None,        # None = system default voice
    "tts_rate": 175,             # words per minute
    "tts_volume": 1.0,           # 0..1
    "silence_timeout": 3.0,      # fallback: send after this much silence if you never say "send it"
    "listen_timeout": 8.0,       # seconds of silence before returning to standby
    "overlay_opacity": 0.9,
    "overlay_visible": True,
    "read_responses": True,
    "read_chunk_chars": 700,     # read this much of a reply at a time; "read more" continues
    "target": "claude",
    "response_wait_max": 120,    # give up waiting for a reply after this many seconds
    "poll_interval": 2.0,
    "first_text_timeout": 30,    # give up on the copy shortcut if it captured nothing after this many seconds
    "uia_fallback": True,        # if the shortcut captures nothing, read the reply text from the app window
    "refocus_for_reply": True,   # bring the app to the front to copy its reply (only when you've been idle 3 s)
    "stable_polls": 3,           # reply is "done" when unchanged for this many polls
    "apps": {
        "claude": {
            "label": "Claude",
            "window_title": "Claude",
            "launch": "",        # path to the .exe or a shell: URI; blank = Start-menu search
            "copy_keys": "ctrl+shift+c",  # shortcut that copies the latest reply
            "focus_keys": "",    # optional shortcut that focuses the prompt box
            "tray_first": True,  # try the system-tray icon before launching / searching
        },
        "chatgpt": {
            "label": "ChatGPT",
            "window_title": "ChatGPT",
            "launch": "",
            "copy_keys": "ctrl+shift+c",
            "focus_keys": "",
            "tray_first": True,
        },
    },
}


def _merge(base, override):
    out = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as fh:
            saved = json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return deepcopy(DEFAULTS)
    cfg = _merge(DEFAULTS, saved)
    version = saved.get("config_version", 1)
    if version < 2 and cfg["model_path"] == "models/vosk-model-small-en-us-0.15":
        # Older versions saved the small model's path explicitly; switch to "auto" once so a better
        # model, if installed, is used. After this the user's own choice in Settings is respected.
        cfg["model_path"] = "auto"
    if version < 3 and abs(float(cfg["silence_timeout"]) - 1.6) < 1e-6:
        cfg["silence_timeout"] = 3.0   # the old 1.6 s cut sentences short
    if version < 4 and not cfg["apps"]["claude"]["copy_keys"].strip():
        cfg["apps"]["claude"]["copy_keys"] = "ctrl+shift+c"   # Claude's "copy last response" shortcut
    if version < 5 and "first_run_done" not in saved:
        cfg["first_run_done"] = True      # someone who already had a config does not need the first-run wizard
    cfg["config_version"] = CONFIG_VERSION
    return cfg


def resolve_model(value):
    """Turn the model_path setting into a real folder. 'auto' picks the best model that is installed."""
    if value in (None, "", "auto"):
        for name in MODEL_PREFERENCE:
            candidate = BASE_DIR / "models" / name
            if candidate.exists():
                return candidate
        return BASE_DIR / "models" / MODEL_PREFERENCE[-1]   # not installed; used in the error message
    path = Path(value)
    return path if path.is_absolute() else BASE_DIR / path


def list_models():
    folder = BASE_DIR / "models"
    if not folder.exists():
        return []
    return sorted(d.name for d in folder.iterdir() if d.is_dir())


def save(cfg):
    APP_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)
