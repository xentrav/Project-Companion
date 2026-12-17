"""Settings storage. Everything lives in a local JSON file; nothing is sent anywhere."""
import json
import os
from copy import deepcopy
from pathlib import Path

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "ProjectCompanion"
CONFIG_FILE = APP_DIR / "config.json"

DEFAULTS = {
    "wake_phrase": "hey companion",
    "sleep_phrases": ["go to sleep", "stop listening"],       # back to standby (mic stays open for the wake phrase)
    "shutdown_phrases": ["shut down", "turn off"],            # fully off: microphone closed
    "model_path": "models/vosk-model-small-en-us-0.15",
    "mic_device": None,          # None = system default
    "mic_sensitivity": 0.75,      # 0..1, higher = picks up quieter speech
    "tts_voice_id": None,        # None = system default voice
    "tts_rate": 175,             # words per minute
    "tts_volume": 1.0,           # 0..1
    "silence_timeout": 1.6,      # seconds of silence before the message is sent
    "listen_timeout": 8.0,       # seconds of silence before returning to standby
    "overlay_opacity": 0.9,
    "read_responses": True,
    "max_read_chars": 1500,
    "target": "claude",
    "response_wait_max": 120,    # give up waiting for a reply after this many seconds
    "poll_interval": 2.0,
    "stable_polls": 3,           # reply is "done" when unchanged for this many polls
    "apps": {
        "claude": {
            "label": "Claude",
            "window_title": "Claude",
            "launch": "",        # path to the .exe or a shell: URI; blank = Start-menu search
            "copy_keys": "",     # shortcut that copies the latest reply, e.g. ctrl+shift+c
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
            return _merge(DEFAULTS, json.load(fh))
    except (FileNotFoundError, json.JSONDecodeError):
        return deepcopy(DEFAULTS)


def save(cfg):
    APP_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)
