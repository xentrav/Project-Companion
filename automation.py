"""Controls the Claude / ChatGPT desktop apps: open, type a message, send, read the reply.

Everything here is local keyboard/clipboard/window automation. Heavy imports are lazy
so the module can be imported (and tested) on machines without a display.
"""
import os
import subprocess
import time

_BROWSER_MARKERS = ("google chrome", "mozilla firefox", "microsoft edge", "brave", "opera", "vivaldi")
_SENTINEL = "__project_companion_clipboard_marker__"


def _pg():
    import pyautogui
    pyautogui.FAILSAFE = True   # slam the mouse into a screen corner to abort
    pyautogui.PAUSE = 0.05
    return pyautogui


def _clip():
    import pyperclip
    return pyperclip


def _gw():
    try:
        import pygetwindow
        return pygetwindow
    except Exception:
        return None


def _hotkey(keys):
    _pg().hotkey(*[k.strip() for k in keys.lower().split("+") if k.strip()])


def _is_target(title, app):
    t = (title or "").lower()
    if not t.strip() or app["window_title"].lower() not in t:
        return False
    return not any(marker in t for marker in _BROWSER_MARKERS)


def find_windows(app):
    gw = _gw()
    if gw is None:
        return []
    return [w for w in gw.getAllWindows() if _is_target(w.title, app)]


def is_active(app):
    gw = _gw()
    if gw is None:
        return False
    win = gw.getActiveWindow()
    return bool(win and _is_target(win.title, app))


def launch(app):
    path = (app.get("launch") or "").strip()
    if path.lower().startswith("shell:"):
        subprocess.Popen(["explorer.exe", path])
    elif path:
        os.startfile(path)  # Windows only
    else:
        pg = _pg()                       # fallback: Start-menu search
        pg.press("win")
        time.sleep(0.7)
        pg.write(app["label"], interval=0.03)
        time.sleep(0.9)
        pg.press("enter")


_TRAY_SKIP = ("running window", "pinned", "running")
_CHEVRON_KEYS = ("hidden icons", "notification chevron", "show hidden")


def tray_button_matches(name, app):
    """A tray icon's accessible name contains the app name; taskbar buttons ('pinned', 'running window') don't count."""
    n = (name or "").lower()
    return app["window_title"].lower() in n and not any(word in n for word in _TRAY_SKIP)


def _scan_tray_buttons(desktop):
    found = []
    for cls in ("Shell_TrayWnd", "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland"):
        try:
            win = desktop.window(class_name=cls)
            if win.exists(timeout=0.3):
                found.extend(win.descendants(control_type="Button"))
        except Exception:
            continue
    return found


def open_from_tray(app):
    """Click the app's icon in the Windows system tray (visible area first, then the hidden-icons flyout).
    Best effort: returns True if an icon was clicked, False if none was found or anything went wrong."""
    try:
        from pywinauto import Desktop
        desktop = Desktop(backend="uia")
        opened_flyout = False
        for attempt in range(2):
            buttons = _scan_tray_buttons(desktop)
            for button in buttons:
                if tray_button_matches(button.window_text(), app):
                    button.click_input()
                    return True
            if attempt == 0:
                chevron = next((b for b in buttons
                                if any(k in (b.window_text() or "").lower() for k in _CHEVRON_KEYS)), None)
                if chevron is None:
                    break
                chevron.click_input()
                opened_flyout = True
                time.sleep(0.8)
        if opened_flyout:
            _pg().press("esc")  # close the hidden-icons flyout we opened
        return False
    except Exception:
        return False


def _wait_for_windows(app, seconds):
    deadline = time.time() + seconds
    wins = find_windows(app)
    while not wins and time.time() < deadline:
        time.sleep(0.4)
        wins = find_windows(app)
    return wins


def activate(app, wait=15.0):
    """Bring the app to the front. Order: already-open window, then its system-tray icon, then launch/search."""
    wins = find_windows(app)
    if not wins and app.get("tray_first", True) and open_from_tray(app):
        wins = _wait_for_windows(app, 4.0)
    if not wins:
        launch(app)
        wins = _wait_for_windows(app, wait)
    if not wins:
        raise RuntimeError(f"Could not find the {app['label']} window.")
    win = wins[0]
    try:
        if getattr(win, "isMinimized", False):
            win.restore()
        win.activate()
    except Exception:
        _pg().press("alt")  # lets Windows allow the focus change
        try:
            win.activate()
        except Exception:
            pass
    time.sleep(0.5)
    if not is_active(app):
        raise RuntimeError(f"{app['label']} did not come to the front.")
    if app.get("focus_keys"):
        _hotkey(app["focus_keys"])
        time.sleep(0.2)


def send_message(app, text):
    """Paste the text into the prompt box and press Enter."""
    activate(app)
    _clip().copy(text)
    _hotkey("ctrl+v")
    time.sleep(0.3)
    _pg().press("enter")


def grab_response(app):
    """Copy the latest reply using the app's copy shortcut. Returns None if the app isn't focused."""
    keys = (app.get("copy_keys") or "").strip()
    if not keys:
        return None
    if not is_active(app):
        return None  # never send shortcuts to some other window
    clip = _clip()
    clip.copy(_SENTINEL)
    _hotkey(keys)
    time.sleep(0.5)
    text = clip.paste()
    return "" if text == _SENTINEL else text


def wait_for_response(app, cfg, before, should_abort):
    """Poll the copy shortcut until the reply stops changing. Returns the reply text ('' if none)."""
    deadline = time.time() + float(cfg.get("response_wait_max", 120))
    interval = float(cfg.get("poll_interval", 2.0))
    needed = int(cfg.get("stable_polls", 3))
    time.sleep(3.0)
    last, stable = "", 0
    while time.time() < deadline and not should_abort():
        text = grab_response(app)
        if text and text != before:
            stable = stable + 1 if text == last else 0
            last = text
            if stable >= needed:
                return last
        time.sleep(interval)
    return last
