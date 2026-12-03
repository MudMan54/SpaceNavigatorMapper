"""The game's settings that changed since the profile's backup (v108.219; no Qt).

Backup ▾ > View Game Changes since backup lists, setting by setting, only
what differs between the game's files in the profile's backup and the game's
files now: its name, its value in the backup and its value now; then the
settings that are new, and those that are gone. Compare (game_files.compare)
shows the changed lines; this shows the changed settings.

A settings file is read line by line, whatever its game:

    DisplayMode@0;22564;43096 = Fullscreen // ...   Call of Duty "@" style (MW4, BO6)
    DisplayMode:0.0 = "Fullscreen" // ...           Call of Duty MWIII (.cst)
    fullscreen_mode = "1" // 0 to 3                 key = value, with [sections]
    setcl -1492172900 "Fullscreen"                  set-style (Modern Warfare 2019)
    GstRender.FullscreenEnabled 1                   key value (Battlefield)

A comment line just above a setting is its description in the game's own
words ("// Fullscreen mode" above DisplayMode); the report shows it as the
setting's name, with the key after it. A setting without one is named from
its key ("VideoMemoryScale" becomes "Video memory scale"). The "@0;22564;43096"
of a Call of Duty key is shown as nothing ("@1": "#1"), and a value's quotes
and trailing // comment are left out, so a changed comment is no change.
"""

import os
import re

from . import game_files as gf

COMMENT_STARTS = ("//", "#", ";")
SET_COMMANDS = ("set", "seta", "sets", "setu", "setcl", "bind")
LABEL_MAX = 72  # characters of a setting's name in the report
VALUE_MAX = 40  # characters of a value in the report
COD_KEY = re.compile(r"^(?P<name>[^@;:=\s]+)@(?P<index>\d+)(?:;.*)?$")
CST_KEY = re.compile(r"^(?P<name>[^@;:=\s]+):(?P<index>[0-9.]+)$")
WORDS = re.compile(r"[A-Z]+(?=[A-Z][a-z]|\d|\b|_)|[A-Z]?[a-z]+|[A-Z]+|\d+")


def _cut_comment(text):
    """`text` without a // comment outside quotes."""
    quoted = False
    for n, char in enumerate(text):
        if char == '"':
            quoted = not quoted
        elif not quoted and text.startswith("//", n):
            return text[:n]
    return text


def _unquote(value):
    """A value without the quotes around it."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def short_key(key):
    """The key as shown: 'DisplayMode@0;22564;43096' -> 'DisplayMode', '@1' -> 'DisplayMode #1'."""
    section, _, name = key.rpartition("] ")
    prefix = f"{section}] " if section else ""
    for pattern in (COD_KEY, CST_KEY):
        match = pattern.match(name)
        if match:
            index = match.group("index")
            plain = index in ("0", "0.0")
            return prefix + match.group("name") + ("" if plain else f" #{index}")
    return prefix + name


def key_words(key):
    """A key as words: 'VideoMemoryScale' -> 'Video memory scale', 'fullscreen_mode' -> 'Fullscreen mode'."""
    shown = short_key(key)
    section, _, name = shown.rpartition("] ")
    parts = []
    for part in re.split(r"[._\s]+", name):
        words = WORDS.findall(part) or [part]
        parts += [w if (w.isupper() and len(w) > 1) or w.isdigit() else w.lower() for w in words]
    text = " ".join(p for p in parts if p)
    text = text[:1].upper() + text[1:] if text else name
    return f"{section}] {text}" if section else text


def _norm_key(key):
    """The key that matches the same setting in another copy of the file (no Call of Duty hashes)."""
    match = COD_KEY.match(key)
    return f"{match.group('name')}@{match.group('index')}" if match else key


def read_settings(text):
    """The settings of a settings file's text, in file order.

    [(key, value, description)]: key without Call of Duty hashes (a [section]
    before it when the file has sections, '#2' when it repeats), the value
    without quotes or comment, and the comment line just above it ("" when none).
    """
    out, seen = [], {}
    section, comment = "", ""
    for raw in text.splitlines():
        line = raw.strip().lstrip("﻿")
        if not line:
            comment = ""
            continue
        if line.startswith(COMMENT_STARTS):
            comment = line.lstrip("/#; \t").strip()
            continue
        if line.startswith("[") and line.endswith("]"):
            section, comment = line[1:-1].strip(), ""
            continue
        body = _cut_comment(line).strip()
        if "=" in body:
            key, _, value = body.partition("=")
            key = key.strip()
        else:
            tokens = body.split(None, 2)
            if tokens and tokens[0].lower() in SET_COMMANDS and len(tokens) > 1:
                key, value = " ".join(tokens[:2]), tokens[2] if len(tokens) > 2 else ""
            else:
                key, _, value = body.partition(" ")
        if not key:
            comment = ""
            continue
        key = _norm_key(key)
        if section:
            key = f"[{section}] {key}"
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            key = f"{key} #{seen[key]}"
        out.append((key, _unquote(value), comment))
        comment = ""
    return out


def setting_name(key, description):
    """How a setting is named in the report: the game's description, with the key after it."""
    shown = short_key(key)
    if description and not description[:1].isdigit() and not description.lower().startswith(("one of", "-")):
        room = max(12, LABEL_MAX - len(shown) - 3)  # a long description is cut, the key kept whole
        return f"{_fit(description, room)} ({shown})"
    return key_words(key)


def file_changes(before, after):
    """What differs, setting by setting, between two copies of a settings file (bytes).

    {"changed": [(name, before, after)], "new": [(name, value)], "gone": [(name, value)],
    "binary": bool}; for binary files only "binary" is True.
    """
    result = {"changed": [], "new": [], "gone": [], "binary": False}
    if not (gf.is_text(before) and gf.is_text(after)):
        result["binary"] = True
        return result
    old = read_settings(before.decode("utf-8", errors="replace"))
    new = read_settings(after.decode("utf-8", errors="replace"))
    old_values = {key: (value, note) for key, value, note in old}
    new_keys = set()
    for key, value, note in new:
        new_keys.add(key)
        if key not in old_values:
            result["new"].append((setting_name(key, note), value))
        elif old_values[key][0] != value:
            result["changed"].append(
                (setting_name(key, note or old_values[key][1]), old_values[key][0], value)
            )
    for key, value, note in old:
        if key not in new_keys:
            result["gone"].append((setting_name(key, note), value))
    return result


def setting_changes(data, folder):
    """The settings that changed between the backup (ZIP bytes) and the game's files now in `folder`.

    {"files": [(name, file_changes)], "unchanged_files": [names whose bytes differ but no setting],
     "only_backup": [names], "only_now": [names], "same": count of files as in the backup}.
    """
    saved = gf.zip_members(data)
    now = gf.current_files(folder) if os.path.isdir(folder) else {}
    result = {"files": [], "unchanged_files": [], "only_backup": [], "only_now": [], "same": 0}
    for name in sorted(set(saved) | set(now), key=str.casefold):
        if name not in now:
            result["only_backup"].append(name)
        elif name not in saved:
            result["only_now"].append(name)
        elif saved[name] == now[name]:
            result["same"] += 1
        else:
            changes = file_changes(saved[name], now[name])
            if changes["binary"] or changes["changed"] or changes["new"] or changes["gone"]:
                result["files"].append((name, changes))
            else:
                result["unchanged_files"].append(name)
    return result


def counts(result):
    """(changed, new, gone) settings in all the files."""
    changes = [c for _name, c in result["files"]]
    return (
        sum(len(c["changed"]) for c in changes),
        sum(len(c["new"]) for c in changes),
        sum(len(c["gone"]) for c in changes),
    )


def _fit(text, width):
    """`text` cut to `width` characters (… at the end when cut)."""
    text = str(text)
    return text if len(text) <= width else text[: width - 1] + "…"


def _table(rows, heads):
    """Rows of columns, lined up, each column as wide as its widest cell."""
    rows = [heads] + rows
    widths = [max(len(r[n]) for r in rows) for n in range(len(heads))]
    lines = []
    for row in rows:
        cells = [cell.ljust(widths[n]) for n, cell in enumerate(row)]
        lines.append("    " + "   ".join(cells).rstrip())
    return lines


def changes_text(result, backup_name, saved, folder):
    """The changes as a report to read (fixed-width font)."""
    when = f", saved {saved}" if saved else ""
    out = [f"Game changes since the backup {backup_name}{when}.", f"The game's files now: {folder}", ""]
    changed, new, gone = counts(result)
    if not (result["files"] or result["only_backup"] or result["only_now"]):
        out.append("No setting has changed since the backup.")
        if result["unchanged_files"]:
            out.append(
                "Only spacing, comments or order differ in: " + ", ".join(result["unchanged_files"]) + "."
            )
        return "\n".join(out)
    out.append(
        f"{changed} setting{'s' if changed != 1 else ''} changed, {new} new, {gone} gone, "
        f"in {len(result['files'])} file{'s' if len(result['files']) != 1 else ''}."
    )
    for name, changes in result["files"]:
        out += ["", name]
        if changes["binary"]:
            out.append("    (not a text file: it has changed, but its settings cannot be listed)")
            continue
        if changes["changed"]:
            rows = [
                [_fit(label, LABEL_MAX), _fit(before, VALUE_MAX), _fit(after, VALUE_MAX)]
                for label, before, after in changes["changed"]
            ]
            out += _table(rows, ["Setting", "In the backup", "Now"])
        if changes["new"]:
            out += ["", "    New since the backup:"]
            out += _table(
                [[_fit(label, LABEL_MAX), _fit(value, VALUE_MAX)] for label, value in changes["new"]],
                ["Setting", "Now"],
            )
        if changes["gone"]:
            out += ["", "    Gone since the backup:"]
            out += _table(
                [[_fit(label, LABEL_MAX), _fit(value, VALUE_MAX)] for label, value in changes["gone"]],
                ["Setting", "In the backup"],
            )
    if result["unchanged_files"]:
        out += [
            "",
            "No setting changed (only spacing, comments or order) in: "
            + ", ".join(result["unchanged_files"]),
        ]
    if result["only_backup"]:
        out += ["", "Files only in the backup (Restore puts them back):"] + [
            f"    {n}" for n in result["only_backup"]
        ]
    if result["only_now"]:
        out += ["", "Files only now (Restore leaves them as they are):"] + [
            f"    {n}" for n in result["only_now"]
        ]
    return "\n".join(out)
