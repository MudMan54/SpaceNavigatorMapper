"""A profile's note (v108.187): text kept in the profile file, and whether it is important (no Qt).

A profile can carry a note: what the game or the Mapper needs set for the
profile to work (in-game key binds, Run as Administrator, a setting that is
not in the profile). In the file it is

    "note": {"text": "...", "important": true}

written only when there is text, so a profile without a note is as before,
and a profile from before simply has none. A note marked important makes the
profile name flash red and white when the profile is loaded, until the note
has been opened once; after that the name stays red.

v108.189: that the note has been opened is remembered on this PC (in
ui_preferences.json, by what the note says), so the name does not flash again
at the next start. It flashes again when the note's text changes, and on a
PC the note has not been opened on.

v108.190: a note can also hold screenshots, under "images" (note_images.py),
written only when it has some. last_config.json leaves them out while a
profile file is loaded (without_note_images()): that file has them.

v108.195: the note also keeps when it was last saved, under "saved"
("2026-11-25 14:05"), shown in the Profile Note window beside the profile's
name.
"""

import copy
import hashlib
import json
from datetime import datetime

from .backups import save_with_backup
from .note_images import clean_images, images_summary, merge_images

NOTE_MAX_CHARS = 4000  # more is cut off: a note, not a document
TIP_CHARS = 600  # as much of the note as the profile name's tip shows
FLASH_MS = 500  # the name changes colour twice a second: one flash a second
RED, WHITE = "#ff4040", "#ffffff"

UNREAD, READ, PLAIN = "unread", "read", "plain"  # what the profile name shows

READ_PREFERENCE = "profile_notes_read"  # ui_preferences.json: the marks of the notes opened on this PC
READ_KEEP = 200  # notes remembered; the oldest are dropped beyond that
SAVED_FORMAT = "%Y-%m-%d %H:%M"  # v108.195: when the note was saved, as a screenshot's "taken"


def clean_note(text):
    """A note's text as it is kept: a string, its line ends alike, no blank ends, at most NOTE_MAX_CHARS."""
    if not isinstance(text, str):
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    return text[:NOTE_MAX_CHARS].rstrip()


def note_from_config(cfg):
    """(text, important) of the note in profile data `cfg`; ("", False) when it has none.

    A note that is only a string (written by hand) is taken as its text.
    """
    note = cfg.get("note") if isinstance(cfg, dict) else None
    if isinstance(note, str):
        return clean_note(note), False
    if not isinstance(note, dict):
        return "", False
    text = clean_note(note.get("text"))
    return text, bool(text and note.get("important"))


def note_saved_now(now=None):
    """When a note saved now was saved, as kept in the profile (v108.195): "2026-11-25 14:05"."""
    return (now or datetime.now()).strftime(SAVED_FORMAT)


def clean_saved(value):
    """A note's saved time as it is kept: a short string, else ""."""
    return value.strip()[:40] if isinstance(value, str) else ""


def note_saved_from_config(cfg):
    """When the note in profile data `cfg` was last saved (v108.195); "" when not recorded."""
    note = cfg.get("note") if isinstance(cfg, dict) else None
    return clean_saved(note.get("saved")) if isinstance(note, dict) else ""


def note_images_from_config(cfg):
    """The screenshots of the note in profile data `cfg` (v108.190): [] when it has none."""
    note = cfg.get("note") if isinstance(cfg, dict) else None
    return clean_images(note.get("images")) if isinstance(note, dict) else []


def note_to_config(text, important, images=(), saved=""):
    """The "note" entry of a profile file for this note, or None when it has no text and no screenshots.

    "images" is written only when there are some (v108.190), so a note of
    text alone is written as before; "saved", when the note was saved, only
    when it is known (v108.195).
    """
    text = clean_note(text)
    images = clean_images(list(images or ()))
    if not text and not images:
        return None
    entry = {"text": text, "important": bool(text and important)}
    if images:
        entry["images"] = images
    saved = clean_saved(saved)
    if saved:
        entry["saved"] = saved
    return entry


def put_note(cfg, text, important, images=(), saved=""):
    """Set (or, without text or screenshots, remove) the note in profile data `cfg`; returns `cfg`."""
    entry = note_to_config(text, important, images, saved)
    if entry is None:
        cfg.pop("note", None)
    else:
        cfg["note"] = entry
    return cfg


KEEP = object()  # write_note_to_profile(): leave the file's screenshots as they are


def read_profile_file(path):
    """The profile data in file `path`. Raises OSError or ValueError when it is not a profile."""
    with open(path, encoding="utf-8") as stream:
        cfg = json.load(stream)
    if not isinstance(cfg, dict):
        raise ValueError("not a profile file")
    return cfg


def update_profile_file(path, change, backup_directory):
    """Apply `change(cfg)` to the profile in file `path` and write it; the rest stays as it is.

    The file's previous contents go to the backups folder first, as with
    every save. Raises OSError or ValueError when the file cannot be read as
    a profile or written. Returns the backup's path.
    """
    cfg = read_profile_file(path)
    change(cfg)
    return save_with_backup(path, cfg, backup_directory)


def write_note_to_profile(path, text, important, backup_directory, images=KEEP, extra=None, saved=KEEP):
    """Write only the note into the profile file `path`; the rest of the file stays as it is.

    v108.190: `images` are the note's screenshots (KEEP: those in the file
    stay), and `extra` other profile fields written with it (the capture
    prompt's settings), in the same save. v108.195: `saved`, when the note
    was saved (KEEP: as the file has it). The file's previous contents go to
    the backups folder first, as with every save. Raises OSError or
    ValueError when the file cannot be read as a profile or written.
    """

    def change(cfg):
        kept = note_images_from_config(cfg) if images is KEEP else images
        when = note_saved_from_config(cfg) if saved is KEEP else saved
        put_note(cfg, text, important, kept, when)
        for key, value in (extra or {}).items():
            if value is None:
                cfg.pop(key, None)
            else:
                cfg[key] = value

    return update_profile_file(path, change, backup_directory)


def copy_images_to_profile(path, images, backup_directory, replace_same_caption=False):
    """Add screenshots to the note of the profile in file `path` (v108.190); returns merge_images()' report.

    The profile's note text stays as it is. Pictures already there are
    skipped; with `replace_same_caption`, one with the caption of a picture
    there replaces it. Nothing is written when nothing changes.
    """
    cfg = read_profile_file(path)
    text, important = note_from_config(cfg)
    merged, report = merge_images(note_images_from_config(cfg), images, replace_same_caption)
    if report["added"] or report["replaced"]:
        put_note(cfg, text, important, merged, note_saved_now())  # v108.195: its note changed now
        save_with_backup(path, cfg, backup_directory)
    return report


def without_note_images(cfg):
    """A copy of profile data `cfg` without the note's screenshots and the game's files (for last_config.json).

    While a profile file is loaded, it has them: last_config.json, written at
    every load, save and exit, does not repeat megabytes of pictures (v108.190)
    or the ZIP of the game's settings (v108.194).
    """
    note = cfg.get("note") if isinstance(cfg, dict) else None
    has_images = isinstance(note, dict) and "images" in note
    if not isinstance(cfg, dict) or (not has_images and "game_files" not in cfg):
        return cfg
    out = dict(cfg)
    out.pop("game_files", None)
    if has_images:
        out["note"] = {k: copy.deepcopy(v) for k, v in note.items() if k != "images"}
        if not out["note"].get("text"):
            out.pop("note")
    return out


def note_mark(text):
    """A short mark of what a note says: another text gives another mark (v108.189)."""
    return hashlib.sha256(clean_note(text).encode("utf-8")).hexdigest()[:16]


def clean_read(stored):
    """The remembered marks as read from the preferences: a list of strings, each once, oldest first."""
    marks = []
    for mark in stored if isinstance(stored, list) else ():
        if isinstance(mark, str) and mark and mark not in marks:
            marks.append(mark)
    return marks


def note_read(stored, text):
    """True when a note saying this has been opened on this PC (v108.189).

    It goes by what the note says, not by its file: the profile can be
    renamed, saved under another name or come back as the last
    configuration at start-up and its note stays read. A note without text
    has nothing to read: True.
    """
    text = clean_note(text)
    return not text or note_mark(text) in clean_read(stored)


def with_note_read(stored, text, keep=READ_KEEP):
    """`stored` with a note saying this remembered as opened (a new list, the newest last).

    Beyond `keep` notes the oldest are dropped. Without text, nothing is added.
    """
    marks = clean_read(stored)
    text = clean_note(text)
    if text:
        mark = note_mark(text)
        if mark in marks:
            marks.remove(mark)
        marks.append(mark)
    return marks[-max(1, int(keep)) :]


def name_state(text, important, seen):
    """What the profile name shows: UNREAD (it flashes), READ (steady red) or PLAIN (as always)."""
    if not (clean_note(text) and important):
        return PLAIN
    return READ if seen else UNREAD


def flash_colour(state, phase):
    """The profile name's colour for `state`: red and white in turn while unread, red once read, else None."""
    if state == UNREAD:
        return RED if phase else WHITE
    return RED if state == READ else None


def name_tip(text, important, seen, images=()):
    """The profile name's hover tip: what a click does, and the note (its first TIP_CHARS characters)."""
    text = clean_note(text)
    pictures = images_summary(list(images or ()))
    if not text:
        if pictures:
            return f"Note: {pictures} (right-click to open it; a click chooses the target program's window)."
        return (
            "Click: choose the target program's window.\n"
            "Right-click: add a note to this profile (also Options > Profile Note…)."
        )
    shown = text if len(text) <= TIP_CHARS else text[:TIP_CHARS].rstrip() + "…"
    state = name_state(text, important, seen)
    if state == UNREAD:
        head = "⚠ Important note, not opened yet: click the name to read it."
    elif state == READ:
        head = "Important note (right-click to open it; a click chooses the target program's window):"
    else:
        head = "Note (right-click to open it; a click chooses the target program's window):"
    tail = f"\n\nWith {pictures}." if pictures else ""
    return f"{head}\n\n{shown}{tail}"


def tray_line(text, important, seen):
    """A line for the tray icon's tip while an important note has not been opened, else ""."""
    return "\n⚠ Important profile note: open it" if name_state(text, important, seen) == UNREAD else ""
