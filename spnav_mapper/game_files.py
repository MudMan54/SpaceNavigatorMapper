"""A game's settings folder, kept in the profile as a ZIP (v108.194; no Qt).

The folder of the profile's game settings file (chosen in the screenshot
window), its subfolders included, is zipped into the profile file: MW4's
%LOCALAPPDATA%\\Activision\\Call of Duty\\players, BO6's
Documents\\Call of Duty BO6\\players, Cold War's ...\\player. It keeps the
game's graphics, display, audio and sensitivity settings (not its key binds:
Call of Duty keeps those with the account), so they can be compared after a
game update and put back.

    "game_files": {"name": "MW4_2026-11-24.zip", "folder": "%LOCALAPPDATA%\\\\...\\\\players",
                   "saved": "2026-11-24 12:50", "pc": "3f9c0a1b77d2", "files": 14,
                   "size": 38211, "data": "<base64 ZIP>"}

The ZIP's name is the profile's name and the day it was made. "pc" is a
short mark of the PC it was made on (not its name): Restore is offered only
there, since the files name that PC's monitor, graphics card and audio
devices. Restore is refused while the game runs (it rewrites its files when
it exits), and the current files are zipped into the backups folder first.
Only settings are kept: logs, crash dumps and large files are left out.
"""

import base64
import binascii
import difflib
import hashlib
import io
import os
import re
import shutil
import tempfile
import zipfile
from datetime import datetime

MAX_FILE_BYTES = 4 * 1024 * 1024  # a settings file larger than this is left out
MAX_TOTAL_BYTES = 24 * 1024 * 1024  # the folder's files together, before zipping
MAX_FILES = 2000
SKIP_EXTENSIONS = (".log", ".dmp", ".mdmp", ".tmp", ".etl", ".bak", ".old", ".lock")
SKIP_PREFIXES = (".spnav-",)  # the Mapper's own temporary files
DIFF_LINES = 200  # per file, in a comparison
DATE_FORMAT = "%Y-%m-%d"
SAVED_FORMAT = "%Y-%m-%d %H:%M"
BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


# --- Names ------------------------------------------------------------------------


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


def zip_name(profile_name, when=None):
    """'MW4_2026-11-24.zip': the profile's name and the day, as a file name Windows accepts."""
    stem = BAD_NAME.sub("_", (profile_name or "").strip()).strip(" ._") or "profile"
    return f"{stem}_{(when or datetime.now()).strftime(DATE_FORMAT)}.zip"


def before_restore_name(profile_name, when=None):
    """'MW4_before-restore_2026-11-24_12-50-03.zip': the game's files as they were before a restore."""
    stem = zip_name(profile_name, when)[: -len("_2026-11-24.zip")]
    return f"{stem}_before-restore_{(when or datetime.now()).strftime('%Y-%m-%d_%H-%M-%S')}.zip"


def pc_mark(identity):
    """A short mark of a PC from something unique to it: the same PC, the same mark."""
    return hashlib.sha256(f"spnav-pc:{identity}".encode("utf-8", "replace")).hexdigest()[:12]


def this_pc():
    """The mark of this PC: from Windows' MachineGuid, else the computer's network name."""
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Cryptography",
            0,
            winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0),
        ) as key:
            guid, _kind = winreg.QueryValueEx(key, "MachineGuid")
        if guid:
            return pc_mark(str(guid).lower())
    except (ImportError, OSError, AttributeError, TypeError, ValueError):
        pass
    import platform

    return pc_mark(platform.node().lower())


# --- What is kept -----------------------------------------------------------------


def kept(relative, size):
    """'' when a file of the folder is kept, else why not."""
    name = os.path.basename(relative)
    if name.startswith(SKIP_PREFIXES):
        return "the Mapper's own"
    if os.path.splitext(name)[1].lower() in SKIP_EXTENSIONS:
        return "not a settings file"
    if size > MAX_FILE_BYTES:
        return "too large"
    return ""


def collect(folder):
    """([(name in the ZIP, path, size)], [(name, why left out)]) for the files under `folder`."""
    files, skipped, total = [], [], 0
    for root, dirs, names in os.walk(folder):
        dirs.sort(key=str.casefold)
        for name in sorted(names, key=str.casefold):
            path = os.path.join(root, name)
            relative = os.path.relpath(path, folder).replace(os.sep, "/")
            try:
                size = os.path.getsize(path)
            except OSError:
                skipped.append((relative, "cannot be read"))
                continue
            why = kept(relative, size)
            if not why and (total + size > MAX_TOTAL_BYTES or len(files) >= MAX_FILES):
                why = "the backup is full"
            if why:
                skipped.append((relative, why))
                continue
            files.append((relative, path, size))
            total += size
    return files, skipped


def make_zip(folder):
    """(ZIP bytes, [names kept], [(name, why left out)]) of the settings under `folder`."""
    files, skipped = collect(folder)
    buffer = io.BytesIO()
    names = []
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for relative, path, _size in files:
            try:
                with open(path, "rb") as stream:
                    data = stream.read()
                stamp = datetime.fromtimestamp(os.path.getmtime(path)).timetuple()[:6]
            except OSError:
                skipped.append((relative, "cannot be read"))
                continue
            info = zipfile.ZipInfo(relative, date_time=max(stamp, (1980, 1, 1, 0, 0, 0)))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
            names.append(relative)
    return buffer.getvalue(), names, skipped


def new_backup(folder, portable_folder, profile_name, pc=None, when=None):
    """(the profile's "game_files" entry, [(name, why left out)]) for `folder`.

    Raises ValueError when the folder holds no settings file to keep.
    """
    if not os.path.isdir(folder):
        raise ValueError("The game's settings folder is not there.")
    data, names, skipped = make_zip(folder)
    if not names:
        raise ValueError("The game's settings folder has no settings file to keep.")
    when = when or datetime.now()
    entry = {
        "name": zip_name(profile_name, when),
        "folder": portable_folder or folder,
        "saved": when.strftime(SAVED_FORMAT),
        "pc": pc or this_pc(),
        "files": len(names),
        "size": len(data),
        "data": base64.b64encode(data).decode("ascii"),
    }
    return entry, skipped


def backup_from_zip(data, name, portable_folder, pc=None, when=None):
    """A profile's "game_files" entry from a ZIP file's bytes (v108.203: Backup ▾ > Browse…), put
    back into `portable_folder` (the game's settings folder) on this PC. Raises ValueError when it
    is not a ZIP with a file in it."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if archive.testzip() is not None:
                raise ValueError("The ZIP file is damaged.")
            names = [i.filename for i in archive.infolist() if not i.is_dir()]
    except (zipfile.BadZipFile, OSError, EOFError) as exc:
        raise ValueError("That is not a ZIP file.") from exc
    if not names:
        raise ValueError("The ZIP file has no files in it.")
    when = when or datetime.now()
    entry = {
        "name": os.path.basename(str(name)) or zip_name("backup", when),
        "folder": portable_folder or "",
        "saved": when.strftime(SAVED_FORMAT),
        "pc": pc or this_pc(),
        "files": len(names),
        "size": len(data),
        "data": base64.b64encode(data).decode("ascii"),
    }
    return entry


def clean_backup(entry):
    """A profile's "game_files" entry as read from its file, or None when it is not a usable one."""
    if not isinstance(entry, dict):
        return None
    data = entry.get("data")
    if not isinstance(data, str) or len(data) < 8:
        return None
    try:
        head = base64.b64decode(data[:8], validate=True)
    except (binascii.Error, ValueError):
        return None
    if not head.startswith(b"PK"):
        return None
    out = {"data": data}
    for key in ("name", "folder", "saved", "pc"):
        value = entry.get(key)
        out[key] = value.strip()[:1024] if isinstance(value, str) else ""
    for key in ("files", "size"):
        try:
            out[key] = max(0, int(entry.get(key) or 0))
        except (TypeError, ValueError):
            out[key] = 0
    if not out["name"].lower().endswith(".zip"):
        out["name"] = zip_name(out["name"] or "profile")
    return out


def backup_bytes(entry):
    """The ZIP's bytes (b"" when they cannot be decoded)."""
    try:
        return base64.b64decode((entry or {}).get("data") or "")
    except (binascii.Error, ValueError, TypeError):
        return b""


def summary(entry):
    """'MW4_2026-11-24.zip · 14 files · 38 KB · saved 2026-11-24 12:50', or '' without one."""
    if not entry:
        return ""
    size = entry.get("size") or len(backup_bytes(entry))
    shown = f"{max(1, round(size / 1024))} KB" if size < 1024 * 1024 else f"{size / (1024 * 1024):.1f} MB"
    count = entry.get("files", 0)
    return f"{entry['name']} · {count} file{'s' if count != 1 else ''} · {shown} · saved {entry.get('saved', '')}"


# --- Reading the ZIP ----------------------------------------------------------------


def safe_member(name):
    """True when a name in the ZIP stays inside the folder it is put back in."""
    if not name or name.endswith("/") or "\\" in name or name.startswith("/") or ":" in name:
        return False
    return all(part not in ("", ".", "..") for part in name.split("/"))


def zip_members(data):
    """{name: bytes} of the files in ZIP bytes `data`. Raises ValueError for a broken or unsafe ZIP."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            out = {}
            for info in archive.infolist():
                if info.is_dir():
                    continue
                if not safe_member(info.filename):
                    raise ValueError(f"{info.filename!r} would be written outside the game's folder")
                if info.file_size > MAX_FILE_BYTES:
                    raise ValueError(f"{info.filename} is too large")
                out[info.filename] = archive.read(info)
            return out
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        raise ValueError(f"The ZIP cannot be read: {exc}") from exc


def current_files(folder):
    """{name: bytes} of the settings under `folder` now (what a backup would keep)."""
    out = {}
    files, _skipped = collect(folder)
    for relative, path, _size in files:
        try:
            with open(path, "rb") as stream:
                out[relative] = stream.read()
        except OSError:
            continue
    return out


def is_text(data):
    """True for a text file (no NUL byte in its first 8 KB)."""
    return b"\x00" not in data[:8192]


def compare(data, folder):
    """How the game's files now differ from the backup.

    {"changed": [(name, [diff lines])], "only_backup": [names], "only_now": [names], "same": count}.
    """
    saved, now = zip_members(data), current_files(folder) if os.path.isdir(folder) else {}
    result = {"changed": [], "only_backup": [], "only_now": [], "same": 0}
    for name in sorted(set(saved) | set(now), key=str.casefold):
        if name not in now:
            result["only_backup"].append(name)
        elif name not in saved:
            result["only_now"].append(name)
        elif saved[name] == now[name]:
            result["same"] += 1
        else:
            result["changed"].append((name, diff_lines(saved[name], now[name])))
    return result


def diff_lines(before, after):
    """The lines that differ: '- line' in the backup, '+ line' now (binary files: their sizes)."""
    if not (is_text(before) and is_text(after)):
        return [f"(binary file: {len(before)} bytes in the backup, {len(after)} now)"]
    old = before.decode("utf-8", errors="replace").splitlines()
    new = after.decode("utf-8", errors="replace").splitlines()
    lines = []
    for line in difflib.unified_diff(old, new, lineterm="", n=0):
        if line.startswith(("---", "+++", "@@")):
            continue
        lines.append(f"{line[0]} {line[1:]}")
        if len(lines) >= DIFF_LINES:
            lines.append("… (more lines differ)")
            break
    return lines or ["(only line ends or spacing differ)"]


def compare_text(result, backup_name, folder):
    """A comparison as a report to read."""
    out = [f"Backup {backup_name} compared with the game's files now, in {folder}.", ""]
    changed, gone, new = result["changed"], result["only_backup"], result["only_now"]
    if not (changed or gone or new):
        out.append(f"No difference: the {result['same']} files are as in the backup.")
        return "\n".join(out)
    out.append(
        f"{len(changed)} changed, {len(gone)} only in the backup, {len(new)} only now, {result['same']} the same."
    )
    out.append("Lines: '-' as in the backup, '+' as now.")
    for name, lines in changed:
        out += ["", f"Changed: {name}"] + [f"    {line}" for line in lines]
    if gone:
        out += ["", "Only in the backup (Restore puts them back):"] + [f"    {name}" for name in gone]
    if new:
        out += ["", "Only now (Restore leaves them as they are):"] + [f"    {name}" for name in new]
    return "\n".join(out)


# --- Putting the files back ------------------------------------------------------------


def restore(data, folder, backup_dir, before_name):
    """Put the backup's files back into `folder`; the files there now are zipped into `backup_dir` first.

    Files in the folder that are not in the backup stay as they are. Every
    name is checked before anything is written. Returns {"ok", "message",
    "written", "before"} (the path of the ZIP of the files before).
    """
    try:
        members = zip_members(data)
    except ValueError as exc:
        return {"ok": False, "message": str(exc), "written": 0, "before": ""}
    if not members:
        return {"ok": False, "message": "The backup holds no file.", "written": 0, "before": ""}
    before = ""
    if os.path.isdir(folder):
        snapshot, names, _skipped = make_zip(folder)
        if names:
            os.makedirs(backup_dir, exist_ok=True)
            before = os.path.join(backup_dir, before_name)
            with open(before, "xb") as stream:
                stream.write(snapshot)
    written = 0
    for name, content in members.items():
        path = os.path.join(folder, *name.split("/"))
        try:
            with open(path, "rb") as stream:
                if stream.read() == content:
                    continue
        except OSError:
            pass
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):
            with open(path, "xb"):
                pass  # _replace() keeps an existing file's mode
        _replace(path, content)
        written += 1
    message = (
        f"{written} file{'s' if written != 1 else ''} put back"
        if written
        else "the game's files were already as in the backup"
    )
    return {"ok": True, "message": message, "written": written, "before": before}
