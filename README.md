# Project Companion

A local, offline voice companion for Windows. Say a wake phrase, speak a message, and it types it into the
**Claude** or **ChatGPT** desktop app, sends it, waits for the reply and reads it back to you.

## What it does
- **Offline wake word** (default: "hey companion"). In standby only the wake phrase is recognised; nothing else is transcribed, shown or saved.
- **Speech recognition**: Vosk, US English, fully offline.
- **Overlay** (top-right, transparent, click-through, never steals focus): coloured dot for state, with "Heard" and "Saying" text beneath.
  grey = off, blue = standby, green = listening, amber = working, purple = speaking.
- **System tray**: enable/disable listening, choose the target app, open Claude or ChatGPT, open Settings, quit.
- **Dictation**: pastes your words into the app's prompt box and presses Enter after a short silence.
- **Reads replies aloud** with the built-in Windows voices (offline).
- **Settings window**: wake phrase, microphone, mic sensitivity, voice, speaking speed and volume, send-after-silence delay, overlay opacity, app launch paths, copy-reply shortcuts.

## Voice commands (after the wake phrase)
| Say | Does |
|---|---|
| "open Claude" / "open ChatGPT" | switches target and opens/focuses that app |
| "ask Claude ..." / "ask ChatGPT ..." | sends that message to that app |
| anything else | dictated and sent to the current target |
| "read that again" | re-reads the last reply |
| "go to sleep" / "stop listening" | back to standby |

## Setup (Windows 10/11)
1. Install Python 3.10+ and open a terminal in this folder.
2. `pip install -r requirements.txt`
3. Download `vosk-model-small-en-us-0.15` from the Vosk models page (alphacephei.com/vosk/models), unzip it, and put the folder inside `models/` so the path is `models/vosk-model-small-en-us-0.15`. This is the only download; after it, the app never needs internet.
4. `python main.py`, then right-click the tray icon and tick **Listening enabled**.
5. Open **Settings** and set the launch path for each app (or leave blank to use Start-menu search) and the **copy-reply shortcut** (see below).

## Privacy and the "no internet" rule
- No audio is saved. No transcripts are saved. Only settings are stored, in `%APPDATA%\ProjectCompanion\config.json`.
- `netguard.py` blocks this process from connecting to anything except the local machine, and from resolving outside hostnames.
- For a guarantee that doesn't rely on the app's own code, add a firewall rule (run in an admin terminal; adjust the path):
  `netsh advfirewall firewall add rule name="Block Project Companion" dir=out action=block program="C:\Path\To\python.exe"`
- Claude and ChatGPT themselves still use the internet; this app only types into them.
- The mic must be open in standby to hear the wake phrase. Disable listening from the tray to close it completely.

## Reading replies: the copy-reply shortcut
The apps don't offer a clean way to read their output, so the app triggers each app's "copy last reply"
shortcut, waits for the text to stop changing, then reads the clipboard. ChatGPT is pre-set to `ctrl+shift+c`.
For Claude, enter whatever shortcut your version uses in Settings. If it's blank, messages are still sent
but replies are not read. Note that this uses your clipboard.

## Safety
- Keystrokes are only sent when the target app's window is in front (browser windows are excluded).
- Emergency stop: slam the mouse into a screen corner (pyautogui failsafe), or quit from the tray.

## Status
Early version. See `docs/PROGRESS.md`.
