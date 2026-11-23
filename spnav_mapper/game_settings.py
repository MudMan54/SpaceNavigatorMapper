"""A game's own settings file: its display mode, its monitor, and Borderless (v108.190; no Qt).

The screenshot prompt reads the settings file chosen for the profile to warn
when the game runs in exclusive fullscreen (a screenshot then comes out
black, and a click on the Mapper minimizes the game), and to pick the
monitor named in it. For the formats whose file lists its own choices it can
switch the game to Borderless at its next launch, once it has fully closed
(the game rewrites the file when it exits).

Formats, found from the file's contents:

    Call of Duty, "@" style (MW4, BO6, Call of Duty HQ)  s.1.0.cod26.txt, s.1.0.cod24.txt0/.txt1
        DisplayMode@0;22564;43096 = Fullscreen borderless window // one of ...
        PreferredDisplayMode@0;15994;11445 = Fullscreen borderless window // one of ...
        Monitor@0;2059;35888 = ASUS VG32VQR
    Call of Duty MWIII                                   options.4.cod23.cst
        DisplayMode:0.0 = "Fullscreen borderless window" // one of [...]
    Black Ops Cold War                                   config.ini
        fullscreen_mode = "2" // 0 to 3     (0 Windowed, 1 Fullscreen, 2 Fullscreen Window, 3 Extended)
    Vanguard (read only)                                 adv_options.ini     DisplayMode = "Fullscreen"
    Modern Warfare 2019 (read only)                      config.cfg          setcl -1492172900 "Fullscreen"
    Battlefield (read only)                              PROFSAVE_profile    GstRender.FullscreenEnabled 1

The read-only ones do not list their choices: the Mapper cannot know which
value is Borderless, so it only reads them. Only the value of a line is ever
changed; the rest of the line and of the file stay byte for byte as they were.
"""

import ntpath
import os
import re
import shutil
import tempfile
from datetime import datetime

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
PENDING_PREFERENCE = "pending_borderless"  # ui_preferences.json: switches waiting for the game to close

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
    """One settings-file format: how to find its display-mode lines, read them and switch them."""

    def __init__(self, ident, label, lines, read, borderless=None, monitor=None):
        """A format: its id and name, its line patterns, how to read a value, its Borderless value."""
        self.ident, self.label = ident, label
        self.lines = tuple(re.compile(p, re.M) for p in lines)  # [0]: the display mode itself
        self.read = read  # value text -> mode
        self.borderless = borderless  # the value written for Borderless; None: read only
        self.monitor = re.compile(monitor, re.M) if monitor else None

    @property
    def editable(self):
        """True when the Mapper can switch this game to Borderless."""
        return self.borderless is not None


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
        "Fullscreen borderless window",
        r"^[ \t]*Monitor@[^=\r\n]*=[ \t]*(?P<value>[^\r\n]*?)[ \t]*(?://[^\r\n]*)?(?=\r?$)",
    ),
    Format(
        "cod_cst",
        "Call of Duty MWIII",
        (
            r"^(?P<head>\ufeff?[ \t]*DisplayMode:[0-9.]+[ \t]*=[ \t]*)" + _QUOTED + _TAIL,
            r"^(?P<head>\ufeff?[ \t]*PreferredDisplayMode:[0-9.]+[ \t]*=[ \t]*)" + _QUOTED + _TAIL,
        ),
        _cod_mode,
        '"Fullscreen borderless window"',
        r'^[ \t]*Monitor:[0-9.]+[ \t]*=[ \t]*"(?P<value>[^"\r\n]*)"',
    ),
    Format(
        "cold_war",
        "Call of Duty Black Ops Cold War",
        (r"^(?P<head>\ufeff?[ \t]*fullscreen_mode[ \t]*=[ \t]*)" + _QUOTED + _TAIL,),
        _cold_war_mode,
        '"2"',
    ),
    Format(
        "mw2019",
        "Call of Duty Modern Warfare (2019), read only",
        (r"^(?P<head>\ufeff?[ \t]*setcl[ \t]+-1492172900[ \t]+)" + _QUOTED + r"(?P<tail>[^\r\n]*)(?=\r?$)",),
        _cod_mode,
    ),
    Format(
        "vanguard",
        "Call of Duty Vanguard, read only",
        (r"^(?P<head>\ufeff?[ \t]*DisplayMode[ \t]*=[ \t]*)" + _QUOTED + _TAIL,),
        _cod_mode,
    ),
    Format(
        "battlefield",
        "Battlefield, read only",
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
    """What a settings file's text says: {"format", "label", "mode", "value", "monitor", "editable"}.

    "format" is "" when no known display-mode line is found.
    """
    fmt = find_format(text)
    if fmt is None:
        return {"format": "", "label": "", "mode": UNKNOWN, "value": "", "monitor": "", "editable": False}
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
        "editable": fmt.editable,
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


def borderless_text(text, fmt):
    """(new text, lines changed) with the format's display-mode lines set to Borderless.

    Only each line's value changes. None when the format is read only or its
    display-mode line is missing.
    """
    if fmt is None or not fmt.editable or not fmt.lines[0].search(text):
        return None
    changed = 0
    for pattern in fmt.lines:

        def swap(match):
            nonlocal changed
            if match.group("value") == fmt.borderless:
                return match.group(0)
            changed += 1
            return match.group("head") + fmt.borderless + match.group("tail")

        text = pattern.sub(swap, text)
    return text, changed


def writable(path):
    """True when the file can be written (not read-only)."""
    return os.path.isfile(path) and os.access(path, os.W_OK)


def _backup(path, backup_dir, data):
    """Keep `data` (the file's bytes before the change) in the backups folder; returns its path."""
    os.makedirs(backup_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    base = os.path.join(backup_dir, f"{ntpath.basename(path) or os.path.basename(path)}_{stamp}")
    for n in range(1000):
        target = f"{base}{'_' + str(n) if n else ''}.bak"
        try:
            with open(target, "xb") as stream:
                stream.write(data)
            return target
        except FileExistsError:
            continue
    raise OSError("Could not allocate a unique backup filename")


def _replace(path, data):
    """Write `data` to `path` through a temporary file beside it, so the file is never half written."""
    folder = os.path.dirname(os.path.abspath(path))
    handle, temporary = tempfile.mkstemp(dir=folder, prefix=".spnav-", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            shutil.copymode(path, temporary)
        except OSError:
            pass
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def switch_to_borderless(files, backup_dir):
    """Set the game's display mode to Borderless in each of `files` (a settings file and its copy).

    Every file is checked first, then each is backed up and written: when
    one cannot be changed, none is. Returns {"ok", "message", "backups",
    "changed"}.
    """
    plans = []
    for path in files:
        name = os.path.basename(path)
        if not os.path.isfile(path):
            return {"ok": False, "message": f"{name} is not there.", "backups": [], "changed": 0}
        if not writable(path):
            return {
                "ok": False,
                "message": f"{name} is read-only: nothing was changed.",
                "backups": [],
                "changed": 0,
            }
        try:
            with open(path, "rb") as stream:
                data = stream.read()
        except OSError as exc:
            return {"ok": False, "message": f"{name} cannot be read: {exc}", "backups": [], "changed": 0}
        text = decode(data)
        plan = borderless_text(text, find_format(text))
        if plan is None:
            return {
                "ok": False,
                "message": f"The Display Mode line was not found in {name}: nothing was changed.",
                "backups": [],
                "changed": 0,
            }
        plans.append((path, data, plan))
    backups, changed = [], 0
    for path, data, (text, lines) in plans:
        if not lines:
            continue  # already Borderless
        backups.append(_backup(path, backup_dir, data))
        _replace(path, encode(text))
        changed += lines
    names = ", ".join(os.path.basename(p) for p, *_ in plans)
    message = f"Borderless set in {names}" if changed else f"{names}: already Borderless, nothing to change"
    return {"ok": True, "message": message, "backups": backups, "changed": changed}


# --- Paths that work under any user name ------------------------------------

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

    C:\\Users\\Don\\AppData\\Local\\Activision\\... becomes %LOCALAPPDATA%\\Activision\\...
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


# --- Switches waiting for the game to close ----------------------------------


def clean_pending(stored):
    """The waiting switches as read from the preferences: [{"files": [...], "exe": "...", "game": "..."}]."""
    out = []
    for entry in stored if isinstance(stored, list) else ():
        if not isinstance(entry, dict):
            continue
        files = [f for f in entry.get("files") or () if isinstance(f, str) and f]
        exe = entry.get("exe") if isinstance(entry.get("exe"), str) else ""
        if files:
            out.append({"files": files, "exe": exe, "game": str(entry.get("game") or "")})
    return out


def with_pending(stored, files, exe, game=""):
    """`stored` with a switch to Borderless for `files` added (the same files once)."""
    keys = {_norm(f) for f in files}
    out = [e for e in clean_pending(stored) if not keys & {_norm(f) for f in e["files"]}]
    out.append({"files": list(files), "exe": exe or "", "game": game or ""})
    return out


def without_pending(stored, files):
    """`stored` without the switch for `files`."""
    keys = {_norm(f) for f in files}
    return [e for e in clean_pending(stored) if not keys & {_norm(f) for f in e["files"]}]


def is_pending(stored, files):
    """True when a switch to Borderless is waiting for any of `files`."""
    keys = {_norm(f) for f in files}
    return any(keys & {_norm(f) for f in e["files"]} for e in clean_pending(stored))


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
