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


def send_message(app, text, before_submit=None):
    """Paste the text into the prompt box and press Enter. before_submit() runs just before Enter."""
    activate(app)
    _clip().copy(text)
    _hotkey("ctrl+v")
    time.sleep(0.3)
    if before_submit:
        try:
            before_submit()
        except Exception:
            pass
    _pg().press("enter")


def idle_seconds():
    """Seconds since the last keyboard/mouse input (Windows). Returns a large number if unknown."""
    try:
        import ctypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0
    except Exception:
        return 999.0


def grab_response(app, refocus=False):
    """Copy the latest reply using the app's copy shortcut. Returns None if it could not be done.
    If the app is not in front it is only brought forward when refocus is allowed AND you have been idle
    for 3 seconds, so keystrokes never land in a window you are typing in."""
    keys = (app.get("copy_keys") or "").strip()
    if not keys:
        return None
    if not is_active(app):
        if not (refocus and idle_seconds() >= 3.0):
            return None
        try:
            activate(app)
        except Exception:
            return None
    clip = _clip()
    clip.copy(_SENTINEL)
    _hotkey(keys)
    time.sleep(0.5)
    text = clip.paste()
    return "" if text == _SENTINEL else text


def wait_for_response(app, cfg, before, should_abort):
    """Poll the copy shortcut until the reply stops changing. Returns the reply text, or '' if nothing
    was captured (shortcut missing/not working, or no reply within the time limit)."""
    start = time.time()
    deadline = start + float(cfg.get("response_wait_max", 120))
    interval = float(cfg.get("poll_interval", 2.0))
    needed = int(cfg.get("stable_polls", 3))
    first_timeout = float(cfg.get("first_text_timeout", 30))
    refocus = bool(cfg.get("refocus_for_reply", True))
    time.sleep(3.0)
    last, stable, got_any = "", 0, False
    while time.time() < deadline and not should_abort():
        text = grab_response(app, refocus)
        if text and text != before:
            got_any = True
            stable = stable + 1 if text == last else 0
            last = text
            if stable >= needed:
                return last
        if not got_any and time.time() - start > first_timeout:
            return ""   # the shortcut is not producing anything; let the caller try the fallback
        time.sleep(interval)
    return last


# ---- fallback: read the reply straight from the app window (UI Automation) ----
def read_window_lines(app):
    """All text lines currently visible in the app window, or None if they can't be read."""
    try:
        from pywinauto import Desktop
        for win in Desktop(backend="uia").windows(visible_only=True):
            if _is_target(win.window_text(), app):
                lines = []
                for element in win.descendants(control_type="Text"):
                    text = (element.window_text() or "").strip()
                    if text:
                        lines.append(text)
                return lines
    except Exception:
        pass
    return None


def _norm(text):
    return " ".join(text.lower().split())


def is_user_message(text, sent_text):
    """True if text is just our own message (e.g. we clicked the Copy button of the user's message)."""
    a, b = _norm(text), _norm(sent_text)
    return bool(a) and (a == b or a in b)


def extract_new_text(baseline, current, sent_text):
    """The reply text: lines that appear AFTER our own message in the window and were not there before.
    Interface text (sidebar, chat titles, buttons) comes before the conversation or was already in the
    baseline, so it is excluded. If our message cannot be found, return '' rather than guess."""
    sent = _norm(sent_text)
    idx = -1
    for i, line in enumerate(current):
        low = _norm(line)
        if low == sent or (len(low) >= 8 and low in sent) or (len(sent) >= 8 and sent in low):
            idx = i
    if idx < 0:
        return ""
    known = set(baseline)
    out, seen = [], set()
    for line in current[idx + 1:]:
        t = line.strip()
        if len(t) < 2 or t in known or t in seen:
            continue
        seen.add(t)
        out.append(t)
    return "\n".join(out)


def _copy_buttons(app):
    """The app window's buttons named 'Copy' in on-screen order, or None if the window can't be read."""
    try:
        from pywinauto import Desktop
        for win in Desktop(backend="uia").windows(visible_only=True):
            if _is_target(win.window_text(), app):
                return [b for b in win.descendants(control_type="Button")
                        if (b.window_text() or "").strip().lower() == "copy"]
    except Exception:
        pass
    return None


def count_copy_buttons(app):
    buttons = _copy_buttons(app)
    return None if buttons is None else len(buttons)


def copy_via_button(app):
    """Click the last 'Copy' button in the window and return what landed on the clipboard ('' if nothing)."""
    buttons = _copy_buttons(app)
    if not buttons:
        return ""
    clip = _clip()
    clip.copy(_SENTINEL)
    try:
        buttons[-1].invoke()
    except Exception:
        try:
            buttons[-1].click_input()
        except Exception:
            return ""
    time.sleep(0.4)
    text = clip.paste()
    return "" if text == _SENTINEL else text


def wait_for_response_window(app, cfg, snapshot, sent_text, should_abort):
    """Second-stage capture, used when the copy shortcut gave nothing. snapshot holds what the window
    looked like just before sending: {"lines": [...], "copy_count": n}. Each poll tries, in order:
      1. the app's own Copy button (clean text; it only appears once the reply is complete),
      2. the new text that appeared after our message in the window."""
    deadline = time.time() + float(cfg.get("response_wait_max", 120))
    interval = max(float(cfg.get("poll_interval", 2.0)), 2.0)
    needed = int(cfg.get("stable_polls", 3))
    time.sleep(3.0)
    last, stable = "", 0
    while time.time() < deadline and not should_abort():
        text, required = "", needed
        count = snapshot.get("copy_count")
        if count is not None:
            buttons = _copy_buttons(app)
            if buttons is not None and len(buttons) > count:
                candidate = copy_via_button(app)
                if candidate and not is_user_message(candidate, sent_text):
                    text, required = candidate, 1
        if not text and snapshot.get("lines") is not None:
            current = read_window_lines(app)
            if current is not None:
                candidate = extract_new_text(snapshot["lines"], current, sent_text)
                if len(candidate.split()) >= 3:
                    text = candidate
        if text:
            stable = stable + 1 if text == last else 0
            last = text
            if stable >= required:
                return last
        time.sleep(interval)
    return last


def diagnose_copy(app):
    """Used by Settings > Test. Opens the app, presses its copy shortcut and reports what happened."""
    label = app["label"]
    keys = (app.get("copy_keys") or "").strip()
    try:
        activate(app)
    except Exception as exc:
        return f"Could not open {label}: {exc}"
    buttons = count_copy_buttons(app)
    lines = [f"Copy buttons found in the {label} window: "
             + ("none (the window text could not be read)" if buttons is None else str(buttons))]
    if not keys:
        lines.append("No copy shortcut is set.")
    else:
        text = grab_response(app, refocus=False)
        if text is None:
            lines.append(f"{label} was not in front, so {keys} was not sent.")
        elif text == "":
            lines.append(f"Pressed {keys}, but nothing was copied. Make sure the chat already has a reply. "
                         f"If it does, this shortcut does not copy the last reply in {label}.")
        else:
            preview = " ".join(text.split())[:150]
            lines.append(f"Pressed {keys}. Copied {len(text)} characters:\n\"{preview}\"\n"
                         "If that is the last reply, the shortcut works.")
    return "\n\n".join(lines)
