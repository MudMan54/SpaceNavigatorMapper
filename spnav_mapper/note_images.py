"""Screenshots kept with a profile's note (v108.190; no Qt).

A note can carry pictures as well as text: screenshots of the game's own
settings (its key binds, Hold or Toggle), so the profile keeps a picture of
what the game needs set. They are kept in the profile file, inside its note,
so they travel with a shared profile:

    "note": {"text": "...", "important": true,
             "images": [{"format": "png", "data": "<base64>", "caption": "Movement tab",
                         "taken": "2026-11-23 18:30", "width": 2560, "height": 1440}]}

"images" is written only when there are some, so a note without pictures is
written as before. last_config.json does not repeat them while a profile file
is loaded (without_note_images() in profile_note.py): the profile file has
them.
"""

import base64
import binascii
import hashlib
import json
from datetime import datetime

MAX_IMAGES = 24  # per note: more are not added
MAX_IMAGE_BYTES = 16 * 1024 * 1024  # one picture, decoded; a 4K PNG of a settings menu is 2-5 MB
CAPTION_MAX = 80
SHRINK_WIDTH = 2560  # "Keep at most 2560 pixels wide": a 4K screenshot to about half its size
SHRINK_PREFERENCE = "note_images_shrink"  # ui_preferences.json: True to shrink new pictures
CLIP_MIME = "application/x-spnav-note-image"  # the clipboard's copy, with caption and date
TAKEN_FORMAT = "%Y-%m-%d %H:%M"

SIGNATURES = (("png", b"\x89PNG\r\n\x1a\n"), ("jpg", b"\xff\xd8\xff"))


def image_format(data):
    """ "png" or "jpg" for the bytes of a PNG or JPEG picture, else ""."""
    head = bytes(data[:8]) if data else b""
    for name, signature in SIGNATURES:
        if head.startswith(signature):
            return name
    return ""


def clean_caption(text):
    """A caption as kept: one line, no blank ends, at most CAPTION_MAX characters."""
    if not isinstance(text, str):
        return ""
    return " ".join(text.split())[:CAPTION_MAX].rstrip()


def taken_now(now=None):
    """The time a picture is taken, as written: "2026-11-23 18:30"."""
    return (now or datetime.now()).strftime(TAKEN_FORMAT)


def new_image(data, caption="", width=0, height=0, taken=None):
    """A note picture from the bytes of a PNG or JPEG, or None when they are neither (or too large)."""
    data = bytes(data or b"")
    kind = image_format(data)
    if not kind or len(data) > MAX_IMAGE_BYTES:
        return None
    return {
        "format": kind,
        "data": base64.b64encode(data).decode("ascii"),
        "caption": clean_caption(caption),
        "taken": taken if isinstance(taken, str) and taken.strip() else taken_now(),
        "width": max(0, int(width or 0)),
        "height": max(0, int(height or 0)),
    }


def _head_format(text):
    """The picture format the start of a base64 string decodes to, or ""."""
    try:
        return image_format(base64.b64decode(text[:16], validate=True))
    except (binascii.Error, ValueError, TypeError):
        return ""


def clean_image(entry):
    """A picture as read from a file: its fields checked, or None when it is not one."""
    if not isinstance(entry, dict):
        return None
    data = entry.get("data")
    if not isinstance(data, str) or len(data) < 16 or len(data) > MAX_IMAGE_BYTES * 4 // 3 + 4:
        return None
    kind = _head_format(data)
    if not kind:
        return None

    def number(key):
        try:
            return max(0, int(entry.get(key) or 0))
        except (TypeError, ValueError):
            return 0

    taken = entry.get("taken")
    return {
        "format": kind,
        "data": data,
        "caption": clean_caption(entry.get("caption")),
        "taken": taken.strip()[:32] if isinstance(taken, str) else "",
        "width": number("width"),
        "height": number("height"),
    }


def clean_images(entries):
    """The pictures of a note as kept: each checked, each once, at most MAX_IMAGES."""
    images, marks = [], set()
    for entry in entries if isinstance(entries, list) else ():
        image = clean_image(entry)
        if image is None:
            continue
        mark = image_mark(image)
        if mark in marks:
            continue
        marks.add(mark)
        images.append(image)
        if len(images) >= MAX_IMAGES:
            break
    return images


def image_bytes(image):
    """The picture's PNG or JPEG bytes (b"" when they cannot be decoded)."""
    try:
        return base64.b64decode(image.get("data") or "")
    except (binascii.Error, ValueError, TypeError, AttributeError):
        return b""


def image_mark(image):
    """A short mark of a picture's contents: the same picture always has the same mark."""
    return hashlib.sha256(str(image.get("data", "")).encode("ascii", "replace")).hexdigest()[:16]


def image_label(image):
    """'2026-11-23 18:30 — Movement tab': when it was taken, and its caption."""
    parts = [p for p in (image.get("taken") or "", image.get("caption") or "") if p]
    return " — ".join(parts) or "Screenshot"


def image_size(image):
    """The picture's share of the profile file, in bytes (its base64 text)."""
    return len(image.get("data") or "")


def size_text(size):
    """A file size as shown: "820 KB", "4.2 MB"."""
    size = max(0, int(size))
    if size < 1024 * 1024:
        return f"{max(1, round(size / 1024)) if size else 0} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def images_summary(images):
    """'3 screenshots · 4.2 MB', or "" without any."""
    if not images:
        return ""
    count = len(images)
    total = sum(image_size(i) for i in images)
    return f"{count} screenshot{'s' if count != 1 else ''} · {size_text(total)}"


def shrunk_size(width, height, limit=SHRINK_WIDTH):
    """(width, height) at most `limit` wide, in proportion; as it is when already narrower."""
    width, height = int(width), int(height)
    if width <= limit or width <= 0:
        return width, height
    return limit, max(1, round(height * limit / width))


def same_caption(a, b):
    """True when two captions are the same apart from letter case (both not empty)."""
    a, b = clean_caption(a).casefold(), clean_caption(b).casefold()
    return bool(a) and a == b


def merge_images(existing, incoming, replace_same_caption=False):
    """(pictures, report): `incoming` added to `existing`.

    A picture that is already there (the same contents) is skipped, so copying
    twice does not double up. With `replace_same_caption`, a picture whose
    caption another one already has takes that one's place (after a game
    update: the new screenshot of the Movement tab replaces the old one).
    The report counts what was added, replaced, skipped as already there and
    left out because the note had MAX_IMAGES.
    """
    merged = [dict(i) for i in clean_images(existing)]
    marks = {image_mark(i) for i in merged}
    report = {"added": 0, "replaced": 0, "skipped": 0, "full": 0}
    for image in clean_images(incoming):
        mark = image_mark(image)
        if mark in marks:
            report["skipped"] += 1
            continue
        if replace_same_caption:
            index = next(
                (n for n, old in enumerate(merged) if same_caption(old["caption"], image["caption"])), None
            )
            if index is not None:
                marks.discard(image_mark(merged[index]))
                merged[index] = dict(image)
                marks.add(mark)
                report["replaced"] += 1
                continue
        if len(merged) >= MAX_IMAGES:
            report["full"] += 1
            continue
        merged.append(dict(image))
        marks.add(mark)
        report["added"] += 1
    return merged, report


def report_text(report):
    """'2 added, 1 replaced, 1 already there': what merge_images() did."""
    parts = []
    if report.get("added"):
        parts.append(f"{report['added']} added")
    if report.get("replaced"):
        parts.append(f"{report['replaced']} replaced")
    if report.get("skipped"):
        parts.append(f"{report['skipped']} already there")
    if report.get("full"):
        parts.append(f"{report['full']} left out (the note has {MAX_IMAGES})")
    return ", ".join(parts) or "nothing to copy"


def clip_payload(images):
    """The clipboard's copy of pictures (with their captions and dates): UTF-8 JSON bytes."""
    return json.dumps({"spnav_note_images": clean_images(images)}).encode("utf-8")


def images_from_clip(payload):
    """The pictures in a clipboard copy made by clip_payload() ([] when it is not one)."""
    try:
        data = json.loads(bytes(payload).decode("utf-8"))
    except (ValueError, TypeError, UnicodeDecodeError):
        return []
    return clean_images(data.get("spnav_note_images")) if isinstance(data, dict) else []


NOT_PROFILES = ("last_config.json", "auto_profiles.json", "ui_preferences.json")


def profiles_for_copy(config_dir, current="", exe=""):
    """[(path, name, same game)] of the profile files in `config_dir` but `current`, for Copy to Profiles.

    The profiles with the same target program as `exe` come first, then the
    others, each group by name.
    """
    import ntpath
    import os

    def same(a, b):
        return bool(a and b) and ntpath.basename(a).lower() == ntpath.basename(b).lower()

    found = []
    try:
        names = sorted(os.listdir(config_dir), key=str.casefold)
    except OSError:
        return []
    mine = os.path.normcase(os.path.abspath(current)) if current else ""
    for name in names:
        path = os.path.join(config_dir, name)
        if not name.lower().endswith(".json") or name.lower() in NOT_PROFILES or not os.path.isfile(path):
            continue
        if mine and os.path.normcase(os.path.abspath(path)) == mine:
            continue
        try:
            with open(path, encoding="utf-8") as stream:
                cfg = json.load(stream)
        except (OSError, ValueError):
            continue
        if not isinstance(cfg, dict) or not isinstance(cfg.get("axes"), dict):
            continue
        found.append((path, os.path.splitext(name)[0], same(cfg.get("target_exe") or "", exe)))
    return sorted(found, key=lambda item: (not item[2], item[1].casefold()))
