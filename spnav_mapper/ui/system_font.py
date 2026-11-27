"""Qt's default font: the one PyQt5 gave the Mapper, also under PyQt6 (v108.152, v108.204).

Qt 5.15 builds its default font from Windows' default GUI font ("MS Shell Dlg 2",
which Windows shows as Tahoma, 8 pt). Qt 6 picks another one (Segoe UI 9 pt, larger
again from Qt 6.8 on), which would make every text of the Mapper bigger and cut
some off. use_windows_gui_font() gives Qt the font Qt 5 had, so v108.204 looks as
v108.203 did. The family goes through Windows' font substitutes ("MS Shell Dlg 2"
is not a real font, and Qt 6's DirectWrite text engine finds only real ones).

The size, too, is the one Windows meant. Windows makes its GUI font for the DPI
the user signed in with (the system DPI), which stays the same until the next
sign-in, but Qt 5 converted it to points with the monitor's current DPI. So after
the Windows scale was changed without signing out, every Qt program started
afterwards got a default font too large or too small by the ratio of the two
(QTBUG-101951): from 225% down to 100%, 2.25 times too large. The size used here
is the GUI font's height at the sign-in DPI, as v108.152 made it.
"""

import ctypes
import sys

DEFAULT_GUI_FONT = 17  # GetStockObject index
LOGPIXELSY = 90  # GetDeviceCaps index
TOLERANCE = 0.05  # Qt's rounding stays well inside 5%
SUBSTITUTES_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\FontSubstitutes"


class LOGFONTW(ctypes.Structure):
    _fields_ = [
        ("lfHeight", ctypes.c_long),
        ("lfWidth", ctypes.c_long),
        ("lfEscapement", ctypes.c_long),
        ("lfOrientation", ctypes.c_long),
        ("lfWeight", ctypes.c_long),
        ("lfItalic", ctypes.c_ubyte),
        ("lfUnderline", ctypes.c_ubyte),
        ("lfStrikeOut", ctypes.c_ubyte),
        ("lfCharSet", ctypes.c_ubyte),
        ("lfOutPrecision", ctypes.c_ubyte),
        ("lfClipPrecision", ctypes.c_ubyte),
        ("lfQuality", ctypes.c_ubyte),
        ("lfPitchAndFamily", ctypes.c_ubyte),
        ("lfFaceName", ctypes.c_wchar * 32),
    ]


def system_dpi():
    """The DPI Windows was signed in with (0 when unknown)."""
    try:
        user32 = ctypes.windll.user32
        try:
            dpi = int(user32.GetDpiForSystem())  # Windows 10 1607 and later
        except (AttributeError, OSError):
            dpi = 0
        if dpi > 0:
            return dpi
        gdi32 = ctypes.windll.gdi32
        user32.GetDC.restype = ctypes.c_void_p
        user32.GetDC.argtypes = [ctypes.c_void_p]
        user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        gdi32.GetDeviceCaps.argtypes = [ctypes.c_void_p, ctypes.c_int]
        dc = user32.GetDC(None)
        if not dc:
            return 0
        try:
            return int(gdi32.GetDeviceCaps(dc, LOGPIXELSY))
        finally:
            user32.ReleaseDC(None, dc)
    except (AttributeError, OSError, TypeError, ValueError):
        return 0


def windows_gui_font():
    """(height in pixels, face name, sign-in DPI) of Windows' default GUI font, or None."""
    if sys.platform != "win32":
        return None
    try:
        gdi32 = ctypes.windll.gdi32
        gdi32.GetStockObject.restype = ctypes.c_void_p
        gdi32.GetStockObject.argtypes = [ctypes.c_int]
        gdi32.GetObjectW.restype = ctypes.c_int
        gdi32.GetObjectW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        handle = gdi32.GetStockObject(DEFAULT_GUI_FONT)
        if not handle:
            return None
        font = LOGFONTW()
        if not gdi32.GetObjectW(handle, ctypes.sizeof(font), ctypes.byref(font)):
            return None
        dpi = system_dpi()
        if dpi <= 0 or not font.lfHeight:
            return None
        return int(font.lfHeight), str(font.lfFaceName), dpi
    except (AttributeError, OSError, TypeError, ValueError):
        return None


def _family_key(name):
    """A font family name for comparing: Qt names Windows' "MS Shell Dlg" "MS Shell Dlg 2"."""
    return str(name or "").strip().lower().removesuffix(" 2")


def font_substitute(family):
    """The real font Windows draws for a substitute name ("MS Shell Dlg 2" -> "Tahoma"), else the name."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, SUBSTITUTES_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, family)
        real = str(value or "").split(",")[0].strip()
        return real or family
    except (ImportError, OSError, TypeError, ValueError, AttributeError):
        return family


def windows_default_font(gui_font, substitute=font_substitute):
    """(family, points) of the font Qt 5 gave the Mapper, from Windows' GUI font; None when unknown."""
    if not gui_font:
        return None
    try:
        height, face, dpi = gui_font
        height, dpi = abs(int(height)), float(dpi)
    except (TypeError, ValueError):
        return None
    face = str(face or "").strip()
    if height <= 0 or dpi < 48 or not face:
        return None
    if face == "MS Shell Dlg":
        face = "MS Shell Dlg 2"  # as Qt 5 named it: the version 2 mapping since Windows 2000
    return substitute(face), round(height * 72.0 / dpi, 2)


def use_windows_gui_font(app, note=None):
    """Give Qt the default font PyQt5 had (family and size); returns (family, points) when changed."""
    gui_font = windows_gui_font()
    wanted = windows_default_font(gui_font)
    if wanted is None:
        return None
    try:
        font = app.font()
        family, points = font.family(), float(font.pointSizeF())
        if note is not None:
            note(
                f"Default font: {family} {points:g} pt; Windows' GUI font {gui_font[1]} "
                f"{abs(gui_font[0])} px at the sign-in DPI {gui_font[2]}"
            )
        same_family = _family_key(font_substitute(family)) == _family_key(wanted[0])
        if same_family and abs(points - wanted[1]) <= TOLERANCE * wanted[1]:
            return None
        font.setFamily(wanted[0])
        font.setPointSizeF(wanted[1])
        app.setFont(font)
        if note is not None:
            if same_family or _family_key(family) == _family_key(gui_font[1]):
                note(
                    f"The Windows scale changed since sign-in: Qt's default font was {points:g} pt, "
                    f"now {wanted[1]:g} pt. Sign out of Windows and back in to finish the change."
                )
            else:
                note(
                    f"Default font {wanted[0]} {wanted[1]:g} pt, as with PyQt5 (Qt gave {family} {points:g} pt)."
                )
        return wanted
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return None
