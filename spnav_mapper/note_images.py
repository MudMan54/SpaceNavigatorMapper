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

v108.191: the game's settings are captured as a set of pictures, in order:
the camera's prompt takes page 1, then Button 1 each next page (scrolled
down, or the next tab). Each carries "set" (an id shared by its pages) and
"page" (1, 2, ...). The note shows them as
"Movement tab · page 2 of 3"; copying and replacing treat a set as one.
"""

import base64
import binascii
import hashlib
import json
import re
import secrets
from datetime import datetime

MAX_IMAGES = 64  # per note: more are not added
MAX_PAGES = 40  # pages in one set: a walk through a game's settings, tab after tab
SET_ID = re.compile(r"^[0-9a-f]{4,32}$")
MAX_IMAGE_BYTES = 16 * 1024 * 1024  # one picture, decoded; a 4K PNG of a settings menu is 2-5 MB
CAPTION_MAX = 120  # a caption as kept (v108.200; 80 before)
CAPTION_TYPED = 120  # a caption as typed, at most (Don: 40 in v108.197, 120 from v108.200)
HALF_PREFERENCE = "note_images_half"  # v108.196: ui_preferences.json: True to save new pictures at half size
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


def new_set_id():
    """A new id for the pages of one series (v108.191)."""
    return secrets.token_hex(4)


def new_image(data, caption="", width=0, height=0, taken=None, set_id="", page=0):
    """A note picture from the bytes of a PNG or JPEG, or None when they are neither (or too large).

    `set_id` and `page` (v108.191): the picture is page `page` of a set.
    """
    data = bytes(data or b"")
    kind = image_format(data)
    if not kind or len(data) > MAX_IMAGE_BYTES:
        return None
    image = {
        "format": kind,
        "data": base64.b64encode(data).decode("ascii"),
        "caption": clean_caption(caption),
        "taken": taken if isinstance(taken, str) and taken.strip() else taken_now(),
        "width": max(0, int(width or 0)),
        "height": max(0, int(height or 0)),
    }
    if set_id and SET_ID.match(str(set_id)) and int(page or 0) >= 1:
        image["set"], image["page"] = str(set_id), int(page)
    return image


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
    image = {
        "format": kind,
        "data": data,
        "caption": clean_caption(entry.get("caption")),
        "taken": taken.strip()[:32] if isinstance(taken, str) else "",
        "width": number("width"),
        "height": number("height"),
    }
    set_id, page = entry.get("set"), number("page")
    if isinstance(set_id, str) and SET_ID.match(set_id) and 1 <= page <= 99:
        image["set"], image["page"] = set_id, page
    return image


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


def set_pages(images, image):
    """The pictures of `images` in `image`'s set, by page ([image] when it is in none)."""
    set_id = image.get("set")
    if not set_id:
        return [image]
    return sorted((i for i in images if i.get("set") == set_id), key=lambda i: i.get("page", 0))


def tidy_sets(images, renumber=True):
    """The note's sets put right (v108.200), in place; returns `images`.

    Each set's pages are next to each other, where its first page is, in the
    order of their page numbers, numbered 1, 2, 3… again; a set left with
    one picture (its other pages removed or taken out) is a picture on its
    own again. With `renumber` False the pages are only put together.
    """
    groups, by_set = [], {}
    for image in images:
        set_id = image.get("set")
        if set_id and set_id in by_set:
            by_set[set_id].append(image)
            continue
        group = [image]
        groups.append(group)
        if set_id:
            by_set[set_id] = group
    tidy = []
    for group in groups:
        if group[0].get("set"):
            group.sort(key=lambda i: int(i.get("page") or 0))  # stable: list order for equal pages
            if not renumber:
                pass
            elif len(group) == 1:
                group[0].pop("set", None)
                group[0].pop("page", None)
            else:
                for number, image in enumerate(group, 1):
                    image["page"] = number
        tidy.extend(group)
    images[:] = tidy
    return images


def set_ids(images):
    """The note's sets, in order: [(set id, its pages)] (v108.200)."""
    out, seen = [], set()
    for image in images:
        set_id = image.get("set")
        if set_id and set_id not in seen:
            seen.add(set_id)
            out.append((set_id, set_pages(images, image)))
    return out


def next_page(images, set_id):
    """The page number after the last of the set `set_id` (1 for a set with no pages here)."""
    return 1 + max([int(i.get("page") or 0) for i in images if i.get("set") == set_id] or [0])


def page_text(image, images=None):
    """'page 2 of 3' for a page of a set ("page 2" without the note's pictures), else ""."""
    if not image.get("set"):
        return ""
    if images is None:
        return f"page {image.get('page', 1)}"
    pages = set_pages(images, image)
    number = next((n for n, i in enumerate(pages, 1) if i is image), image.get("page", 1))
    return f"page {number} of {len(pages)}"


def image_label(image, images=None):
    """'2026-11-23 18:30 — Movement tab — page 2 of 3': when it was taken, its caption, its page."""
    parts = [p for p in (image.get("taken") or "", image.get("caption") or "", page_text(image, images)) if p]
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


def half_size(width, height):
    """(width, height) at half size (v108.196: "Save the image at half size"), at least 1 × 1."""
    return max(1, int(width) // 2), max(1, int(height) // 2)


def same_caption(a, b):
    """True when two captions are the same apart from letter case (both not empty)."""
    a, b = clean_caption(a).casefold(), clean_caption(b).casefold()
    return bool(a) and a == b


def merge_images(existing, incoming, replace_same_caption=False):
    """(pictures, report): `incoming` added to `existing`.

    A picture that is already there (the same contents) is skipped, so copying
    twice does not double up. With `replace_same_caption`, the pictures with a
    caption that pictures already there have take their place (after a game
    update: the new screenshots of the Movement tab replace the old ones, a
    set of pages replacing the whole old set). The report counts what was
    added, replaced, skipped as already there and left out because the note
    had MAX_IMAGES.
    """
    kept = [dict(i) for i in clean_images(existing)]
    incoming = clean_images(incoming)
    report = {"added": 0, "replaced": 0, "skipped": 0, "full": 0}

    def key(image):
        return clean_caption(image.get("caption")).casefold()

    replacing = {}  # caption -> the indexes of the pictures it replaces
    if replace_same_caption:
        for caption in {key(i) for i in incoming if key(i)}:
            old = [n for n, image in enumerate(kept) if key(image) == caption]
            new = [image_mark(i) for i in incoming if key(i) == caption]
            if old and [image_mark(kept[n]) for n in old] != new:
                replacing[caption] = old
    gone = {n for indexes in replacing.values() for n in indexes}
    slots = {caption: [] for caption in replacing}
    merged = []
    for n, image in enumerate(kept):
        for caption, indexes in replacing.items():
            if n == indexes[0]:
                merged.append(slots[caption])  # the new pictures go where the old ones began
        if n not in gone:
            merged.append(image)
    marks = {image_mark(i) for n, i in enumerate(kept) if n not in gone}
    count = len(kept) - len(gone)
    for image in incoming:
        mark = image_mark(image)
        if mark in marks:
            report["skipped"] += 1
            continue
        if count >= MAX_IMAGES:
            report["full"] += 1
            continue
        caption = key(image)
        if caption in slots:
            slots[caption].append(dict(image))
            report["replaced"] += 1
        else:
            merged.append(dict(image))
            report["added"] += 1
        marks.add(mark)
        count += 1
    flat = []
    for item in merged:
        flat.extend(item if isinstance(item, list) else [item])
    return flat, report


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


# --- v108.197: Image Capture's cut, and a caption's ticker (no Qt) ------------------------


def desktop_part(width, height, rects, chosen, ratios=(1.0,)):
    """(x, y, w, h) of monitor `chosen` in a picture `width` × `height` of the whole desktop, else None.

    `rects` are the monitors' (x, y, w, h) on the desktop; a picture of the
    whole desktop (Print Screen) is as large as all of them together (times
    a ratio of device pixels). A smaller picture (a window, a region) is not
    one: None, it is kept as it is. One monitor alone: None too.
    """
    if not rects or chosen is None or len(rects) < 2:
        return None
    left = min(r[0] for r in rects)
    top = min(r[1] for r in rects)
    right = max(r[0] + r[2] for r in rects)
    bottom = max(r[1] + r[3] for r in rects)
    for ratio in ratios:
        if abs(width - (right - left) * ratio) <= 1 and abs(height - (bottom - top) * ratio) <= 1:
            x, y, w, h = chosen
            return (
                round((x - left) * ratio),
                round((y - top) * ratio),
                round(w * ratio),
                round(h * ratio),
            )
    return None


TICK_MS = 30  # a caption too long for its box moves one step this often
STEP_PX = 1  # this many pixels a step
PAUSE_MS = 1500  # at its start, the caption waits this long


class Ticker:
    """Where a scrolling text is: its offset, and the pause at its start (no Qt; one per box)."""

    def __init__(self):
        """At its start, about to wait."""
        self.offset, self.pause = 0, PAUSE_MS

    def reset(self):
        """Back at the start (the text changed, or it stopped scrolling)."""
        self.offset, self.pause = 0, PAUSE_MS

    def step(self, cycle):
        """One tick, for a text whose width and gap together are `cycle` pixels. Returns the offset."""
        if self.pause > 0:
            self.pause -= TICK_MS
            return self.offset
        self.offset += STEP_PX
        if cycle > 0 and self.offset >= cycle:
            self.reset()
        return self.offset
