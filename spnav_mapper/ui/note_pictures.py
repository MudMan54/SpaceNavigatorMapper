"""The note's screenshots in the Mapper window (v108.190): thumbnails, clipboard, Copy to Profiles.

The Profile Note window shows the note's pictures as a row of thumbnails
under its text, each with the time it was taken and a caption that can be
typed. Ctrl+V pastes a picture (a Win+Shift+S screenshot, a copied picture,
or a picture copied from another profile's note, with its caption); Add
Image… takes PNG and JPEG files. A double-click opens a picture in the
Mapper's own viewer (image_viewer.py). Copy to Profiles… writes the chosen
pictures into other profiles' notes at once, so profiles for the same game
do not each need their own screenshots.
"""

import os
import tempfile

from PyQt5.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QMimeData, QObject, Qt, QTimer
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..note_images import (
    CAPTION_TYPED,
    CLIP_MIME,
    HALF_PREFERENCE,
    MAX_PAGES,
    clean_caption,
    clip_payload,
    half_size,
    image_bytes,
    image_label,
    image_mark,
    image_size,
    images_from_clip,
    merge_images,
    new_image,
    new_set_id,
    next_page,
    page_text,
    profiles_for_copy,
    report_text,
    set_ids,
    set_pages,
    size_text,
    tidy_sets,
)
from ..paths import CONFIG_DIR
from .scaling import P, S

THUMB_W, THUMB_H = 240, 180  # v108.198: Don's size, in pixels at 2560 × 1440 and Display 100% (P())
HALF_TEXT = "Save the image at half size"  # v108.196: Don's wording
HALF_TIP = (
    "Unticked, a picture is saved at the screen's own resolution. Ticked, at half its width and height: "
    "a quarter of the pixels, about a quarter of the size in the profile file (a 4K screenshot of a "
    "settings menu is 2-5 MB at full size)."
)
CHECK_D = 26  # the selection's check mark on a thumbnail, round, in P() pixels (v108.195; v108.198)
SCROLL_AGAIN_MS = 120  # v108.201: the row scrolled to a new picture again, after Qt has laid it out
BLINK_MS = 500  # v108.202: the page of a set clicked blinks, its frame this long yellow, then green
BLINK_COLOUR = "#facc15"


def ask_remove_which(strip, clicked, count):
    """Remove with a set selected and one of its pages clicked (v108.201): "this" (the picture
    clicked), "all" (all `count` selected), or "" (Cancel, Esc or the box's ×)."""
    from .profile_note_dialog import use_dropdown_font

    image = strip.images[clicked]
    box = QMessageBox(strip.dialog)
    box.setIcon(QMessageBox.Question)
    box.setWindowTitle("Remove Screenshots")
    box.setText(f"Remove the image you clicked ({page_text(image, strip.images)}), or all {count} selected?")
    box.setInformativeText(
        "Selecting one page of a set selects the whole set. Save Note writes the note without them."
    )
    this = box.addButton("This Image", QMessageBox.DestructiveRole)  # v108.202: Don's wording
    every = box.addButton(f"All {count} Selected", QMessageBox.DestructiveRole)
    cancel = box.addButton("Cancel", QMessageBox.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    use_dropdown_font(box, strip.dialog.win)
    box.exec_()
    clicked_button = box.clickedButton()
    strip._remove_box = {
        "text": box.text(),
        "buttons": [this.text(), every.text(), cancel.text()],
        "font": round(box.font().pointSizeF(), 2),
    }
    return "this" if clicked_button is this else "all" if clicked_button is every else ""


def FRAME():
    """(the room for a tile's frame, its thin line) (v108.200): a selected set has a double frame
    that fills the room; any other tile a thin line inside it, so nothing moves."""
    room = max(5, P(6))
    return room, min(room, max(1, S(2)))


def tile_sheet(selected, in_set, blink=False):
    """A tile's frame (v108.200): thin and gray; thin and green when selected; a double green
    frame when it is a page of a selected set (selecting one page selects the whole set); v108.202:
    `blink`, the page clicked in its yellow turn."""
    room, thin = FRAME()
    if selected and in_set:
        colour = BLINK_COLOUR if blink else "#16a34a"
        return f"QFrame#NoteThumb {{ border:{room}px double {colour}; border-radius:{S(6)}px; margin:0px; }}"
    colour = "#16a34a" if selected else "#334155"
    return (
        f"QFrame#NoteThumb {{ border:{thin}px solid {colour}; border-radius:{S(6)}px; "
        f"margin:{room - thin}px; }}"
    )


class WheelScroll(QObject):
    """The mouse wheel over the thumbnails scrolls them sideways (v108.200)."""

    def __init__(self, strip):
        """The filter for the strip `strip`'s row of thumbnails."""
        super().__init__(strip)
        self.strip = strip

    def eventFilter(self, obj, event):
        """A wheel turn over the row: the row scrolls; anything else goes on as before."""
        try:
            if event.type() != QEvent.Wheel:
                return False
            delta = event.angleDelta()
            amount = delta.y() or delta.x()
        except (AttributeError, RuntimeError):
            return False
        self.strip.wheel_scroll(amount)
        return True


def check_sheet():
    """The check mark's look: faint until ticked, then white on green (v108.195)."""
    radius = P(CHECK_D) // 2
    return (
        f"QPushButton#ThumbCheck {{ background-color:rgba(15,23,42,0.70); color:rgba(255,255,255,0.45); "
        f"border:{S(2)}px solid rgba(255,255,255,0.80); border-radius:{radius}px; padding:0px; "
        "font-weight:700; } "
        "QPushButton#ThumbCheck:hover { color:rgba(255,255,255,0.85); } "
        "QPushButton#ThumbCheck:checked { background-color:#16a34a; color:#ffffff; border-color:#ffffff; } "
        "QPushButton#ThumbCheck:pressed { background-color:#15803d; color:#ffffff; }"
    )


_PIXMAPS = {}  # mark -> QPixmap: the last pictures decoded (a 4K one is about 33 MB in memory)
_PIXMAPS_KEEP = 4
_THUMBS = {}  # (mark, width, height) -> QPixmap: thumbnails, small
_THUMBS_KEEP = 96


def _keep(cache, key, value, most):
    """Keep `value` in `cache`, dropping the oldest beyond `most`."""
    cache.pop(key, None)
    while len(cache) >= most:
        cache.pop(next(iter(cache)))
    cache[key] = value
    return value


def pixmap_of(image):
    """The picture as a QPixmap (the last few are kept decoded); a null QPixmap when it cannot be decoded."""
    mark = image_mark(image)
    pixmap = _PIXMAPS.get(mark)
    if pixmap is None:
        pixmap = QPixmap()
        pixmap.loadFromData(image_bytes(image))
    return _keep(_PIXMAPS, mark, pixmap, _PIXMAPS_KEEP)


def ROW_GAP():
    """The gap between the Profile Note window's lines, the same everywhere (v108.198)."""
    return P(10)


def thumbnail_of(image, width, height):
    """The picture scaled to fit `width` x `height` (kept), or a null QPixmap."""
    key = (image_mark(image), int(width), int(height))
    thumb = _THUMBS.get(key)
    if thumb is None:
        full = pixmap_of(image)
        thumb = (
            full if full.isNull() else full.scaled(width, height, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )
    return _keep(_THUMBS, key, thumb, _THUMBS_KEEP)


def half_wanted():
    """True when new pictures are saved at half size (v108.196, a preference; off: full size)."""
    from ..display_preferences import read_preferences

    return bool(read_preferences().get(HALF_PREFERENCE, False))


def set_half_wanted(on):
    """Remember "Save the image at half size"."""
    from ..display_preferences import update_preference

    try:
        update_preference(HALF_PREFERENCE, bool(on))
    except OSError:
        pass


def at_half_size(image):
    """A QImage at half its width and height."""
    width, height = half_size(image.width(), image.height())
    return image.scaled(width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def png_bytes(image):
    """The PNG bytes of a QImage (b"" when it cannot be written)."""
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    ok = image.save(buffer, "PNG")
    buffer.close()
    return bytes(data.data()) if ok else b""


def image_from_qimage(image, caption="", half=None):
    """A note picture from a QImage (a screenshot or a pasted picture), or None when it is empty.

    v108.196: at the screen's own resolution, or at half size with `half`
    (None: as "Save the image at half size" is set).
    """
    if image is None or image.isNull():
        return None
    if half is None:
        half = half_wanted()
    if half:
        image = at_half_size(image)
    return new_image(png_bytes(image), caption, image.width(), image.height())


def image_from_file(path, half=None):
    """A note picture from a PNG or JPEG file (kept as it is, unless saved at half size), or None."""
    try:
        with open(path, "rb") as stream:
            data = stream.read()
    except OSError:
        return None
    qimage = QImage()
    if not qimage.loadFromData(data) or qimage.isNull():
        return None
    caption = os.path.splitext(os.path.basename(path))[0]
    if half is None:
        half = half_wanted()
    if half:
        return image_from_qimage(qimage, caption, True)
    return new_image(data, caption, qimage.width(), qimage.height())


def images_from_mime(mime, clipboard=None):
    """The pictures a clipboard or drop holds: a note's copy (with captions), a picture, or image files."""
    if mime is None:
        return []
    if mime.hasFormat(CLIP_MIME):
        found = images_from_clip(bytes(mime.data(CLIP_MIME).data()))
        if found:
            return found
    if mime.hasImage():
        image = mime.imageData()
        if isinstance(image, QPixmap) and not isinstance(image, QImage):
            image = image.toImage()
        if not isinstance(image, QImage) and clipboard is not None:
            image = clipboard.image()
        found = image_from_qimage(image) if isinstance(image, QImage) else None
        if found:
            return [found]
    out = []
    if mime.hasUrls():
        for url in mime.urls():
            path = url.toLocalFile()
            if path and os.path.splitext(path)[1].lower() in (".png", ".jpg", ".jpeg"):
                image = image_from_file(path)
                if image:
                    out.append(image)
    return out


def clipboard_images():
    """The pictures on the clipboard ([] when it holds none)."""
    clipboard = QApplication.clipboard()
    return images_from_mime(clipboard.mimeData(), clipboard)


def copy_to_clipboard(images):
    """Put pictures on the clipboard: for another note (with captions), and the first as a picture."""
    if not images:
        return False
    mime = QMimeData()
    mime.setData(CLIP_MIME, QByteArray(clip_payload(images)))
    first = QImage()
    if first.loadFromData(image_bytes(images[0])):
        mime.setImageData(first)
    QApplication.clipboard().setMimeData(mime)
    return True


def open_in_windows(image, owner=None):
    """Open the picture in Windows' own viewer (Photos, or the program set for PNG/JPEG files).

    v108.198: with `owner` (the Profile Note window), the file is watched
    while that window is open: saved after an edit there (Photos' Edit,
    then Save), the picture in the note becomes the edited one, its
    thumbnail and any viewer showing it too; Save Note writes it.
    """
    folder = os.path.join(tempfile.gettempdir(), "SpaceNavigatorMapper")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(
        folder, f"note_{image_mark(image)}.{'jpg' if image.get('format') == 'jpg' else 'png'}"
    )
    with open(path, "wb") as stream:  # always the picture as it is now (an older edit may be there)
        stream.write(image_bytes(image))
    if owner is not None:
        watch_edits(owner, path, image)
    os.startfile(path)  # noqa: S606  (Windows only, as the Mapper)
    return path


# --- v108.198: a picture edited in Windows' viewer comes back into the note ----------------
EDIT_CHECK_MS = 1000  # how often the files opened in Windows are looked at


def _stamp(path):
    """(modified time, size) of a file, or None when it is not there."""
    try:
        info = os.stat(path)
        return info.st_mtime_ns, info.st_size
    except OSError:
        return None


def watch_edits(owner, path, image):
    """Watch `path`, opened in Windows for the picture `image` of the Profile Note window `owner`."""
    watched = getattr(owner, "_edit_watch", None)
    if watched is None:
        watched = owner._edit_watch = {}
        timer = owner._edit_timer = QTimer(owner)
        timer.setInterval(EDIT_CHECK_MS)
        timer.timeout.connect(lambda: check_edits(owner))
        timer.start()
    watched[path] = {"image": image, "stamp": _stamp(path)}
    return watched


def check_edits(owner):
    """Look at the files opened in Windows: an edited one replaces its picture. The pictures updated."""
    updated = []
    for path, entry in list(getattr(owner, "_edit_watch", {}).items()):
        stamp = _stamp(path)
        if stamp is None or stamp == entry["stamp"]:
            continue
        entry["stamp"] = stamp
        try:
            with open(path, "rb") as stream:
                data = stream.read()
        except OSError:
            continue
        if picture_edited(owner, entry["image"], data, path):
            updated.append(entry["image"])
    return updated


def picture_edited(owner, image, data, path=""):
    """The picture `image` (in the window's list) becomes `data`, edited in Windows. True when it did."""
    qimage = QImage()
    if not data or not qimage.loadFromData(data) or qimage.isNull():
        return False  # still being written, or not a picture: the next look tries again
    if data == image_bytes(image):
        return False
    import base64

    image["format"] = "jpg" if path.lower().endswith((".jpg", ".jpeg")) or data[:2] == b"\xff\xd8" else "png"
    image["data"] = base64.b64encode(data).decode("ascii")
    image["width"], image["height"] = qimage.width(), qimage.height()
    strip = getattr(owner, "pictures", None)
    if strip is not None:
        try:
            strip.refresh()
            strip.changed()
            strip.say("✔ The picture edited in Windows' viewer is in the note now: Save Note writes it.")
        except RuntimeError:
            pass
    for viewer in getattr(getattr(owner, "win", None), "_note_viewers", []) or []:
        try:
            if viewer.images and viewer.images[viewer.index] is image:
                viewer.show_image(viewer.index)
        except (AttributeError, RuntimeError, IndexError):
            pass
    return True


# --- The note's pictures, kept and written -----------------------------------


def add_note_images(win, images, what="Screenshot added to the note", group=False):
    """Add pictures to the loaded profile's note and write it into the profile file at once.

    Returns (merge report, status message). With no profile file loaded the
    pictures are kept with the settings, like any other change. `group`
    (v108.200): a page added to a set is put with its set's other pages.
    """
    from .profile_note_dialog import write_loaded_note

    merged, report = merge_images(win.profile_note_images, images)
    if not (report["added"] or report["replaced"]):
        return report, f"Screenshot not added: {report_text(report)}"
    if group:
        tidy_sets(merged, renumber=False)
    win.profile_note_images = merged
    return report, write_loaded_note(win, what)


# --- Thumbnails ---------------------------------------------------------------


class NoteThumb(QFrame):
    """One picture of the note: its thumbnail with its check mark, when it was taken, and its caption."""

    def __init__(self, strip, image, index):
        """Build the tile for `image`, the `index`th picture of `strip`'s dialog."""
        super().__init__()
        self.strip, self.image, self.index = strip, image, index
        self.setObjectName("NoteThumb")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(S(6), S(6), S(6), S(6))
        layout.setSpacing(S(4))
        width, height = strip.thumb_size()  # v108.198: 240 × 180, wider when its date needs it
        self.picture = QLabel()
        self.picture.setFixedSize(width, height)
        self.picture.setAlignment(Qt.AlignCenter)
        thumb = thumbnail_of(image, width, height)
        if not thumb.isNull():
            self.picture.setPixmap(thumb)
        else:
            self.picture.setText("(cannot be shown)")
        self.picture.setToolTip(
            f"{image_label(image, strip.images)}\n{image.get('width', 0)} × {image.get('height', 0)}, "
            f"{size_text(image_size(image))}\nClick: select it. Double-click: open it. Right-click: more."
        )
        self.picture.setCursor(Qt.PointingHandCursor)
        layout.addWidget(self.picture)
        # v108.197: the caption in a box as wide as the picture, scrolling when it is longer; a
        # double-click on it opens a small window to type it. Then when it was taken, and its page.
        from .ticker import TickerBox

        self.caption = TickerBox(
            image.get("caption") or "",
            placeholder="Double-click: caption",
            on_double_click=lambda: strip.edit_caption(self.index),
        )
        self.caption.setFixedWidth(width)
        self.caption.setToolTip(f"The caption. Double-click to type it (at most {CAPTION_TYPED} characters).")
        layout.addWidget(self.caption)
        page = page_text(image, strip.images)  # v108.191: "page 2 of 3" in a set
        self.taken = QLabel(" · ".join(p for p in (image.get("taken") or "", page) if p))
        layout.addWidget(self.taken)
        # v108.195: the selection is a check mark on the picture (a click on the picture ticks it
        # too), and a selected tile has a green frame.
        self.select = QPushButton("✔", self.picture)
        self.select.setObjectName("ThumbCheck")
        self.select.setCheckable(True)
        self.select.setFixedSize(P(CHECK_D), P(CHECK_D))
        self.select.move(width - P(CHECK_D) - S(4), S(4))
        self.select.setCursor(Qt.PointingHandCursor)
        self.select.setToolTip(
            "Select: tick pictures for View, Compare, Copy, Copy to Profiles… and Remove "
            "(a click on the picture ticks it too)."
        )
        self.select.toggled.connect(self._selected)
        self.picture.mousePressEvent = self._picture_pressed
        self.picture.mouseDoubleClickEvent = self._picture_double_clicked
        self._show_selected(False)
        self.setFixedWidth(width + S(12) + 2 * FRAME()[0])  # v108.195: and its frame (v108.200)
        self.contextMenuEvent = self._menu

    def _picture_pressed(self, event=None):
        """A click on the picture ticks (or unticks) it (v108.195); a right-click opens its menu."""
        try:
            if event is not None and event.button() != Qt.LeftButton:
                return
        except AttributeError:
            pass
        self.select.toggle()

    def _picture_double_clicked(self, event=None):
        """A double-click opens the picture; its first click's tick is taken back."""
        self.select.toggle()
        self.strip.view(self.index)

    def _selected(self, on):
        """Ticked or unticked: the green frame, and its set's other pages with it."""
        self._show_selected(on)
        self.strip.select_set(self.index, on)
        # v108.201: the page Remove can take alone; v108.202: it blinks while its set is selected.
        self.strip.clicked = self.index if on else None

    def _show_selected(self, on):
        """A selected tile has a green frame, a page of a set a double one (v108.200); the same room
        unselected, so nothing moves."""
        self.selected_look = bool(on)
        self.setStyleSheet(tile_sheet(bool(on), bool(self.image.get("set"))))
        self.select.setStyleSheet(check_sheet())

    def _remove_entries(self):
        """Remove: this picture; for a page of a set, this page or the whole set."""
        strip = self.strip
        members = strip.members(self.index)
        if len(members) > 1:
            return (
                ("Remove this page", lambda: strip.remove([self.index])),
                (f"Remove the set ({len(members)} pages)", lambda: strip.remove(members)),
            )
        return (("Remove", lambda: strip.remove([self.index])),)

    def _set_entries(self):
        """v108.200: adding to a set, its pages' order, taking a page out, joining pictures into one."""
        strip, index = self.strip, self.index
        members = strip.members(index)
        entries = []
        if len(members) > 1:
            first, last = members.index(index) == 0, members.index(index) == len(members) - 1
            entries += [
                ("Add Image to this Set…", lambda: strip.add_files(into=index), True),
                ("Paste into this Set", lambda: strip.paste(into=index), True),
                ("Move Page Left", lambda: strip.move_page(index, -1), not first),
                ("Move Page Right", lambda: strip.move_page(index, 1), not last),
                ("Take out of this Set", lambda: strip.take_out_of_set(index), True),
            ]
        else:
            entries += [
                ("Add Image to a Set with this…", lambda: strip.add_files(into=index), True),
                ("Paste into a Set with this", lambda: strip.paste(into=index), True),
            ]
            for number, (set_id, pages) in enumerate(set_ids(strip.images), 1):
                entries.append(
                    (
                        f"Put into Set {number} ({len(pages)} pages)",
                        lambda sid=set_id: strip.put_into_set(index, sid),
                        len(pages) < MAX_PAGES,
                    )
                )
        if strip.can_join():
            entries.append(("Join the Selected into One Set", strip.join_selected, True))
        return entries

    def _menu(self, event=None):
        """Right-click: what can be done with this picture."""
        strip = self.strip
        menu = QMenu(self)
        from .profile_note_dialog import note_font

        menu.setFont(note_font(strip.dialog.win))  # v108.192: the drop-downs' font
        groups = (
            (
                ("Open", lambda: strip.view(self.index), True),
                ("Caption…", lambda: strip.edit_caption(self.index), True),
                ("Compare with…", lambda: strip.compare(first=self.index), True),
                ("Open in Windows", lambda: open_in_windows(self.image, strip.dialog), True),
                ("Copy  (Ctrl+C)", lambda: copy_to_clipboard([self.image]), True),
                ("Copy to Profiles…", lambda: strip.copy_to_profiles([self.image]), True),
                ("Save as File…", lambda: strip.save_file(self.image), True),
            ),
            tuple(self._set_entries()),
            tuple(entry + (True,) for entry in self._remove_entries()),
        )
        for number, group in enumerate(groups):
            if number:
                menu.addSeparator()
            for label, action, enabled in group:
                item = menu.addAction(label)
                item.setEnabled(bool(enabled))
                item.triggered.connect(lambda _checked=False, act=action: act())
        try:
            position = event.globalPos()
        except AttributeError:
            from PyQt5.QtGui import QCursor

            position = QCursor.pos()
        menu.exec_(position)
        strip._last_menu = menu


class NoteThumbStrip(QWidget):
    """The note's pictures under its text: thumbnails in a row, and what can be done with them."""

    def __init__(self, dialog, images):
        """Build the strip for the note dialog `dialog`, showing (and changing) the list `images`."""
        super().__init__(dialog)
        self.dialog, self.images = dialog, images
        self.tiles = []
        self._clicked, self._blink_timer, self._blink_tile, self._blink_on = None, None, None, False
        self._last_menu = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(ROW_GAP())  # v108.198: the window's even spacing
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFixedHeight(P(THUMB_H) + S(130))  # until fit_height(), in the window's font
        self.row_widget = QWidget()
        self.row = QHBoxLayout(self.row_widget)
        self.row.setContentsMargins(S(4), S(4), S(4), S(4))
        self.row.setSpacing(S(8))
        self.scroll.setWidget(self.row_widget)
        self._wheel = WheelScroll(self)  # v108.200: the mouse wheel scrolls the thumbnails
        self.scroll.viewport().installEventFilter(self._wheel)
        layout.addWidget(self.scroll)
        self.empty = QLabel(
            "No pictures yet. Image Capture… saves the game's settings as you take them with Print Screen; "
            "Paste (Ctrl+V) adds a copied picture."
        )
        self.empty.setWordWrap(True)
        layout.addWidget(self.empty)
        buttons = self.button_row = QHBoxLayout()
        buttons.setSpacing(S(6))
        self.capture_btn = QPushButton("Image Capture…")  # v108.197
        self.capture_btn.setObjectName("RedButton")  # v108.200: red, white letters
        self.capture_btn.setToolTip(
            "Save the game's settings as pictures: ALT+TAB to the game, then each Print Screen is saved "
            "into the note, the pictures of one capture as one set of pages. End Capture when done."
        )
        self.capture_btn.clicked.connect(lambda: self.dialog.start_capture())
        self.add_btn = QPushButton("Add Image…")
        self.add_btn.setToolTip("Add PNG or JPEG files to the note.")
        self.add_btn.clicked.connect(self.add_files)
        self.paste_btn = QPushButton("Paste")
        self.paste_btn.setToolTip(
            "Paste the picture on the clipboard (also Ctrl+V): a Win+Shift+S screenshot, a copied picture, "
            "or pictures copied from another profile's note, with their captions."
        )
        self.paste_btn.clicked.connect(self.paste)
        self.view_btn = QPushButton("View")
        self.view_btn.setToolTip("Open the selected picture (else the first) in the viewer.")
        self.view_btn.clicked.connect(lambda: self.view(self._first_selected()))
        self.compare_btn = QPushButton("Compare")
        self.compare_btn.setToolTip("Show two selected pictures side by side, their zoom linked.")
        self.compare_btn.clicked.connect(lambda: self.compare())
        self.copy_btn = QPushButton("Copy")
        self.copy_btn.setToolTip(
            "Copy the selected pictures (else all) to the clipboard (also Ctrl+C); "
            "Ctrl+V in another profile's note pastes them, with their captions."
        )
        self.copy_btn.clicked.connect(lambda: copy_to_clipboard(self.chosen()))
        self.copy_to_btn = QPushButton("Copy to Profiles…")
        self.copy_to_btn.setToolTip(
            "Write the selected pictures (else all) into other profiles' notes at once: "
            "profiles for the same game need not each have their own screenshots."
        )
        self.copy_to_btn.clicked.connect(lambda: self.copy_to_profiles())
        self.select_btn = QPushButton("Select All")  # v108.197: Select All / Select None
        self.select_btn.setToolTip("Select every picture; once all are selected, Select None unticks them.")
        self.select_btn.clicked.connect(self.select_all_or_none)
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.setToolTip("Remove the selected pictures from the note (Save Note writes it).")
        self.remove_btn.clicked.connect(lambda: self.remove_selected())  # v108.201: a page alone, or its set
        for button in (
            self.capture_btn,
            self.add_btn,
            self.paste_btn,
            self.view_btn,
            self.compare_btn,
            self.copy_btn,
            self.copy_to_btn,
            self.select_btn,
            self.remove_btn,
        ):
            if buttons.count():
                buttons.addStretch(1)  # v108.195: the same room between each, across the width
            if button is not self.capture_btn:
                button.setObjectName("StripButton")  # v108.200: the Auto Load selector's colours
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.message = QLabel("")
        self.message.setWordWrap(True)
        self.message.setVisible(False)  # v108.198: shown with a message only, so the gaps stay even
        layout.addWidget(self.message)
        self.refresh()

    # --- showing ---
    def refresh(self):
        """Show the pictures again (after one was added or removed); the selected stay selected (v108.200)."""
        chosen = {id(tile.image) for tile in self.tiles if tile.select.isChecked()}
        self.clicked = None  # v108.201: the tiles are new: no picture clicked among them yet
        for tile in self.tiles:
            self.row.removeWidget(tile)
            tile.setParent(None)
            tile.deleteLater()
        self.tiles = []
        while self.row.count():
            self.row.takeAt(0)
        for index, image in enumerate(self.images):
            tile = NoteThumb(self, image, index)
            if id(image) in chosen:
                tile.select.blockSignals(True)
                tile.select.setChecked(True)
                tile.select.blockSignals(False)
                tile._show_selected(True)
            self.tiles.append(tile)
            self.row.addWidget(tile)
        self.row.addStretch(1)
        has = bool(self.images)
        self.scroll.setVisible(has)
        self.empty.setVisible(not has)
        font = getattr(self.dialog, "note_font", None)
        if font is not None:
            for widget in [self] + self.findChildren(QWidget):
                widget.setFont(font)
            self.fit_height()  # v108.195: all of each tile shows
        self.selection_changed()

    def summary(self):
        """'3 pictures (4.2 MB)', for the window's bottom line ("" when there are none)."""
        if not self.images:
            return ""
        count = len(self.images)
        return f"{count} picture{'s' if count != 1 else ''} ({size_text(sum(image_size(i) for i in self.images))})"

    def thumb_size(self):
        """(width, height) of a thumbnail's picture (v108.198): 240 × 180 (P() pixels), wider when a
        picture's date, time and page need more room in the window's font. The same for every tile."""
        from PyQt5.QtGui import QFontMetrics

        font = getattr(self.dialog, "note_font", None) or self.font()
        metrics = QFontMetrics(font)
        widest = 0
        for image in self.images:
            text = " · ".join(p for p in (image.get("taken") or "", page_text(image, self.images)) if p)
            try:
                widest = max(widest, metrics.horizontalAdvance(text))
            except AttributeError:  # Qt before 5.11
                widest = max(widest, metrics.width(text))
        return max(P(THUMB_W), widest + S(8)), P(THUMB_H)

    def tile_height(self):
        """A tile's height in the window's font: its picture, its caption and when it was taken (v108.195)."""
        from PyQt5.QtGui import QFontMetrics

        font = getattr(self.dialog, "note_font", None) or self.font()
        line = QFontMetrics(font).height()
        caption = line + S(10)  # the caption box (ticker.TickerBox.sizeHint())
        height = 2 * S(6) + 2 * FRAME()[0] + P(THUMB_H) + 2 * S(4) + line + caption  # margins, frame
        for tile in self.tiles[:1]:
            try:
                tile.ensurePolished()
                height = max(height, tile.sizeHint().height())
            except AttributeError:
                pass
        return height

    def fit_height(self):
        """Make the row of pictures tall enough to show all of each tile, with the scroll bar under it."""
        try:
            bar = self.scroll.horizontalScrollBar().sizeHint().height()
        except AttributeError:
            bar = 0
        bar = max(bar, S(17))
        height = self.tile_height() + 2 * S(4) + bar + S(6)  # the row's margins, the bar, the frame
        self.scroll.setFixedHeight(height)
        return height

    def wheel_scroll(self, amount):
        """The mouse wheel (v108.200): a notch (120) scrolls the row one thumbnail; toward you, to the right."""
        bar = self.scroll.horizontalScrollBar()
        try:
            step = (self.tiles[0].maximumWidth() if self.tiles else P(THUMB_W)) + self.row.spacing()
            bar.setValue(bar.value() - round(int(amount) * step / 120))
            return bar.value()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

    def changed(self):
        """A picture or a caption changed: the window's bottom line (Save Note writes it)."""
        try:
            self.dialog.refresh_where()
        except AttributeError:
            pass

    def say(self, text):
        """A line under the buttons: what the last action did."""
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def selection_changed(self):
        """Enable the buttons that need pictures or a selection."""
        has, chosen = bool(self.images), len(self.selected())
        for button in (self.view_btn, self.copy_btn, self.copy_to_btn):
            button.setEnabled(has)
        self.compare_btn.setEnabled(len(self.images) >= 2)
        self.remove_btn.setEnabled(chosen > 0)
        self.select_btn.setEnabled(has)
        self.select_btn.setText("Select None" if has and chosen == len(self.images) else "Select All")

    def select_all_or_none(self):
        """Select All; when every picture is selected already, Select None (v108.197)."""
        on = len(self.selected()) < len(self.tiles)
        for tile in self.tiles:
            tile.select.blockSignals(True)
            tile.select.setChecked(on)
            tile.select.blockSignals(False)
            tile._show_selected(on)
        self.clicked = None  # v108.201: no one picture clicked: Remove takes all that are selected
        self.selection_changed()
        return on

    # --- choosing ---
    def members(self, index):
        """The indexes of the pictures in the set of the `index`th one (just it, outside a set)."""
        if not 0 <= index < len(self.images):
            return []
        pages = set_pages(self.images, self.images[index])
        return [n for n, image in enumerate(self.images) if any(image is p for p in pages)]

    def select_set(self, index, on):
        """Select (or unselect) a picture, and the other pages of its set with it (v108.191)."""
        for n in self.members(index):
            if n != index and n < len(self.tiles):
                box = self.tiles[n].select
                box.blockSignals(True)
                box.setChecked(bool(on))
                box.blockSignals(False)
                self.tiles[n]._show_selected(bool(on))
        self.selection_changed()

    def set_caption(self, index, text):
        """The caption of one picture (v108.197: each its own; Save Note writes it)."""
        if not 0 <= index < len(self.images):
            return ""
        caption = clean_caption(text)
        self.images[index]["caption"] = caption
        if index < len(self.tiles):
            self.tiles[index].caption.setText(caption)
        self.changed()
        return caption

    def edit_caption(self, index):
        """A double-click on a caption: a small window to type it. The caption, or None when cancelled."""
        if not 0 <= index < len(self.images):
            return None
        text = caption_prompt(self.dialog, self.dialog.win, self.images[index].get("caption") or "")
        if text is None:
            return None
        return self.set_caption(index, text)

    def selected(self):
        """The indexes of the selected pictures."""
        return [n for n, tile in enumerate(self.tiles) if tile.select.isChecked()]

    def _first_selected(self):
        """The first selected picture's index, else 0."""
        chosen = self.selected()
        return chosen[0] if chosen else 0

    def chosen(self):
        """The selected pictures, else all of them."""
        chosen = self.selected()
        return [self.images[n] for n in chosen] if chosen else list(self.images)

    # --- actions ---
    def add(self, images, what="Added"):
        """Add pictures to the note (Save Note writes them); says what was added."""
        merged, report = merge_images(self.images, images)
        self.images[:] = merged
        self.refresh()
        if images:
            self.scroll_to_mark(image_mark(list(images)[-1]))  # v108.201: the last one added in view
        self.say(f"{what}: {report_text(report)}. Save Note writes the note with them.")
        return report

    # --- v108.201: the row brought to a picture (the last saved, as the row fills) ---
    # --- v108.202: the page of a set clicked blinks (it is the one Remove's "This Image" takes) ---
    @property
    def clicked(self):
        """The index of the thumbnail the user ticked last (None: none, or Select All/None)."""
        return self._clicked

    @clicked.setter
    def clicked(self, index):
        """A thumbnail ticked (or None): its blink starts when it is a page of a set, else stops."""
        self._clicked = index
        self._update_blink()

    def _blinking_index(self):
        """The page that blinks: the one clicked, while it and its set are selected."""
        index = self._clicked
        if index is None or not 0 <= index < len(self.tiles):
            return None
        if len(self.members(index)) < 2 or not self.tiles[index].select.isChecked():
            return None
        return index

    def _update_blink(self):
        """Start the blink on the page clicked, or stop it (its frame as selected again)."""
        index = self._blinking_index()
        tile = self.tiles[index] if index is not None else None
        old = self._blink_tile
        if old is not None and old is not tile:
            try:
                old._show_selected(old.select.isChecked())
            except RuntimeError:  # its tile is gone
                pass
        self._blink_tile = tile
        if self._blink_timer is None:
            self._blink_timer = QTimer(self)
            self._blink_timer.setInterval(BLINK_MS)
            self._blink_timer.timeout.connect(self._blink)
        if tile is None:
            self._blink_timer.stop()
            self._blink_on = False
            return None
        self._blink_on = False
        self._blink()  # yellow at once
        self._blink_timer.start()
        return index

    def _blink(self):
        """One turn of the blink: yellow, then green, and so on."""
        tile = self._blink_tile
        if tile is None:
            return None
        self._blink_on = not self._blink_on
        try:
            tile.setStyleSheet(tile_sheet(True, True, blink=self._blink_on))
        except RuntimeError:
            self._blink_tile = None
        return self._blink_on

    def scroll_to(self, index):
        """Bring the `index`th thumbnail into view, once the row has been laid out with it."""
        if not 0 <= index < len(self.tiles):
            return None
        self._scroll_target = index
        for delay in (0, SCROLL_AGAIN_MS):  # now, and again once Qt has laid the new tile out
            QTimer.singleShot(delay, self._scroll_now)
        return index

    def scroll_to_mark(self, mark):
        """Bring the thumbnail of the picture `mark` into view (None when it is not in the row)."""
        index = next((n for n, image in enumerate(self.images) if image_mark(image) == mark), None)
        return None if index is None else self.scroll_to(index)

    def _scroll_now(self):
        """The scroll itself: the target thumbnail fully in view, at the right when it is the last."""
        index = getattr(self, "_scroll_target", None)
        if index is None or not 0 <= index < len(self.tiles):
            return None
        try:
            self.scroll.ensureWidgetVisible(self.tiles[index], 0, 0)
            if index == len(self.tiles) - 1:
                bar = self.scroll.horizontalScrollBar()
                bar.setValue(bar.maximum())
        except (AttributeError, RuntimeError):
            return None
        return index

    def add_files(self, into=None):
        """Add Image…: PNG or JPEG files (v108.200: `into`, the index of a picture: into its set)."""
        paths, _ = QFileDialog.getOpenFileNames(
            self.dialog, "Add Image", os.path.expanduser("~"), "Images (*.png *.jpg *.jpeg)"
        )
        paths = [paths] if isinstance(paths, str) and paths else list(paths or ())
        images = [i for i in (image_from_file(p) for p in paths) if i]
        if images and into is not None:
            return self.add_to_set(into, images, "Added to the set")
        if images:
            return self.add(images, "Added")
        if paths:
            self.say("Those files could not be read as PNG or JPEG pictures.")
        return None

    def paste(self, into=None):
        """Paste the clipboard's picture(s) (v108.200: `into`, the index of a picture: into its set)."""
        images = clipboard_images()
        if not images:
            self.say(
                "The clipboard holds no picture. Win+Shift+S takes a screenshot of a part of the screen."
            )
            return None
        if into is not None:
            return self.add_to_set(into, images, "Pasted into the set")
        return self.add(images, "Pasted")

    # --- sets (v108.200): pages added, moved, taken out; pictures joined into one set ---
    def _set_changed(self, text):
        """The sets changed: put them right, show them again, and say so (Save Note writes them)."""
        tidy_sets(self.images)
        self.refresh()
        self.changed()
        self.say(f"{text}. Save Note writes the note with it.")

    def add_to_set(self, index, images, what="Added to the set"):
        """Pictures added to the set of the `index`th picture, after its last page; a picture in no
        set and they become a new set. The merge report."""
        if not 0 <= index < len(self.images):
            return None
        target = self.images[index]
        if not target.get("set"):
            target["set"], target["page"] = new_set_id(), 1
        set_id = target["set"]
        room = MAX_PAGES - len(set_pages(self.images, target))
        page = next_page(self.images, set_id)
        incoming = []
        for image in list(images)[: max(0, room)]:
            image = dict(image)
            image["set"], image["page"] = set_id, page
            page += 1
            incoming.append(image)
        merged, report = merge_images(self.images, incoming)
        self.images[:] = merged
        full = len(images) - len(incoming)
        text = f"{what}: {report_text(report)}"
        if full:
            text += f"; {full} left out (a set holds {MAX_PAGES} pages)"
        self._set_changed(text)
        if incoming:
            self.scroll_to_mark(image_mark(incoming[-1]))  # v108.201
        return report

    def move_page(self, index, step):
        """A page of a set one place to the left (`step` -1) or right (+1): it swaps with its neighbour."""
        members = self.members(index)
        if len(members) < 2 or index not in members:
            return False
        place = members.index(index) + int(step)
        if not 0 <= place < len(members):
            return False
        here, there = self.images[index], self.images[members[place]]
        here["page"], there["page"] = there.get("page", 0), here.get("page", 0)
        self._set_changed(f"Page moved {'left' if step < 0 else 'right'}")
        return True

    def take_out_of_set(self, index):
        """A page taken out of its set: a picture on its own, after the set (the set keeps the rest)."""
        members = self.members(index)
        if len(members) < 2:
            return False
        image = self.images.pop(index)
        image.pop("set", None)
        image.pop("page", None)
        last = max(n for n in members if n != index)  # the set's last page, before the pop
        self.images.insert(last + 1 if last < index else last, image)
        self._set_changed("Taken out of the set")
        return True

    def put_into_set(self, index, set_id):
        """A picture on its own put into the set `set_id`, as its last page."""
        if not 0 <= index < len(self.images) or self.images[index].get("set"):
            return False
        if sum(1 for i in self.images if i.get("set") == set_id) >= MAX_PAGES:
            self.say(f"That set is full: a set holds {MAX_PAGES} pages.")
            return False
        image = self.images[index]
        image["set"], image["page"] = set_id, next_page(self.images, set_id)
        self._set_changed("Put into the set")
        return True

    def can_join(self):
        """True when two or more pictures are selected and they are not all one set already."""
        chosen = self.selected()
        if len(chosen) < 2:
            return False
        sets = {self.images[n].get("set") for n in chosen}
        return not (len(sets) == 1 and None not in sets and "" not in sets)

    def join_selected(self):
        """Join the Selected into One Set: the selected pictures become one set, in their order,
        where the first of them is."""
        if not self.can_join():
            return False
        chosen = self.selected()
        if len(chosen) > MAX_PAGES:
            self.say(f"A set holds {MAX_PAGES} pages: select fewer pictures.")
            return False
        set_id = new_set_id()
        picked = [self.images[n] for n in chosen]
        for page, image in enumerate(picked, 1):
            image["set"], image["page"] = set_id, page
        taken = set(chosen)
        before = [i for n, i in enumerate(self.images) if n not in taken and n < chosen[0]]
        after = [i for n, i in enumerate(self.images) if n not in taken and n > chosen[0]]
        self.images[:] = before + picked + after
        self._set_changed(f"{len(picked)} pictures joined into one set")
        return True

    def view(self, index=0):
        """Open the `index`th picture in the viewer."""
        if not self.images:
            return None
        from .image_viewer import open_viewer

        return open_viewer(
            self.dialog.win, self.images, max(0, min(index, len(self.images) - 1)), self.dialog
        )

    def compare(self, first=None):
        """Show two pictures side by side: the two selected, else `first` and the next."""
        chosen = self.selected()
        if first is not None:
            chosen = [first] + [n for n in chosen if n != first]
        if len(chosen) < 2:
            if len(self.images) < 2:
                self.say("Compare needs two pictures.")
                return None
            start = chosen[0] if chosen else 0
            chosen = [start, (start + 1) % len(self.images)]
        from .image_viewer import open_compare

        return open_compare(self.dialog.win, [self.images[chosen[0]], self.images[chosen[1]]], self.dialog)

    def remove_selected(self):
        """Remove (v108.201): the selected pictures. With a set selected (one page selects its set)
        and one of its pages clicked: that picture alone, or all that are selected, or neither."""
        chosen = self.selected()
        clicked = getattr(self, "clicked", None)
        if clicked in chosen and len(chosen) > 1 and len(self.members(clicked)) > 1:
            which = ask_remove_which(self, clicked, len(chosen))
            if which == "this":
                return self.remove([clicked], ask=False)
            if which == "all":
                return self.remove(chosen, ask=False)
            return False
        return self.remove(chosen)

    def remove(self, indexes, ask=True, parent=None):
        """Remove pictures from the note, after asking (Save Note writes the note without them).
        `ask` False: asked already (v108.201); `parent`: the window the question is shown over."""
        indexes = sorted(set(i for i in indexes if 0 <= i < len(self.images)), reverse=True)
        if not indexes:
            return False
        count = len(indexes)
        from .profile_note_dialog import message_box

        answer = QMessageBox.Yes
        if ask:
            answer = message_box(
                parent or self.dialog,
                self.dialog.win,
                "question",
                "Remove Screenshots",
                f"Remove {count} picture{'s' if count != 1 else ''} from the note?",
                "Save Note writes the note without them; Close asks first (v108.199).",
                default=QMessageBox.No,
            )
        if answer != QMessageBox.Yes:
            return False
        for index in indexes:
            del self.images[index]
        tidy_sets(self.images)  # v108.200: the pages left numbered again; a set of one, a picture
        for tile in self.tiles:  # v108.201: nothing stays selected, so a second Remove takes no more
            tile.select.blockSignals(True)
            tile.select.setChecked(False)
            tile.select.blockSignals(False)
        self.refresh()
        self.say(f"{count} removed. Save Note writes the note without them.")
        return True

    def save_file(self, image):
        """Save as File…: the picture as a PNG or JPEG file."""
        ext = "jpg" if image.get("format") == "jpg" else "png"
        name = (clean_caption(image.get("caption")) or "screenshot").replace(" ", "_")
        path, _ = QFileDialog.getSaveFileName(
            self.dialog, "Save Screenshot", os.path.join(os.path.expanduser("~"), f"{name}.{ext}"), f"*.{ext}"
        )
        if not path:
            return ""
        try:
            with open(path, "wb") as stream:
                stream.write(image_bytes(image))
        except OSError as exc:
            self.say(f"It could not be saved: {exc}")
            return ""
        self.say(f"Saved as {path}")
        return path

    def copy_to_profiles(self, images=None):
        """Copy to Profiles…: the selected pictures (else all) into other profiles' notes."""
        images = list(images or self.chosen())
        if not images:
            return None
        result = copy_to_profiles(self.dialog.win, images, self.dialog)
        if result:
            self.say(result)
        return result


# --- A caption, typed ------------------------------------------------------------


def caption_limit(caption):
    """How long a caption may be typed: 120 characters (v108.200), or as long as one kept from before."""
    return max(CAPTION_TYPED, len(caption or ""))


def caption_prompt(parent, win, caption):
    """A small window to type a picture's caption: the text, or None when cancelled (v108.197)."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Caption")
    try:
        dialog.setWindowFlags(dialog.windowFlags() & ~Qt.WindowContextHelpButtonHint)
    except (AttributeError, TypeError):
        pass
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(f"The picture's caption (at most {CAPTION_TYPED} characters):"))
    box = QLineEdit(caption)
    box.setMaxLength(caption_limit(caption))
    box.setMinimumWidth(S(760))  # v108.200: room for 120 characters
    layout.addWidget(box)
    buttons = QHBoxLayout()
    buttons.addStretch(1)
    ok = QPushButton("OK")
    ok.setDefault(True)
    ok.clicked.connect(dialog.accept)
    cancel = QPushButton("Cancel")
    cancel.clicked.connect(dialog.reject)
    buttons.addWidget(ok)
    buttons.addWidget(cancel)
    layout.addLayout(buttons)
    from .profile_note_dialog import use_dropdown_font

    use_dropdown_font(dialog, win)
    win._caption_prompt = (dialog, box)  # for the scripted sessions
    if not dialog.exec_():
        return None
    return box.text()


# --- Copy to Profiles ---------------------------------------------------------


class CopyToProfilesDialog(QDialog):
    """The profiles to copy pictures into: those for the same game first."""

    def __init__(self, win, count, parent=None):
        """List the profile files in configs/ but the loaded one."""
        super().__init__(parent or win)
        self.setWindowTitle("Copy to Profiles")
        try:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        except (AttributeError, TypeError):
            pass
        exe = ""
        try:
            exe = win._target_program_path() or win.target_exe_path
        except (AttributeError, OSError):
            exe = getattr(win, "target_exe_path", "")
        self.profiles = profiles_for_copy(CONFIG_DIR, getattr(win, "profile_path", "") or "", exe or "")
        layout = QVBoxLayout(self)
        layout.setSpacing(S(8))
        intro = QLabel(
            f"Copy {count} picture{'s' if count != 1 else ''} into the notes of these profiles. "
            "Their text stays as it is; pictures already there are skipped."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.boxes = []
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        column = QVBoxLayout(inner)
        column.setSpacing(S(4))
        for path, name, same in self.profiles:
            box = QCheckBox(f"{name}   (same game)" if same else name)
            box.setToolTip(path)
            box._spnav_path = path
            self.boxes.append(box)
            column.addWidget(box)
        if not self.profiles:
            column.addWidget(QLabel("There is no other profile in the configs folder."))
        column.addStretch(1)
        scroll.setWidget(inner)
        scroll.setMinimumSize(S(520), S(260))
        layout.addWidget(scroll, 1)
        self.replace_chk = QCheckBox("Replace pictures that have the same caption")
        self.replace_chk.setToolTip(
            "After a game update: the new screenshot of the Movement tab takes the place of the old one "
            "in each profile, instead of being added beside it."
        )
        layout.addWidget(self.replace_chk)
        row = QHBoxLayout()
        row.addStretch(1)
        self.copy_btn = QPushButton("Copy")
        self.copy_btn.setDefault(True)
        self.copy_btn.clicked.connect(self.accept)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addWidget(self.copy_btn)
        row.addWidget(cancel)
        layout.addLayout(row)
        from .profile_note_dialog import use_dropdown_font

        use_dropdown_font(self, win)  # v108.192: the drop-downs' font

    def chosen(self):
        """The paths of the ticked profiles."""
        return [box._spnav_path for box in self.boxes if box.isChecked()]


def copy_to_profiles(win, images, parent=None, ask=True):
    """Choose profiles, confirm, and copy `images` into their notes. Returns the status line ("" if not)."""
    dialog = win._copy_to_profiles_dialog = CopyToProfilesDialog(win, len(images), parent)
    if not dialog.exec_():  # Accepted (1), not Rejected (0)
        return ""
    targets = dialog.chosen()
    if not targets:
        return "No profile was ticked: nothing was copied."
    count, places = len(images), len(targets)
    if ask:
        from .profile_note_dialog import message_box

        answer = message_box(
            parent or win,
            win,
            "question",
            "Copy to Profiles",
            f"Copy {count} picture{'s' if count != 1 else ''} into {places} profile{'s' if places != 1 else ''}?",
            "Each profile's previous contents go to the backups folder first.",
            default=QMessageBox.Yes,
        )
        if answer != QMessageBox.Yes:
            return "Copy to Profiles cancelled."
    from ..profile_note import copy_images_to_profile

    done, failed, totals = [], [], {"added": 0, "replaced": 0, "skipped": 0, "full": 0}
    for path in targets:
        try:
            report = copy_images_to_profile(
                path, images, os.path.join(CONFIG_DIR, "backups"), dialog.replace_chk.isChecked()
            )
        except (OSError, ValueError) as exc:
            failed.append(f"{os.path.basename(path)} ({exc})")
            continue
        done.append(os.path.basename(path))
        for key in totals:
            totals[key] += report[key]
    line = f"✔ Copied into {len(done)} profile{'s' if len(done) != 1 else ''}: {report_text(totals)}"
    if failed:
        line += "; ✖ not into " + ", ".join(failed)
    win.statusBar().showMessage(line, 8000)
    return line
