# Progress

## Done (v0.1)
- Config, network guard, offline TTS, window automation, voice engine, overlay, settings dialog, tray, entry point.
- Tested in a Linux sandbox without audio/Windows: network guard, config, overlay and settings creation, voice-command parsing, speech text cleaning.

## Done (v0.2)
- `Install.bat` + `Install-ProjectCompanion.ps1` (consent before every download; private embeddable Python; optional firewall block; shortcuts) and `Uninstall.bat`.
- PowerShell syntax verified with real PowerShell 7 on Linux; it has NOT been run on Windows.

## Fixed (v0.2.1)
- Installer failed on Windows: pyautogui is source-only and the embeddable Python can't do pip build isolation. Now installs setuptools/wheel first and uses --no-build-isolation. (Reported by user on D:\Codes\Project-Companion.)

## Done (v0.3)
- Command parsing moved to `commands.py` with unit tests (`python -m unittest discover -s tests`).
- Tray: "Stop speaking" and an opt-in "Start with Windows" (per-user Run key).

- Fixed since v0.1: tray actions (Open Claude/ChatGPT, Settings, Quit) were garbage-collected and missing from the menu; now parented to the menu.

## Final review (v0.3.1)
- Failed enable (no model / no mic) now unticks the tray toggle and shows Off.
- COM initialised for the speech thread; printable clipboard marker; softer default noise gate (sensitivity 0.75).
- Worker thread is shut down cleanly on quit; declining the firewall UAC prompt no longer aborts the installer.
- Engine state machine covered by tests with fake recognizers (`python -m unittest discover -s tests`, 14 tests).

## Done (v0.4) - from user feedback
- Wake phrase now needs the COMPLETE phrase in a FINAL recognition result (partials ignored), fixing "wakes on the first two letters".
- Shut-down phrase(s) (default "shut down" / "turn off") fully switch off; sleep/shut-down must be the whole sentence.
- Overlay: Stop/Start button, 20% smaller (240x102), clickable but never takes keyboard focus.
- Logo (`branding.py`, `assets/icon.png|ico`, regenerate with `tools/make_icon.py`) on overlay, tray, settings window and shortcuts.
- Opening Claude/ChatGPT: existing window -> system-tray icon (pywinauto UI Automation, visible tray then hidden-icons flyout) -> launch path / Start-menu search.
- 30 unit tests.

## Fixed (v0.4.1)
- Re-running the installer after a clean re-install failed with WinError 10013: the firewall block from the earlier install (same python.exe path) blocked pip. Installer now tests that Python can reach pypi.org, offers to remove the block temporarily (admin, with consent), and restores it in a `finally` block. Flow tested in PowerShell with mocked netsh/pip (5 scenarios).

## Done (v0.5) - dictation + verification
- Sentences are no longer cut into fragments: "send it" ends a message (or 3 s silence as fallback), "cancel that" discards, Vosk endpointer lengthened when supported.
- Sleep phrases now switch fully off (same as shut down), with tolerant matching for small mishearings.
- Accuracy: noise gate only in standby (with hold time), Mic boost setting, text tidying, optional accurate model (auto-selected), config migration.
- Verification: `SHA256SUMS.txt` + `tools/make_manifest.py`, `Verify.bat`, installer checks (manifest, pinned get-pip, Python signature, zip-slip, model structure, TOFU change warning, `install-verification.txt`). 17 checks run in PowerShell 7 on Linux.
- **Release routine:** edit files -> `python tools/make_manifest.py` -> `python -m unittest discover -s tests` (the manifest test fails if stale) -> commit -> push.

## Fixed (v0.5.1) - replies not read aloud
- Cause: Claude's copy-reply shortcut was blank by default, so replies were never captured (and the app stayed silent about it).
- Claude now defaults to `ctrl+shift+c` (existing configs migrated, config_version 4).
- Shortcut polling gives up after 30 s if it captures nothing; then the window-text fallback (pywinauto/UIA) tries.
- Overlay now says "No reply captured..." instead of silence; refocus only when the user has been idle 3 s; stale "stop speaking" flag no longer cancels the next reply wait.
- 61 tests (fake clock for the polling logic).

## Fixed (v0.5.2) - companion read the sidebar aloud
- Real failure: with the copy shortcut capturing nothing, the window-text fallback read "Claude, Free plan, navigation, Pinned, Chats, Github Access check" (sidebar text).
- Window text is now taken only AFTER the user's own message (never guesses if the message isn't found), minus anything on screen before sending, and needs 3+ words.
- New method between shortcut and window text: click the app's own Copy button (new Copy button count > before; the user's own message is ignored).
- Settings > Test button per app shows what the shortcut copies and how many Copy buttons UI Automation can see.
- 74 tests including a regression test using the exact sidebar text.

## Done (v0.6.0) - main window
- `mainwindow.py` (Home, Voice & Microphone, Speech Output, Apps & Replies, Security, General), `widgets.py` (power button, switch, mic meter, cards), `theme.py` (dark QSS), `verify.py` (in-app file verification + firewall check), `version.py`.
- Replaced the old Settings dialog. Tray: "Open Project Companion" (double-click), Settings opens the Voice page, autostart launches with `--tray` (hidden).
- Engine signals: `level` (mic meter) and `exchange` (recent activity; memory only).
- Screenshot: `python tools/make_screenshot.py`. 103+ tests (window logic, apply/discard, verifier).
- Layout checked visually off-screen on Linux (fallback font); check fonts/DPI scaling on real Windows.

## Done (v0.7.0 step 1/8) - first-run wizard (`wizard.py`)
- Six steps: Welcome, Microphone (live meter + recognised text), Wake phrase (whole-phrase test), Voice, Apps (find windows + Test copy shortcut), All set. `MicProbe` thread opens the mic only for on-screen feedback; nothing recorded.
- `first_run_done` flag (config v5; existing configs are treated as done). Re-run from General > "Run setup again".
- Roadmap requested by the user, in order: 8 wizard (done), 10 read first part of long replies + "read more", 13 single signed .exe installer, 1 diagnostics report, 4 Whisper dictation, 5 Piper voice, 6 push-to-talk + global stop hotkey, 7 interrupting.

## Done (v0.7.0 step 2/8) - long replies read in parts
- `chunker.py`: replies split into sentence-aligned chunks (markdown cleaned, code blocks skipped, numbered items kept whole). Setting `read_chunk_chars` (default 700) replaces `max_read_chars`.
- Voice: "read more" / "continue" / "keep reading"; "read that again" repeats the last part. Home: "Read more" button (engine flag handled in its loop).
- 134 tests.

## NOT yet tested on real Windows (do this first)
- The installer end to end (embeddable Python + get-pip + packages, pywin32 under embeddable Python, firewall rule, shortcuts).
- Wake phrase reliability with the small Vosk model (try other phrases; adjust mic sensitivity).
- Window focus and paste/Enter into Claude desktop and ChatGPT desktop.
- Python embeddable zip signature check (assumed signed by the PSF; if not, the installer asks instead of failing).
- Dictation behaviour with the real microphone: tune Send-after-silence, Mic boost and the model.
- Tray-first opening: pywinauto/UI Automation names and layout differ between Windows 10 and 11; adjust `_scan_tray_buttons` / `tray_button_matches` in `automation.py` if it can't find the icons (it falls back to launch/search safely).
- Copy-reply shortcut for Claude desktop (`ctrl+shift+c` per community guides) and the UIA window-text fallback: both need a real test.
- Launching the Microsoft Store version of ChatGPT (may need a `shell:AppsFolder\...` launch path).
- pyttsx3 inside a worker thread.

## Next
1. Fix whatever breaks in the real-device test above.
2. Reply reading via UI Automation if the copy shortcut isn't enough.
3. Stop-speaking by voice/hotkey (tray action exists; the mic is muted while speaking).
4. Package with PyInstaller (optional, installer already works as a script).
5. More tests (engine state machine with a fake recognizer).
