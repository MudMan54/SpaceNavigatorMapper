"""Capture mode (v108.196): Print Screen in the game saves a screenshot into the profile's note.

**Start Capture** in the screenshot window brings the profile's game (its
target window) to the front and takes three keys from Windows until capture
mode ends:

* **Print Screen**: the chosen monitor is captured and saved into the note at
  once (and into the profile file), with a beep. The Mapper stays behind the
  game, or beside it on another monitor.
* **Shift+Alt+A**, then **Print Screen**: the next page of the same settings
  (scrolled down, or the next tab). Its pictures are kept together as one
  set, page 1, 2, 3… (as the puck's Button 1 took them from v108.191 to
  v108.195). A page the same as the one before it (not scrolled) is not kept.
* **Shift+Alt+Z**: capture mode ends and the Mapper comes to the front.
* **10 seconds** without one of these keys, counted from the last capture or
  key (from Start Capture at first), end it the same way.

Beeps, as the Mapper is behind the game: one when a picture is saved, three
when one is not (black, the same page again), two when capture mode ends.

The keys are taken with RegisterHotKey for the Mapper's window. When Windows
keeps Print Screen for itself (Windows 11's "Use the Print screen key to
open screen capture"), it is taken with a keyboard hook while capture mode
is on (win32.KeyHook). Once capture mode ends, the keys are Windows' again.
"""

from PyQt5.QtCore import QTimer

from ..note_images import MAX_PAGES, image_mark, new_set_id
from ..win32 import (
    MOD_ALT,
    MOD_SHIFT,
    VK_SNAPSHOT,
    KeyHook,
    bring_to_front,
    register_hotkey,
    unregister_hotkey,
)

HK_PRINT, HK_NEXT, HK_END = 0x5350, 0x5351, 0x5352  # the WM_HOTKEY ids of the three keys
KEYS = (  # (id, modifiers, virtual key, its name)
    (HK_PRINT, 0, VK_SNAPSHOT, "Print Screen"),
    (HK_NEXT, MOD_SHIFT | MOD_ALT, ord("A"), "Shift+Alt+A"),
    (HK_END, MOD_SHIFT | MOD_ALT, ord("Z"), "Shift+Alt+Z"),
)
IDLE_S = 10  # no key for this long (since the last capture or key): capture mode ends
SETTLE_MS = 120  # after Print Screen, before the capture (the game may still be drawing)
KEYS_TEXT = (
    "In the game: Print Screen saves a screenshot · Shift+Alt+A, then Print Screen: the next page "
    f"of the same settings · Shift+Alt+Z: back to the Mapper (also {IDLE_S} s without a key)"
)


def capture_mode_on(win):
    """True while capture mode is on."""
    return getattr(win, "_capture_mode", None) is not None


def _main_hwnd(win):
    """The Mapper window's handle: the keys' messages go to it."""
    try:
        return int(win.winId())
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return 0


def _idle_timer(win):
    """The 10-second timer of capture mode (made once)."""
    timer = getattr(win, "_capture_idle", None)
    if timer is None:
        timer = win._capture_idle = QTimer(win)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: end_capture_mode(win, f"{IDLE_S} s without a key"))
    timer.setInterval(IDLE_S * 1000)
    return timer


def take_keys(win, hwnd):
    """Take the three keys for window `hwnd`: ({name: True when taken}, the hook or None)."""
    taken, hook = {}, None
    for ident, modifiers, vk, name in KEYS:
        taken[name] = register_hotkey(hwnd, ident, modifiers, vk)
    if not taken["Print Screen"]:  # Windows keeps it: a hook while capture mode is on
        hook = KeyHook(VK_SNAPSHOT, hwnd, HK_PRINT)
        if hook.install():
            taken["Print Screen"] = "hook"
        else:
            hook = None
    return taken, hook


def give_back_keys(mode):
    """Give the keys back to Windows."""
    for ident, _modifiers, _vk, name in KEYS:
        if mode["keys"].get(name) is True:
            unregister_hotkey(mode["hwnd"], ident)
    if mode.get("hook") is not None:
        mode["hook"].remove()


def start_capture_mode(win, choice, game_hwnd=0):
    """Start Capture: the keys are taken, the game comes to the front, and the 10 s begin.

    `choice` is the screenshot window's (CaptureDialog.choice()). False when
    Print Screen could not be taken (then nothing changes).
    """
    from .capture_dialog import keep_choice, tell

    if capture_mode_on(win):
        end_capture_mode(win, "Start Capture again", front=False, quiet=True)
    keep_choice(win, choice)
    hwnd = _main_hwnd(win)
    taken, hook = take_keys(win, hwnd)
    mode = {
        "choice": dict(choice),
        "hwnd": hwnd,
        "keys": taken,
        "hook": hook,
        "profile": str(getattr(win, "profile_path", "") or ""),
        "armed": False,
        "last": None,
        "saved": 0,
        "not saved": [],
    }
    if not taken["Print Screen"]:
        give_back_keys(mode)
        line = (
            "✖ Capture mode not started: Print Screen could not be taken from Windows. In Windows "
            "Settings > Accessibility > Keyboard, turn off “Use the Print screen key to open screen "
            "capture”, then Start Capture again."
        )
        tell(win, line, 12000)
        win._last_capture_mode = {"started": False, "keys": taken, "line": line}
        return False
    win._capture_mode = mode
    _idle_timer(win).start()
    missing = [name for name, ok in taken.items() if not ok]
    line = f"📷 Capture mode on (Monitor {choice.get('number', '')}). {KEYS_TEXT}."
    if missing:
        line += f" ✖ {' and '.join(missing)} could not be taken (another program has it)."
    if game_hwnd:
        bring_to_front(game_hwnd)
    else:
        line += " No game window found (the profile's target program): switch to the game yourself."
    tell(win, line, 0)
    win._last_capture_mode = {"started": True, "keys": taken, "line": line}
    return True


def hotkey(win, ident):
    """WM_HOTKEY `ident` for the Mapper's window: True when it is one of capture mode's keys."""
    if ident not in (HK_PRINT, HK_NEXT, HK_END):
        return False
    if not capture_mode_on(win):
        return True  # a press after capture mode ended: nothing to do
    if ident == HK_PRINT:
        QTimer.singleShot(SETTLE_MS, lambda: take_page(win))
    elif ident == HK_NEXT:
        mode = win._capture_mode
        mode["armed"] = True
        _idle_timer(win).start()
        page = (mode["last"] or {}).get("page") or 1
        from .capture_dialog import tell

        tell(win, f"📷 Next page: scroll or go to the next tab, then Print Screen (page {page + 1}).", 0)
    else:
        end_capture_mode(win, "Shift+Alt+Z")
    return True


def _not_saved(win, mode, why, detail=""):
    """A Print Screen that saved nothing: three beeps, and why in the status line (`why` short, for
    the line at the end; `detail` added here)."""
    from .capture_dialog import beep, tell

    mode["not saved"].append(why)
    beep(3)
    tell(win, f"✖ Not saved: {why}{detail}.", 0)
    return None


def take_page(win):
    """Print Screen in capture mode: capture the chosen monitor and save it into the note. The record, or None."""
    from .capture_dialog import beep, grab_page, tell
    from .note_pictures import add_note_images, image_from_qimage

    mode = getattr(win, "_capture_mode", None)
    if mode is None:
        return None
    _idle_timer(win).start()  # ten more seconds
    if str(getattr(win, "profile_path", "") or "") != mode["profile"]:
        end_capture_mode(win, "another profile was loaded")
        return None
    choice = mode["choice"]
    image, why = grab_page(win, choice)
    if image is None:
        if why == "black":
            return _not_saved(win, mode, "came out black", " (the game in exclusive fullscreen?)")
        return _not_saved(win, mode, why)
    record = image_from_qimage(image, choice.get("caption", ""), bool(choice.get("half")))
    if record is None:
        return _not_saved(win, mode, "could not be stored")
    last, armed = mode["last"], mode["armed"]
    if armed and last is not None and image_mark(record) == image_mark(last):
        page = last.get("page") or 1
        return _not_saved(
            win, mode, "the same as the page before", f": page {page} (scroll or change tab first)"
        )
    what = "Screenshot saved"
    if armed:
        if last is not None and last.get("set") and int(last.get("page") or 0) < MAX_PAGES:
            record["set"], record["page"] = last["set"], int(last["page"]) + 1
        elif last is not None and not last.get("set"):
            set_id = new_set_id()  # the picture before is page 1 of the new set
            _tag_page(win, last, set_id, 1)
            record["set"], record["page"] = set_id, 2
        else:
            record["set"], record["page"] = new_set_id(), 1
        what = f"Page {record['page']} saved"
    report, message = add_note_images(win, [record], what)
    mode["armed"] = False
    if not (report["added"] or report["replaced"]):  # already in the note, or the note is full
        return _not_saved(win, mode, message.split(": ", 1)[-1])
    mode["last"], mode["saved"] = record, mode["saved"] + 1
    win._last_capture = {"screen": choice["screen"], "width": record["width"], "height": record["height"]}
    beep()
    tell(
        win, f"{message}. Shift+Alt+A, then Print Screen: the next page; Shift+Alt+Z: back to the Mapper.", 0
    )
    _refresh_window(win)
    return record


def _tag_page(win, record, set_id, page):
    """Make the picture saved before page 1 of a set (in the note: the next save writes it)."""
    record["set"], record["page"] = set_id, page
    mark = image_mark(record)
    for image in getattr(win, "profile_note_images", []):
        if image_mark(image) == mark:
            image["set"], image["page"] = set_id, page


def _refresh_window(win):
    """The screenshot window's line of the profile's pictures, when it is open."""
    dialog = getattr(win, "_capture_dialog", None)
    if dialog is not None and not getattr(dialog, "_closed", True):
        try:
            dialog.refresh_info()
        except (AttributeError, RuntimeError):
            pass


def mapper_to_front(win):
    """The Mapper (and the screenshot window, when it is open) in front of the game."""
    try:
        if win.isMinimized():
            win.showNormal()
        win.raise_()
        win.activateWindow()
        bring_to_front(_main_hwnd(win))
    except (AttributeError, RuntimeError):
        pass
    dialog = getattr(win, "_capture_dialog", None)
    if dialog is not None and not getattr(dialog, "_closed", True):
        try:
            dialog.raise_()
            dialog.activateWindow()
            bring_to_front(int(dialog.winId()))
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass


def end_capture_mode(win, why="", front=True, quiet=False):
    """End capture mode: the keys are Windows' again, and (with `front`) the Mapper comes to the front.

    Returns the status line ("" when capture mode was off).
    """
    from .capture_dialog import BLACK_TEXT, beep, tell

    mode = getattr(win, "_capture_mode", None)
    if mode is None:
        return ""
    win._capture_mode = None
    timer = getattr(win, "_capture_idle", None)
    if timer is not None:
        timer.stop()
    give_back_keys(mode)
    count = mode["saved"]
    line = f"Capture mode ended ({why}): " if why else "Capture mode ended: "
    line += f"{count} picture{'s' if count != 1 else ''} saved"
    if mode["not saved"]:
        reasons = list(dict.fromkeys(mode["not saved"]))  # each once, in order
        line += f", {len(mode['not saved'])} not saved ({'; '.join(reasons)})"
    line += "."
    win._last_capture_mode = dict(getattr(win, "_last_capture_mode", {}) or {}, ended=why, line=line)
    if quiet:
        return line
    if front:
        mapper_to_front(win)
    beep(2)
    tell(win, line, 10000)
    _refresh_window(win)
    if front and any("black" in reason for reason in mode["not saved"]):
        from .profile_note_dialog import message_box

        message_box(win, win, "warning", "Screenshot", BLACK_TEXT)
    return line
