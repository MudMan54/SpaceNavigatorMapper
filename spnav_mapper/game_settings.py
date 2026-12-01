"""A game's own settings file: its display mode and its monitor (v108.190; no Qt).

The Profile Note window reads the settings file chosen for the profile to
warn when the game runs in fullscreen (a screenshot may then come out black),
and to pick the monitor named in it. v108.197: the Mapper no longer changes
the file (the switch to Borderless at the next launch, v108.190 to v108.196,
is gone); it only reads it, and backs up its folder (game_files.py).

Formats, found from the file's contents:

    Call of Duty, "@" style (MW4, BO6, Call of Duty HQ)  s.1.0.cod26.txt, s.1.0.cod24.txt0/.txt1
        DisplayMode@0;22564;43096 = Fullscreen borderless window // one of ...
        PreferredDisplayMode@0;15994;11445 = Fullscreen borderless window // one of ...
        Monitor@0;2059;35888 = ASUS VG32VQR
    Call of Duty MWIII                                   options.4.cod23.cst
        DisplayMode:0.0 = "Fullscreen borderless window" // one of [...]
    Black Ops Cold War                                   config.ini
        fullscreen_mode = "2" // 0 to 3     (0 Windowed, 1 Fullscreen, 2 Fullscreen Window, 3 Extended)
    Vanguard                                             adv_options.ini     DisplayMode = "Fullscreen"
    Modern Warfare 2019                                  config.cfg          setcl -1492172900 "Fullscreen"
    Battlefield                                          PROFSAVE_profile    GstRender.FullscreenEnabled 1

"""

import os
import re

WINDOWED, EXCLUSIVE, BORDERLESS, EXTENDED, FULLSCREEN, UNKNOWN = (
    "windowed",
    "exclusive",
    "borderless",
    "extended",
    "fullscreen",  # fullscreen, but the file does not say whether exclusive or borderless
    "unknown",
)
MODE_TEXT = {
    WINDOWED: "Windowed",
    EXCLUSIVE: "Fullscreen (exclusive)",
    BORDERLESS: "Fullscreen borderless window",
    EXTENDED: "Fullscreen borderless extended window",
    FULLSCREEN: "Fullscreen (the file does not say whether borderless)",
    UNKNOWN: "not recognised",
}

_TAIL = r"(?P<tail>[ \t]*(?://[^\r\n]*)?)(?=\r?$)"
_PLAIN = r"(?P<value>[^\r\n]*?)"  # a value up to a // comment or the line's end
_QUOTED = r'(?P<value>"[^"\r\n]*")'

COD_NAMES = {
    "windowed": WINDOWED,
    "fullscreen": EXCLUSIVE,
    "fullscreen borderless window": BORDERLESS,
    "fullscreen borderless extended window": EXTENDED,
}
COLD_WAR_NUMBERS = {"0": WINDOWED, "1": EXCLUSIVE, "2": BORDERLESS, "3": EXTENDED}


class Format:
    """One settings-file format: how to find its display-mode lines and read them."""

    def __init__(self, ident, label, lines, read, monitor=None):
        """A format: its id and name, its line patterns, how to read a value, its monitor line."""
        self.ident, self.label = ident, label
        self.lines = tuple(re.compile(p, re.M) for p in lines)  # [0]: the display mode itself
        self.read = read  # value text -> mode
        self.monitor = re.compile(monitor, re.M) if monitor else None


def _cod_mode(value):
    """The mode a Call of Duty display-mode value names."""
    return COD_NAMES.get(value.strip().strip('"').strip().casefold(), UNKNOWN)


def _cold_war_mode(value):
    """The mode Cold War's fullscreen_mode number names."""
    return COLD_WAR_NUMBERS.get(value.strip().strip('"').strip(), UNKNOWN)


def _battlefield_mode(value):
    """Battlefield's FullscreenEnabled: 0 windowed, 1 fullscreen (exclusive or not, unsaid)."""
    return WINDOWED if value.strip() == "0" else FULLSCREEN if value.strip() == "1" else UNKNOWN


FORMATS = (
    Format(
        "cod",
        "Call of Duty (MW4, BO6, Call of Duty HQ)",
        (
            r"^(?P<head>\ufeff?[ \t]*DisplayMode@[^=\r\n]*=[ \t]*)" + _PLAIN + _TAIL,
            r"^(?P<head>\ufeff?[ \t]*PreferredDisplayMode@[^=\r\n]*=[ \t]*)" + _PLAIN + _TAIL,
        ),
        _cod_mode,
        monitor=r"^[ \t]*Monitor@[^=\r\n]*=[ \t]*(?P<value>[^\r\n]*?)[ \t]*(?://[^\r\n]*)?(?=\r?$)",
    ),
    Format(
        "cod_cst",
        "Call of Duty MWIII",
        (
            r"^(?P<head>\ufeff?[ \t]*DisplayMode:[0-9.]+[ \t]*=[ \t]*)" + _QUOTED + _TAIL,
            r"^(?P<head>\ufeff?[ \t]*PreferredDisplayMode:[0-9.]+[ \t]*=[ \t]*)" + _QUOTED + _TAIL,
        ),
        _cod_mode,
        monitor=r'^[ \t]*Monitor:[0-9.]+[ \t]*=[ \t]*"(?P<value>[^"\r\n]*)"',
    ),
    Format(
        "cold_war",
        "Call of Duty Black Ops Cold War",
        (r"^(?P<head>\ufeff?[ \t]*fullscreen_mode[ \t]*=[ \t]*)" + _QUOTED + _TAIL,),
        _cold_war_mode,
    ),
    Format(
        "mw2019",
        "Call of Duty Modern Warfare (2019)",
        (r"^(?P<head>\ufeff?[ \t]*setcl[ \t]+-1492172900[ \t]+)" + _QUOTED + r"(?P<tail>[^\r\n]*)(?=\r?$)",),
        _cod_mode,
    ),
    Format(
        "vanguard",
        "Call of Duty Vanguard",
        (r"^(?P<head>\ufeff?[ \t]*DisplayMode[ \t]*=[ \t]*)" + _QUOTED + _TAIL,),
        _cod_mode,
    ),
    Format(
        "battlefield",
        "Battlefield",
        (
            r"^(?P<head>\ufeff?[ \t]*GstRender\.FullscreenEnabled[ \t]+)(?P<value>\S+)(?P<tail>[ \t]*)(?=\r?$)",
        ),
        _battlefield_mode,
    ),
)
FORMATS_BY_ID = {f.ident: f for f in FORMATS}


def decode(data):
    """A settings file's text; encode() gives exactly the same bytes back."""
    return bytes(data).decode("utf-8", errors="surrogateescape")


def encode(text):
    """The bytes of a settings file's text from decode()."""
    return text.encode("utf-8", errors="surrogateescape")


def find_format(text):
    """The Format whose display-mode line is in `text`, or None."""
    return next((f for f in FORMATS if f.lines[0].search(text)), None)


def read_text(text):
    """What a settings file's text says: {"format", "label", "mode", "value", "monitor"}.

    "format" is "" when no known display-mode line is found.
    """
    fmt = find_format(text)
    if fmt is None:
        return {"format": "", "label": "", "mode": UNKNOWN, "value": "", "monitor": ""}
    value = fmt.lines[0].search(text).group("value").strip()
    monitor = ""
    if fmt.monitor is not None:
        found = fmt.monitor.search(text)
        monitor = found.group("value").strip() if found else ""
    return {
        "format": fmt.ident,
        "label": fmt.label,
        "mode": fmt.read(value),
        "value": value.strip('"'),
        "monitor": monitor,
    }


PAIR = re.compile(r"\.txt([01])$", re.I)


def paired_files(path):
    """[path, and its other copy when there is one]: s.1.0.cod24.txt0 and s.1.0.cod24.txt1 (BO6)."""
    found = PAIR.search(path or "")
    files = [path]
    if found:
        other = path[: found.start(1)] + ("1" if found.group(1) == "0" else "0")
        if os.path.isfile(other):
            files.append(other)
    return files


def modified_time(path):
    """The file's last-modified time, or 0.0 when it cannot be read."""
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def read_settings(path):
    """read_text() of the settings file `path` and its other copy (the copy saved last is read).

    Adds "path", "files" (the copies, the one read first), "saved" (its
    last-modified time) and "error" (why it could not be read, else "").
    """
    files = [p for p in paired_files(path) if os.path.isfile(p)]
    if not files:
        info = read_text("")
        info.update(path=path, files=[], saved=0.0, error="The file is not there.")
        return info
    files.sort(key=modified_time, reverse=True)
    try:
        with open(files[0], "rb") as stream:
            text = decode(stream.read())
    except OSError as exc:
        info = read_text("")
        info.update(path=path, files=files, saved=0.0, error=f"It cannot be read: {exc.strerror or exc}")
        return info
    info = read_text(text)
    info.update(path=path, files=files, saved=modified_time(files[0]), error="")
    if not info["format"]:
        info["error"] = "No display-mode line the Mapper knows is in it."
    return info


PLACEHOLDERS = ("%DOCUMENTS%", "%LOCALAPPDATA%", "%APPDATA%", "%USERPROFILE%")


def user_folders(documents="", environ=None):
    """[(placeholder, folder)] for this PC: the Documents folder and the user's AppData folders."""
    environ = os.environ if environ is None else environ
    profile = environ.get("USERPROFILE", "")
    documents = documents or (os.path.join(profile, "Documents") if profile else "")
    values = {
        "%DOCUMENTS%": documents,
        "%LOCALAPPDATA%": environ.get("LOCALAPPDATA", ""),
        "%APPDATA%": environ.get("APPDATA", ""),
        "%USERPROFILE%": profile,
    }
    return [(name, values[name]) for name in PLACEHOLDERS if values[name]]


def _norm(path):
    """A path for comparison (case and separators)."""
    return os.path.normcase(os.path.normpath(path))


def to_portable(path, folders):
    """`path` with the user's own folder replaced by its placeholder, so another PC finds it.

    C:\\Users\\<name>\\AppData\\Local\\Activision\\... becomes %LOCALAPPDATA%\\Activision\\...
    The longest matching folder is used (Documents may be inside OneDrive).
    """
    if not path:
        return ""
    best = None
    for name, folder in folders:
        root = _norm(folder)
        full = _norm(path)
        if full == root or full.startswith(root.rstrip("\\/") + os.sep):
            if best is None or len(root) > len(_norm(best[1])):
                best = (name, folder)
    if best is None:
        return path
    rest = os.path.normpath(path)[len(os.path.normpath(best[1])) :].lstrip("\\/")
    return best[0] + (os.sep + rest if rest else "")


def from_portable(text, folders):
    """The real path on this PC of a path from to_portable()."""
    if not text:
        return ""
    for name, folder in folders:
        if text[: len(name)].upper() == name:
            rest = text[len(name) :].lstrip("\\/")
            return os.path.join(folder, *re.split(r"[\\/]+", rest)) if rest else folder
    return text


# --- Picking the monitor -------------------------------------------------------


def choose_screen(names, remembered="", game="", monitor_matches=(), mapper=""):
    """(screen name, why) to capture, from the connected screens' device names `names`.

    In order: the screen chosen by hand for this profile (`remembered`), the
    one the game's window is on (`game`), the one the settings file names
    when exactly one monitor has that name (`monitor_matches`), the one the
    Mapper is not on, the first.
    """
    names = list(names)
    if not names:
        return "", ""
    if remembered in names:
        return remembered, "chosen for this profile"
    if game in names:
        return game, "the game is on it"
    matches = [m for m in monitor_matches if m in names]
    if len(matches) == 1:
        return matches[0], "named in the game's settings file"
    others = [n for n in names if n != mapper]
    if mapper and others:
        return others[0], "the Mapper is not on it"
    return names[0], ""


# --- The profile's "capture" entry --------------------------------------------


def clean_capture(entry):
    """The screenshot prompt's settings kept in a profile: {"settings_file", "screen"}, each when set.

    "settings_file" is the game's settings file, written with to_portable();
    "screen" the device name of the monitor chosen by hand for this profile.
    """
    out = {}
    if isinstance(entry, dict):
        for key in ("settings_file", "screen"):
            value = entry.get(key)
            if isinstance(value, str) and value.strip():
                out[key] = value.strip()[:1024]
    return out
