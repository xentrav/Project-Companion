# Progress

## Done (v0.1)
- Config, network guard, offline TTS, window automation, voice engine, overlay, settings dialog, tray, entry point.
- Tested in a Linux sandbox without audio/Windows: network guard, config, overlay and settings creation, voice-command parsing, speech text cleaning.

## Done (v0.2)
- `Install.bat` + `Install-ProjectCompanion.ps1` (consent before every download; private embeddable Python; optional firewall block; shortcuts) and `Uninstall.bat`.
- PowerShell syntax verified with real PowerShell 7 on Linux; it has NOT been run on Windows.

## Fixed (v0.2.1)
- Installer failed on Windows: pyautogui is source-only and the embeddable Python can't do pip build isolation. Now installs setuptools/wheel first and uses --no-build-isolation. (Reported by user on D:\Codes\Project-Companion.)

## NOT yet tested on real Windows (do this first)
- The installer end to end (embeddable Python + get-pip + packages, pywin32 under embeddable Python, firewall rule, shortcuts).
- Wake phrase reliability with the small Vosk model (try other phrases; adjust mic sensitivity).
- Window focus and paste/Enter into Claude desktop and ChatGPT desktop.
- Copy-reply shortcut for Claude desktop (unknown; may need UI Automation via pywinauto instead).
- Launching the Microsoft Store version of ChatGPT (may need a `shell:AppsFolder\...` launch path).
- pyttsx3 inside a worker thread.

## Next
1. Fix whatever breaks in the real-device test above.
2. Reply reading via UI Automation if the copy shortcut isn't enough.
3. Stop-speaking voice command / hotkey.
4. Start with Windows option.
5. Package with PyInstaller.
6. Unit tests for command parsing.
