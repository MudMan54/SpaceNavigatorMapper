"""The running copy hears a second start's Show and Exit messages (v108.205).

A second start of the Mapper (any version), and the taskbar's Restore and Exit
SpaceNavigator Mapper, post a registered message to the running copy's main
window (single_instance). Up to v108.204 the main window's nativeEvent() caught
it. Under PyQt6 a nativeEvent() written in Python crashed the Mapper as soon as
Qt made the window (an access violation in winId(), Don's fatal.log of
2026-11-27), so the messages are now caught by a Win32 window subclass
(comctl32's SetWindowSubclass) on the same window, before Qt sees them. Every
other message goes on to Qt unchanged.
"""

import ctypes
from ctypes import wintypes

from PyQt6.QtCore import QEvent, QObject, QTimer

SUBCLASS_ID = 0x53504E56  # "SPNV": this subclass among any others on the window
WM_NCDESTROY = 0x0082
LRESULT = ctypes.c_ssize_t
SUBCLASSPROC = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(
    LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, ctypes.c_size_t, ctypes.c_size_t
)

_LISTENING = {}  # hwnd -> its subclass procedure
_KEEP = []  # every procedure made: Windows may still call one while its window goes away


def _comctl32():
    """comctl32 with the subclass functions' types (a private instance), or None."""
    try:
        comctl = ctypes.WinDLL("comctl32")
        comctl.SetWindowSubclass.argtypes = [wintypes.HWND, SUBCLASSPROC, ctypes.c_size_t, ctypes.c_size_t]
        comctl.SetWindowSubclass.restype = wintypes.BOOL
        comctl.DefSubclassProc.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        comctl.DefSubclassProc.restype = LRESULT
        comctl.RemoveWindowSubclass.argtypes = [wintypes.HWND, SUBCLASSPROC, ctypes.c_size_t]
        comctl.RemoveWindowSubclass.restype = wintypes.BOOL
        return comctl
    except (AttributeError, OSError):
        return None


# Messages from RegisterWindowMessage are numbered from here; every other one
# goes straight on to Qt (v108.206: without a look at the two message ids).
REGISTERED_FIRST = 0xC000


def answer(win, message_id):
    """True when `message_id` is a second start's Show or Exit message; it is then acted on, after this message."""
    if message_id < REGISTERED_FIRST:
        return False
    from ..single_instance import is_exit_message, is_restore_message
    from .window_chrome import exit_for_second_launch, show_for_second_launch

    if is_restore_message(message_id):
        QTimer.singleShot(0, lambda w=win: show_for_second_launch(w))
        return True
    if is_exit_message(message_id):  # v108.165: the taskbar's Exit SpaceNavigator Mapper
        QTimer.singleShot(0, lambda w=win: exit_for_second_launch(w))
        return True
    return False


class _NewHandle(QObject):
    """Listens again when Qt gives the window a new native handle (WinIdChange)."""

    def __init__(self, win):
        """Watch `win`, the main window."""
        super().__init__(win)
        self._win = win

    def eventFilter(self, obj, event):
        """On WinIdChange, subclass the new handle; every event goes on."""
        try:
            if obj is self._win and event.type() == QEvent.Type.WinIdChange:
                QTimer.singleShot(0, lambda: listen(self._win))
        except RuntimeError:
            pass
        return False


def listen(win):
    """Catch the Show and Exit messages posted to `win` from now on; True when it listens."""
    try:
        hwnd = int(win.winId())
    except (RuntimeError, TypeError, ValueError):
        return False
    if not hwnd:
        return False
    if hwnd in _LISTENING:
        return True
    comctl = _comctl32()
    if comctl is None:
        return False

    def procedure(handle, message, wparam, lparam, _subclass_id, _data):
        try:
            if answer(win, message):
                return 0
            if message == WM_NCDESTROY:  # the window goes: take the subclass off, as Windows asks
                comctl.RemoveWindowSubclass(handle, callback, SUBCLASS_ID)
                _LISTENING.pop(int(handle or 0), None)
        except Exception:  # noqa: BLE001 - a message is never lost to an error here
            pass
        return comctl.DefSubclassProc(handle, message, wparam, lparam)

    callback = SUBCLASSPROC(procedure)
    _KEEP.append(callback)
    if not comctl.SetWindowSubclass(hwnd, callback, SUBCLASS_ID, 0):
        return False
    _LISTENING[hwnd] = callback
    if getattr(win, "_spnav_handle_watch", None) is None:
        win._spnav_handle_watch = _NewHandle(win)
        win.installEventFilter(win._spnav_handle_watch)
    return True
