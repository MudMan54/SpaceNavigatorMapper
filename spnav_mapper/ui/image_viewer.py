"""The note's images in the Mapper's own viewer, and two side by side (v108.190).

A double-click on a thumbnail in the Profile Note window opens the image
here. The mouse wheel steps through the note's images (v108.219: toward you
the next, away the one before, round from the last to the first), Ctrl with
the wheel zooms about the pointer, dragging pans, a double-click switches
between the whole image and 100%, and the arrow keys step through the
images too. In Compare the wheel zooms. Compare shows two images side by side with their zoom
and position linked, to compare a game's settings before and after an
update. Each window remembers its place and size, so it can stay on the
second monitor while the game runs.

The windows have no parent: they stay open when the note's window closes.
"""

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QPainter
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..image_zoom import (
    centred,
    clamp_offset,
    clamp_scale,
    fit_scale,
    percent_text,
    stepped,
    zoom_about,
)
from ..note_images import CAPTION_TYPED, image_label
from .note_pictures import open_in_windows, pixmap_of
from .qt_compat import flags_int
from .scaling import S

VIEWER_PREFERENCE = "note_viewer_geometry"
COMPARE_PREFERENCE = "note_compare_geometry"
BACKGROUND = "#111827"


WHEEL_NOTCH = 120  # angleDelta of one notch of a mouse wheel


def _ctrl_held(event):
    """True when Ctrl was held with the wheel."""
    try:
        return bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
    except (AttributeError, TypeError):
        return False


def _point(event):
    """The event's position in the widget as (x, y)."""
    for name in ("position", "pos"):
        try:
            p = getattr(event, name)()
            return float(p.x()), float(p.y())
        except (AttributeError, TypeError):
            continue
    return None


class ImageCanvas(QWidget):
    """One image, zoomed and panned: the wheel zooms, dragging pans, a double-click fits or 100%."""

    def __init__(self, parent=None):
        """An empty canvas; set_pixmap() gives it an image."""
        super().__init__(parent)
        self.pixmap = None
        self.zoom = 1.0
        self.offset = (0.0, 0.0)
        self.fit = True
        self._drag = None
        self.on_view_changed = None  # called with the canvas after the user zoomed or panned
        self.setMinimumSize(S(240), S(160))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def picture_size(self):
        """(width, height) of the image, (0, 0) without one."""
        if self.pixmap is None or self.pixmap.isNull():
            return 0, 0
        return self.pixmap.width(), self.pixmap.height()

    def view_size(self):
        """(width, height) of the canvas."""
        return max(1, self.width()), max(1, self.height())

    def set_pixmap(self, pixmap, keep_view=False):
        """Show `pixmap`, the whole of it (or at the view it had, when `keep_view`)."""
        self.pixmap = pixmap
        if keep_view and not self.fit:
            self._clamp()
        else:
            self.fit_now(notify=False)
        self.update()

    def fit_now(self, notify=True):
        """Show the whole image (at most 100%)."""
        w, h = self.picture_size()
        vw, vh = self.view_size()
        self.fit = True
        self.zoom = fit_scale(w, h, vw, vh)
        self.offset = centred(w, h, self.zoom, vw, vh)
        self.update()
        if notify:
            self._notify()

    def _clamp(self):
        """Keep the image covering the view (or centred where it is smaller)."""
        w, h = self.picture_size()
        vw, vh = self.view_size()
        self.offset = clamp_offset(self.offset, w, h, self.zoom, vw, vh)

    def set_view(self, zoom, offset, fit):
        """Take another canvas' view (Compare, its zoom linked); does not notify."""
        if fit:
            self.fit_now(notify=False)
            return
        self.fit, self.zoom, self.offset = False, clamp_scale(zoom), tuple(offset)
        self._clamp()
        self.update()

    def zoom_to(self, zoom, point=None):
        """Zoom to `zoom`, keeping the image's pixel under `point` (else the centre) in its place."""
        vw, vh = self.view_size()
        point = point or (vw / 2.0, vh / 2.0)
        zoom = clamp_scale(zoom)
        self.offset = zoom_about(self.offset, point, self.zoom, zoom)
        self.zoom, self.fit = zoom, False
        self._clamp()
        self.update()
        self._notify()

    def zoom_steps(self, steps, point=None):
        """Zoom `steps` notches in (negative: out)."""
        self.zoom_to(stepped(self.zoom, steps), point)

    def actual_size(self, point=None):
        """100%: one image pixel to one screen pixel."""
        self.zoom_to(1.0, point)

    def _notify(self):
        """Tell the window (and a linked canvas) that the view changed."""
        if callable(self.on_view_changed):
            self.on_view_changed(self)

    # --- Qt events ---
    def paintEvent(self, event=None):
        """The image at its zoom and place, on a dark background."""
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor(BACKGROUND))
            w, h = self.picture_size()
            if not w:
                painter.setPen(QColor("#9ca3af"))
                painter.drawText(
                    self.rect(), flags_int(Qt.AlignmentFlag.AlignCenter), "This image cannot be shown."
                )
                return
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.zoom < 1.0)
            ox, oy = self.offset
            painter.drawPixmap(QRectF(ox, oy, w * self.zoom, h * self.zoom), self.pixmap, QRectF(0, 0, w, h))
        finally:
            painter.end()

    def resizeEvent(self, event=None):
        """Keep the whole image shown (fit), or keep the view inside the image."""
        if self.fit:
            self.fit_now(notify=False)
        else:
            self._clamp()
        try:
            super().resizeEvent(event)
        except (AttributeError, TypeError):
            pass

    def wheelEvent(self, event):
        """The wheel zooms about the pointer, or, where `on_wheel_step` is set (the
        viewer, v108.219), steps through the images and zooms only with Ctrl."""
        try:
            delta = event.angleDelta().y()
        except AttributeError:
            return
        step = getattr(self, "on_wheel_step", None)
        if step is not None and not _ctrl_held(event):
            # Whole notches: a fine wheel or a touchpad adds up small turns first.
            self._wheel_rest = getattr(self, "_wheel_rest", 0) + delta
            notches = int(self._wheel_rest / WHEEL_NOTCH)
            if notches:
                self._wheel_rest -= notches * WHEEL_NOTCH
                step(-notches)  # toward you (a negative turn): the next image
            event.accept()
            return
        notches = delta / float(WHEEL_NOTCH)
        if notches:
            self.zoom_steps(notches, _point(event))
        event.accept()

    def mousePressEvent(self, event):
        """The left button starts panning."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = (_point(event), self.offset)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        """Panning: the image follows the mouse."""
        if not self._drag:
            return
        start, offset = self._drag
        now = _point(event)
        if start is None or now is None:
            return
        self.offset = (offset[0] + now[0] - start[0], offset[1] + now[1] - start[1])
        self.fit = False
        self._clamp()
        self.update()
        self._notify()

    def mouseReleaseEvent(self, event):
        """Panning ends."""
        self._drag = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mouseDoubleClickEvent(self, event):
        """The whole image, or 100% about the pointer."""
        if self.fit or abs(self.zoom - 1.0) > 0.001:
            self.actual_size(_point(event))
        else:
            self.fit_now()


def _restore_geometry(window, key, default_size):
    """Put the window where it was last (when that is on a connected monitor), else centred on the Mapper's."""
    from ..display_preferences import read_preferences

    saved = read_preferences().get(key)
    try:
        x, y, w, h = (int(saved[k]) for k in ("x", "y", "w", "h"))
    except (KeyError, TypeError, ValueError):
        x = y = w = h = None
    if w and h and w > 100 and h > 100:
        for screen in QGuiApplication.screens():
            area = screen.availableGeometry()
            if area.contains(x + min(w, area.width()) // 2, y + 20):
                window.setGeometry(x, y, min(w, area.width()), min(h, area.height()))
                return True
    w, h = default_size
    screen = QGuiApplication.primaryScreen()
    owner = getattr(window, "win", None)
    try:
        from .placement import window_screen

        screen = window_screen(owner) or screen
    except Exception:  # no window yet / not on Windows
        pass
    area = screen.availableGeometry() if screen is not None else None
    if area is not None:
        w, h = min(w, area.width()), min(h, area.height())
        window.setGeometry(area.x() + (area.width() - w) // 2, area.y() + (area.height() - h) // 2, w, h)
    else:
        window.resize(w, h)
    return False


def _save_geometry(window, key):
    """Remember the window's place and size."""
    from ..display_preferences import update_preference

    g = window.geometry()
    try:
        update_preference(key, {"x": g.x(), "y": g.y(), "w": g.width(), "h": g.height()})
    except OSError:
        pass


def _window_setup(window, title):
    """A parentless window with the Mapper's icon (its colours and font: _window_font()).

    Closing it never ends the Mapper, even when it is the last window shown
    (the editor hidden in the tray).
    """
    window.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
    window.setWindowTitle(title)
    try:
        from .window_chrome import application_icon

        window.setWindowIcon(application_icon())
    except Exception:  # the icon is only decoration
        pass


DARK_SHEET = (
    "QWidget { background:#1f2937; color:#e5e7eb; } "
    "QPushButton { background:#374151; border:1px solid #4b5563; border-radius:4px; padding:4px 10px; } "
    "QPushButton:pressed { background:#111827; border-color:#60a5fa; color:#ffffff; } "  # v108.195
    "QPushButton:disabled { color:#6b7280; } "
    "QLineEdit { background:#0f172a; border:1px solid #475569; border-radius:4px; padding:3px 6px; }"
)


def _window_font(window):
    """The dark colours, in the font of the menu bar's drop-downs (v108.192); once its controls are built."""
    from .profile_note_dialog import use_dropdown_font

    use_dropdown_font(window, window.win, DARK_SHEET)


def _button(text, tip, action):
    """A toolbar button with its tip and action."""
    button = QPushButton(text)
    button.setToolTip(tip)
    button.clicked.connect(lambda _checked=False: action())
    return button


class ImageViewer(QWidget):
    """One of the note's images at a time: ◀ ▶ through them, zoom, pan, Open in Windows."""

    def __init__(self, win, images, index=0, owner=None):
        """A window for `images` (the note's images), showing the `index`th."""
        super().__init__(None)
        self.win, self.images, self.index = win, list(images), 0
        self.setWindowFlags(Qt.WindowType.Window)
        _window_setup(self, "Note Screenshot")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(S(8), S(8), S(8), S(8))
        layout.setSpacing(S(6))
        bar = QHBoxLayout()
        self.prev_btn = _button(
            "◀", "The previous image (Left arrow, or the mouse wheel away from you).", lambda: self.step(-1)
        )
        self.next_btn = _button(
            "▶", "The next image (Right arrow, or the mouse wheel toward you).", lambda: self.step(1)
        )
        self.fit_btn = _button("Fit", "The whole image (F).", lambda: self.canvas.fit_now())
        self.actual_btn = _button(
            "100%", "One image pixel to one screen pixel (1).", lambda: self.canvas.actual_size()
        )
        self.out_btn = _button(
            "−", "Zoom out (−, or Ctrl with the mouse wheel).", lambda: self.canvas.zoom_steps(-1)
        )
        self.in_btn = _button(
            "+", "Zoom in (+, or Ctrl with the mouse wheel).", lambda: self.canvas.zoom_steps(1)
        )
        self.zoom_label = QLabel("")
        self.windows_btn = _button(
            "Open in Windows", "Open the image in Windows' own viewer (Photos).", self.open_in_windows
        )
        # v108.197: the image's caption, typed here, between the zoom and Open in Windows; a
        # caption longer than the box scrolls while it is not being typed in.
        from .ticker import CaptionEdit

        self.owner = owner
        self.caption_edit = CaptionEdit()
        self.caption_edit.setPlaceholderText(f"Caption (at most {CAPTION_TYPED} characters)")
        self.caption_edit.setToolTip(
            f"The image's caption (at most {CAPTION_TYPED} characters): shown under its thumbnail; "
            "Save Note writes it."
        )
        self.caption_edit.textEdited.connect(self._caption_typed)
        # v108.201: Remove the image shown (only it, a page of a set too), from the note window.
        self.remove_btn = _button(
            "Remove",
            "Remove this image from the note (Delete): only it, also when it is a page of a set. "
            "Save Note writes the note without it.",
            self.remove_shown,
        )
        close = _button("Close", "Close the viewer (Esc).", self.close)
        for widget in (
            self.prev_btn,
            self.next_btn,
            self.fit_btn,
            self.actual_btn,
            self.out_btn,
            self.in_btn,
        ):
            bar.addWidget(widget)
        bar.addWidget(self.zoom_label)
        bar.addWidget(self.caption_edit, 1)
        bar.addWidget(self.windows_btn)
        bar.addWidget(self.remove_btn)
        bar.addWidget(close)
        layout.addLayout(bar)
        self.caption = QLabel("")
        layout.addWidget(self.caption)
        self.canvas = ImageCanvas(self)
        self.canvas.on_view_changed = lambda _canvas: self._show_zoom()
        self.canvas.on_wheel_step = self.step  # v108.219: the wheel steps through the images
        layout.addWidget(self.canvas, 1)
        _window_font(self)
        _restore_geometry(self, VIEWER_PREFERENCE, (S(1280), S(820)))
        self.show_image(index)

    def show_image(self, index):
        """Show the `index`th image, the whole of it."""
        if not self.images:
            return
        self.index = index % len(self.images)
        image = self.images[self.index]
        self.canvas.set_pixmap(pixmap_of(image))
        many = len(self.images) > 1
        self.prev_btn.setEnabled(many)
        self.next_btn.setEnabled(many)
        where = f"  ({self.index + 1} of {len(self.images)})" if many else ""
        self.caption.setText(
            f"{image_label(image, self.images)}{where}   ·   {image.get('width', 0)} × {image.get('height', 0)}"
        )
        self.setWindowTitle(f"Note Screenshot — {image_label(image, self.images)}")
        from .note_pictures import caption_limit

        caption = image.get("caption") or ""
        self.caption_edit.blockSignals(True)
        self.caption_edit.setMaxLength(caption_limit(caption))  # one kept from before is not cut
        self.caption_edit.setText(caption)
        self.caption_edit.setCursorPosition(0)
        self.caption_edit.blockSignals(False)
        self.caption_edit.setReadOnly(self._strip() is None)
        self.remove_btn.setEnabled(self._strip() is not None)  # v108.201: only from the note window
        self._show_zoom()

    def _strip_index(self):
        """(the Profile Note window's images, the index there of the image shown), or (None, -1)
        when the viewer was not opened from that window."""
        strip = getattr(self.owner, "pictures", None)
        if strip is None or not self.images:
            return None, -1
        shown = self.images[self.index]
        index = next((n for n, image in enumerate(strip.images) if image is shown), -1)
        return (strip, index) if index >= 0 else (None, -1)

    def _strip(self):
        """The Profile Note window's images this viewer shows, when it was opened from there."""
        return self._strip_index()[0]

    def _caption_typed(self, text):
        """A caption typed: kept with the image and shown under its thumbnail (Save Note writes it)."""
        strip, index = self._strip_index()
        if strip is None:
            return ""
        return strip.set_caption(index, text)

    def remove_shown(self):
        """Remove (v108.201): the image shown, from the Profile Note window, after asking; then the
        next one is shown (the viewer closes when none is left). True when it was removed."""
        strip, index = self._strip_index()
        if strip is None:
            return False
        shown = self.images[self.index]
        if not strip.remove([index], parent=self):
            return False
        kept = [i for i in self.images if i is not shown and any(i is s for s in strip.images)]
        self.images = kept
        if not kept:
            self.close()
            return True
        self.show_image(min(self.index, len(kept) - 1))
        return True

    def step(self, by):
        """The next (or previous) image, round from the last to the first and back."""
        if len(self.images) > 1:
            self.show_image(self.index + by)

    def _show_zoom(self):
        """Show the zoom: Fit and the percentage."""
        self.zoom_label.setText(("Fit " if self.canvas.fit else "") + percent_text(self.canvas.zoom))

    def open_in_windows(self):
        """Open the image shown in Windows' own viewer."""
        if self.images:
            return open_in_windows(self.images[self.index], self.owner)  # v108.198: an edit comes back
        return ""

    def keyPressEvent(self, event):
        """← → images, F fit, 1 100%, + − zoom, Esc closes."""
        key = event.key()
        actions = {
            Qt.Key.Key_Left: lambda: self.step(-1),
            Qt.Key.Key_Right: lambda: self.step(1),
            Qt.Key.Key_F: self.canvas.fit_now,
            Qt.Key.Key_1: self.canvas.actual_size,
            Qt.Key.Key_Plus: lambda: self.canvas.zoom_steps(1),
            Qt.Key.Key_Equal: lambda: self.canvas.zoom_steps(1),
            Qt.Key.Key_Minus: lambda: self.canvas.zoom_steps(-1),
            Qt.Key.Key_Escape: self.close,
            Qt.Key.Key_Delete: self.remove_shown,  # v108.201
        }
        action = actions.get(key)
        if action is None:
            try:
                super().keyPressEvent(event)
            except (AttributeError, TypeError):
                pass
            return
        action()

    def closeEvent(self, event):
        """Remember the place and size."""
        _save_geometry(self, VIEWER_PREFERENCE)
        _forget(self)
        try:
            super().closeEvent(event)
        except (AttributeError, TypeError):
            pass


class CompareWindow(QWidget):
    """Two images side by side, their zoom and position linked."""

    def __init__(self, win, images):
        """A window comparing the two images `images`."""
        super().__init__(None)
        self.win, self.images = win, list(images)[:2]
        self.setWindowFlags(Qt.WindowType.Window)
        _window_setup(self, "Compare Screenshots")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(S(8), S(8), S(8), S(8))
        layout.setSpacing(S(6))
        bar = QHBoxLayout()
        self.link_chk = QCheckBox("Link zoom")
        self.link_chk.setChecked(True)
        self.link_chk.setToolTip("Zoom and pan both images together.")
        bar.addWidget(self.link_chk)
        bar.addWidget(_button("Fit", "Both images whole.", self.fit_both))
        bar.addWidget(_button("100%", "Both at one image pixel to one screen pixel.", self.actual_both))
        bar.addWidget(_button("Swap", "Swap the left and right images.", self.swap))
        bar.addStretch(1)
        bar.addWidget(_button("Close", "Close (Esc).", self.close))
        layout.addLayout(bar)
        row = QHBoxLayout()
        row.setSpacing(S(8))
        self.labels, self.canvases = [], []
        for side in range(2):
            column = QVBoxLayout()
            label = QLabel("")
            canvas = ImageCanvas(self)
            canvas.on_view_changed = lambda c, s=side: self._linked(s)
            column.addWidget(label)
            column.addWidget(canvas, 1)
            row.addLayout(column, 1)
            self.labels.append(label)
            self.canvases.append(canvas)
        layout.addLayout(row, 1)
        _window_font(self)
        _restore_geometry(self, COMPARE_PREFERENCE, (S(1700), S(820)))
        self.show_images()

    def show_images(self):
        """Put the two images in their canvases."""
        for label, canvas, image in zip(self.labels, self.canvases, self.images):
            label.setText(f"{image_label(image)}   ·   {image.get('width', 0)} × {image.get('height', 0)}")
            canvas.set_pixmap(pixmap_of(image))
        if self.images:
            self.setWindowTitle("Compare — " + "  |  ".join(image_label(i) for i in self.images))

    def _linked(self, side):
        """One canvas was zoomed or panned: the other follows while Link zoom is ticked."""
        if not self.link_chk.isChecked():
            return
        source = self.canvases[side]
        for canvas in self.canvases:
            if canvas is not source:
                canvas.set_view(source.zoom, source.offset, source.fit)

    def fit_both(self):
        """Both images whole."""
        for canvas in self.canvases:
            canvas.fit_now(notify=False)

    def actual_both(self):
        """Both images at 100%."""
        for canvas in self.canvases:
            canvas.zoom_to(1.0)

    def swap(self):
        """The left image to the right and the right to the left."""
        self.images.reverse()
        self.show_images()

    def keyPressEvent(self, event):
        """Esc closes; F fits both; 1 shows both at 100%."""
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.close()
        elif key == Qt.Key.Key_F:
            self.fit_both()
        elif key == Qt.Key.Key_1:
            self.actual_both()

    def closeEvent(self, event):
        """Remember the place and size."""
        _save_geometry(self, COMPARE_PREFERENCE)
        _forget(self)
        try:
            super().closeEvent(event)
        except (AttributeError, TypeError):
            pass


def _forget(window):
    """The window closed: the Mapper no longer keeps it."""
    win = getattr(window, "win", None)
    kept = getattr(win, "_note_viewers", None)
    if kept and window in kept:
        kept.remove(window)


def _keep(win, window):
    """Keep the window while it is open (it has no parent), and show it in front."""
    if not hasattr(win, "_note_viewers"):
        win._note_viewers = []
    win._note_viewers.append(window)
    window.show()
    try:
        window.raise_()
        window.activateWindow()
    except (AttributeError, RuntimeError):
        pass
    return window


def open_viewer(win, images, index=0, owner=None):
    """Open the viewer on the `index`th of `images` (`owner`: the Profile Note window, for its captions)."""
    return _keep(win, ImageViewer(win, images, index, owner))


def open_compare(win, images, owner=None):
    """Open two images side by side."""
    return _keep(win, CompareWindow(win, images))
