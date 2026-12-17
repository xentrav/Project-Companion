<p align="center"><img src="assets/icon.png" width="96" alt="Project Companion logo"></p>

# Project Companion

A local, offline voice companion for Windows. Say a wake phrase, speak a message, and it types it into the
**Claude** or **ChatGPT** desktop app, sends it, waits for the reply and reads it back to you.

## What it does
- **Offline wake word** (default: "hey companion"). It wakes only when the **complete** phrase has been heard and recognised, never on the first syllables. Pause briefly after saying it. In standby nothing else is transcribed, shown or saved.
- **Speech recognition**: Vosk, US English, fully offline.
- **Overlay** (top-right, small, never steals keyboard focus): the logo with a coloured state ring, a **Stop / Start button**, and "Heard" / "Saying" text beneath.
  grey = off, blue = standby, green = listening, amber = working, purple = speaking.
- **System tray**: enable/disable listening, choose the target app, open Claude or ChatGPT, stop speaking, start with Windows, Settings, quit.
- **Opening Claude / ChatGPT**: uses an already-open window first, then clicks the app's **system-tray icon** (including the hidden-icons flyout), and only then launches it or falls back to Start-menu search. Can be turned off in Settings.
- **Dictation**: pastes your words into the app's prompt box and presses Enter after a short silence.
- **Reads replies aloud** with the built-in Windows voices (offline).
- **Settings window**: wake phrase, shut-down phrase(s), tray-first option, microphone, mic sensitivity, voice, speaking speed and volume, send-after-silence delay, overlay opacity, app launch paths, copy-reply shortcuts.

## Voice commands (say the wake phrase first)
Sleep and shut-down phrases only count when they are the whole sentence, so "how do I shut down Windows" is treated as a normal message.

| Say | Does |
|---|---|
| "open Claude" / "open ChatGPT" | switches target and opens/focuses that app |
| "ask Claude ..." / "ask ChatGPT ..." | sends that message to that app |
| anything else | dictated and sent to the current target |
| "read that again" | re-reads the last reply |
| "go to sleep" / "stop listening" | back to standby (mic stays open for the wake phrase) |
| "shut down" / "turn off" | **fully off**: microphone closed until you press Start or tick Listening enabled |

## Install (Windows 10/11, 64-bit)

### Easy way: the installer
1. Download this repository (green **Code** button, then **Download ZIP**), unzip it, and double-click **`Install.bat`**.
   Or download just `Install.bat` and `Install-ProjectCompanion.ps1` into one empty folder; the installer will fetch the app files itself.
2. The installer first lists everything it could download, then asks **yes/no before each item**:
   app files (if needed), a private Python 3.12 (~10 MB, python.org), the Python packages (~150 MB, pypi.org), and the offline
   speech model (~40 MB, alphacephei.com). If you say no to a required item, it stops and nothing else is changed.
3. It then offers optional shortcuts and a **Windows Firewall rule** that blocks the app's private Python from the internet
   (asks for administrator permission, only if you agree).
4. Start the app from the shortcut and tick **Listening enabled** in the tray menu.

Everything lives in one folder: no system Python, no PATH changes, no administrator rights except for the optional firewall rule.
**Updating:** copy the new files from GitHub over your folder (keep the `python` and `models` folders) and run `Install.bat` again; it only fetches what is missing.
If an earlier install added the firewall block, the installer notices that Python is blocked (Windows error **10013**), asks before temporarily removing the block, and puts it back when it finishes, even if the install fails.
**`Uninstall.bat`** removes the shortcuts, firewall rules and the private Python/model (asking first).
The installer verifies downloads only through HTTPS from the official sources above; it does not check file hashes.

### Manual way
1. Install Python 3.10+ and open a terminal in this folder.
2. `pip install -r requirements.txt`
3. Download `vosk-model-small-en-us-0.15` from alphacephei.com/vosk/models, unzip it into `models/` so the path is `models/vosk-model-small-en-us-0.15`.
4. `python main.py`, then right-click the tray icon and tick **Listening enabled**.
5. Open **Settings** to set the launch path for each app (blank = Start-menu search) and the **copy-reply shortcut** (see below).

## Privacy and the "no internet" rule
- No audio is saved. No transcripts are saved. Only settings are stored, in `%APPDATA%\ProjectCompanion\config.json`.
- `netguard.py` blocks this process from connecting to anything except the local machine, and from resolving outside hostnames.
- For a guarantee that doesn't rely on the app's own code, accept the firewall rule in the installer, or add it yourself (admin terminal, adjust the path):
  `netsh advfirewall firewall add rule name="Block Project Companion" dir=out action=block program="C:\Path\To\python.exe"`
  (Use the app's private `python\python.exe` from the installer. Don't block your system Python if you use it for other things.)
- Claude and ChatGPT themselves still use the internet; this app only types into them.
- The mic must be open in standby to hear the wake phrase. Disable listening from the tray to close it completely.

## Reading replies: the copy-reply shortcut
The apps don't offer a clean way to read their output, so the app triggers each app's "copy last reply"
shortcut, waits for the text to stop changing, then reads the clipboard. ChatGPT is pre-set to `ctrl+shift+c`.
For Claude, enter whatever shortcut your version uses in Settings. If it's blank, messages are still sent
but replies are not read. Note that this uses your clipboard.

## Safety
- Keystrokes are only sent when the target app's window is in front (browser windows are excluded).
- Emergency stop: press **Stop** on the overlay, say the wake phrase then "shut down", slam the mouse into a screen corner (pyautogui failsafe), or quit from the tray.

## Development
Run the tests with `python -m unittest discover -s tests`. They use fake recognizers, so they need neither a microphone nor Windows.

## Status
Early version. See `docs/PROGRESS.md`.
