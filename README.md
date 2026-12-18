<p align="center"><img src="assets/icon.png" width="96" alt="Project Companion logo"></p>

# Project Companion

A local, offline voice companion for Windows. Say a wake phrase, speak a message, and it types it into the
**Claude** or **ChatGPT** desktop app, sends it, waits for the reply and reads it back to you.

## The interface
<p align="center"><img src="assets/screenshot-home.png" width="760" alt="Project Companion main window (example data)"></p>

A sidebar-and-cards window in the style of MSI Center / the NVIDIA app:
- **Home**: a big power button, live status, microphone level meter, what it heard and is saying, which app to send to, quick actions, and recent activity (kept in memory only).
- **Voice & Microphone**: wake, send, cancel and shut-down phrases, input device, mic boost, noise filter, speech model.
- **Speech Output**: voice, speed, volume, test button, how much of a reply to read.
- **Apps & Replies**: launch path, copy-reply shortcut with a **Test** button, tray-first opening, reply-capture fallbacks.
- **Security**: internet-block status, a one-click **Verify files** check, and what stays on your PC.
- **General**: overlay on/off and opacity, start with Windows.

Settings pages use an **Apply changes** bar; the Home controls act immediately. Closing the window keeps the app running in the system tray (double-click the tray icon to reopen it). When started with Windows it opens hidden in the tray.

## First-run setup
The first time you start the app, a short wizard walks you through: a **microphone test** (live level bar and what it hears), a **wake-phrase test** (it tells you when it has heard the whole phrase), choosing the **voice**, checking that **Claude and ChatGPT** can be found and that the **copy shortcut** works, and an optional start with Windows. Nothing is recorded; the tests only show text and a level on screen. You can skip it, and run it again any time from **General > Run setup again**.

## What it does
- **Offline wake word** (default: "hey companion"). It wakes only when the **complete** phrase has been heard and recognised, never on the first syllables. Pause briefly after saying it. In standby nothing else is transcribed, shown or saved.
- **Speech recognition**: Vosk, US English, fully offline.
- **Overlay** (top-right, small, never steals keyboard focus): the logo with a coloured state ring, a **Stop / Start button**, and "Heard" / "Saying" text beneath.
  grey = off, blue = standby, green = listening, amber = working, purple = speaking.
- **System tray**: enable/disable listening, choose the target app, open Claude or ChatGPT, stop speaking, start with Windows, Settings, quit.
- **Opening Claude / ChatGPT**: uses an already-open window first, then clicks the app's **system-tray icon** (including the hidden-icons flyout), and only then launches it or falls back to Start-menu search. Can be turned off in Settings.
- **Dictation**: waits for you to finish. Say **"send it"** when your message is done (or end your sentence with it). It pastes your words into the app's prompt box and presses Enter. If you never say it, it sends after 3 seconds of silence. Say **"cancel that"** to throw the message away. Text is tidied (capital letters, "I", a full stop or question mark).
- **Reads replies aloud** with the built-in Windows voices (offline).
- **Settings window**: wake phrase, shut-down phrase(s), send phrase(s), speech model, microphone, mic boost, wake-word noise filter, voice, speaking speed and volume, send-after-silence delay, overlay opacity, tray-first option, app launch paths, copy-reply shortcuts.

## Voice commands (say the wake phrase first)
Sleep and shut-down phrases only count when they are the whole sentence, so "how do I shut down Windows" is treated as a normal message.

| Say | Does |
|---|---|
| "open Claude" / "open ChatGPT" | switches target and opens/focuses that app |
| "ask Claude ..." / "ask ChatGPT ..." | sends that message to that app |
| anything else | dictated and sent to the current target |
| "read more" / "continue" / "keep reading" | reads the next part of a long reply |
| "read that again" | re-reads the last reply |
| "send it" | sends the message you have dictated so far |
| "cancel that" / "never mind" | discards the message |
| "go to sleep" / "stop listening" | **fully off** (same as shut down) |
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

## Speech accuracy
- The default model is small and fast, so it can mishear words. The installer offers an optional **more accurate model** (~130 MB); the app uses the best installed model automatically (Settings > Speech model to override).
- The noise filter only applies while waiting for the wake phrase. While you dictate, nothing is filtered, so quiet words are not cut off.
- A quiet microphone is the most common cause of mistakes: raise **Mic boost** in Settings.

## Verifying your download
Nothing is trusted blindly. The installer and `Verify.bat` check:
- **App files**: every file is compared with `SHA256SUMS.txt` (SHA-256). A downloaded copy that doesn't match is never installed.
- **get-pip.py**: fetched from a pinned commit of the official `pypa/get-pip` repository and must match a pinned SHA-256, otherwise it is deleted.
- **Python**: its executables must carry a valid code signature from the Python Software Foundation (otherwise you are asked).
- **Archives**: any zip with unsafe paths (`..`, absolute paths) is refused before extracting.
- **Speech models**: checked for the expected structure; their SHA-256 is recorded, and you are warned if a model differs from the copy you downloaded last time.
- Every download is logged with size and SHA-256 in `install-verification.txt`.

Run **`Verify.bat`** any time to re-check the installed files. It also lists files that are not part of the release.
`SHA256SUMS.txt` protects against corrupted or partly modified downloads. To be sure the manifest itself is genuine, compare the SHA-256 it prints with the value the author gave you separately (it changes with every release). Python packages from PyPI are fetched over HTTPS but are not hash-pinned, and the speech models have no publisher checksum to compare against.

## Privacy and the "no internet" rule
- No audio is saved. No transcripts are saved. Only settings are stored, in `%APPDATA%\ProjectCompanion\config.json`.
- `netguard.py` blocks this process from connecting to anything except the local machine, and from resolving outside hostnames.
- For a guarantee that doesn't rely on the app's own code, accept the firewall rule in the installer, or add it yourself (admin terminal, adjust the path):
  `netsh advfirewall firewall add rule name="Block Project Companion" dir=out action=block program="C:\Path\To\python.exe"`
  (Use the app's private `python\python.exe` from the installer. Don't block your system Python if you use it for other things.)
- Claude and ChatGPT themselves still use the internet; this app only types into them.
- The mic must be open in standby to hear the wake phrase. Disable listening from the tray to close it completely.

## Reading replies aloud
The apps don't offer a clean way to read their output, so the app tries three methods, in this order:
1. **Copy-reply shortcut** (Settings): presses the app's "copy last reply" shortcut, waits for the text to stop changing, then reads the clipboard. Both apps are pre-set to `ctrl+shift+c`. (For Claude this comes from community shortcut guides, not an official Anthropic page, so check it on your version.) This uses your clipboard.
2. **The app's own Copy button** (if the shortcut captured nothing within 30 seconds): finds the "Copy" button in the app window with Windows UI Automation and clicks it. It only appears once the reply is finished, and it gives clean text. A copy of your own message is ignored.
3. **Window text** (last resort): takes only the text that appears **after your own message** in the window. Sidebars, chat titles and buttons are never read. If your message can't be found in the window, it reads nothing rather than guess.

Method 2 and 3 can be switched off in Settings. While waiting, the overlay shows what it is doing, and if nothing works it says **"No reply captured. Check the copy-reply shortcut in Settings."**

**Settings > copy-reply shortcut > Test** opens the app, presses the shortcut and tells you what was copied (open a chat that already has a reply first). It also reports how many Copy buttons it can see in the window, which shows whether methods 2 and 3 can work.

To copy the reply, the app may need to be in front. It brings the app forward only if you have not used the keyboard or mouse for 3 seconds. Long replies are read **in parts** (about 700 characters, ending at a sentence; change it in Speech Output). After each part it says there is more; say **"read more"** (or press **Read more** on Home) to continue, or **"read that again"** to repeat the last part. Code blocks are skipped.

## Safety
- Keystrokes are only sent when the target app's window is in front (browser windows are excluded).
- Emergency stop: press **Stop** on the overlay, say the wake phrase then "shut down", slam the mouse into a screen corner (pyautogui failsafe), or quit from the tray.

## Development
Run the tests with `python -m unittest discover -s tests`. They use fake recognizers, so they need neither a microphone nor Windows.

## Status
Early version. See `docs/PROGRESS.md`.
