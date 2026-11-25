"""The two rows under the Profile row, justified with it (v108.165; v108.193).

Target's row and Button 1's row start where the "Profile:" button starts and
end where the Auto Load selector ends, in every Display size:

* Target's row: Target (two fifths of the row; its text's width at the
  Display sizes below 100%), then Save/Reload, Save as and Load sharing the
  room equally, each at least its text's width (v108.195), then the camera
  button (v108.190), one and a half times as wide as it is tall, ending
  where the Auto Load selector ends.
* Button 1's row (under the header): Button 1 and Button 2 at their own
  width; their two comment boxes share the rest equally.

Each row places its controls itself, from where the Profile row's controls
are, whenever one of them moves or changes size; no layout shares the room
out by guesswork, so the edges meet exactly. A row's minimum width is its
controls' minimum widths (not the camera's: it stands under the selector),
so the editor is no wider for it.
"""

from PyQt5.QtCore import QEvent, QPoint, QSize, QTimer
from PyQt5.QtWidgets import QSizePolicy, QWidget

BUTTONS = 3  # Save/Reload, Save as and Load
CAMERA_ICON = 0.72  # the camera icon's side, as a part of its button's height
CAMERA_ASPECT = 1.5  # the camera button's width, as a part of its height (v108.195)
WATCHED = (QEvent.Move, QEvent.Resize, QEvent.Show)


def profile_button_widths(row_width, spacing, beside_width, target_width=None):
    """(Target, each of the three) widths for a row `row_width` wide.

    `beside_width` is the Auto Load selector's width: the three buttons end
    `beside_width` plus one gap before the row's end, where the profile name
    box ends. Without `target_width`, Target is two fifths of the row less its
    three gaps, as before v108.165.
    """
    if target_width is None:
        target_width = round(2 * (row_width - BUTTONS * spacing) / 5)
    room = row_width - beside_width - (BUTTONS + 1) * spacing - target_width
    return int(target_width), max(1, int(room // BUTTONS))


def share_room(room, wanted):
    """Widths for buttons sharing `room` (v108.195): equal, but each at least its `wanted` width.

    A button whose text needs more than an equal share gets what it needs;
    the others share what is left equally (the last one the pixels left
    over). When the room is too small for all, they share it equally.
    """
    count = len(wanted)
    if count == 0:
        return []
    fixed = {}
    while len(fixed) < count:
        free = [n for n in range(count) if n not in fixed]
        share = (room - sum(fixed.values())) // len(free)
        grow = [n for n in free if wanted[n] > share]
        if not grow:
            break
        for n in grow:
            fixed[n] = wanted[n]
    if sum(fixed.values()) > room:  # not enough for all: equal shares
        fixed = {}
    free = [n for n in range(count) if n not in fixed]
    share = max(1, (room - sum(fixed.values())) // max(1, len(free)))
    widths = [fixed.get(n, share) for n in range(count)]
    widths[free[-1] if free else -1] += room - sum(widths)
    return [max(1, w) for w in widths]


def target_row_places(left, right, spacing, target_width, camera_width, minimums=(), wanted=()):
    """[(x, width)] of Target, Save/Reload, Save as, Load and the camera (v108.193; v108.195).

    Target starts at `left`; the camera ends at `right`, where the Auto Load
    selector ends, `camera_width` wide; Save/Reload, Save as and Load share
    the room between, each at least its `wanted` width (its text's), so
    Save/Reload is not cut off. `minimums` are the four buttons' minimum
    widths: Target gives up width, down to its own minimum, for the three to
    keep theirs.
    """
    minimums = list(minimums) + [0] * (BUTTONS + 1 - len(minimums))
    wanted = list(wanted) + [0] * (BUTTONS - len(wanted))
    target_min, others_min = minimums[0], max(minimums[1:])
    camera_left = right - camera_width
    target_width = max(int(target_width), target_min)
    room = camera_left - left - target_width - (BUTTONS + 1) * spacing
    need = max(BUTTONS * others_min, sum(max(w, others_min) for w in wanted[:BUTTONS]))
    if room < need:
        target_width = max(target_min, target_width - (need - room))
        room = camera_left - left - target_width - (BUTTONS + 1) * spacing
    places = [(left, target_width)]
    x = left + target_width + spacing
    for width in share_room(room, [max(w, others_min) for w in wanted[:BUTTONS]]):
        places.append((x, width))
        x += width + spacing
    places.append((camera_left, camera_width))
    return places


def camera_width_for(height, minimum, selector_width):
    """The camera button's width (v108.195): one and a half times its height, no wider than the selector."""
    return max(1, min(int(selector_width), max(int(minimum), round(height * CAMERA_ASPECT))))


def button_row_places(left, right, spacing, first_width, second_width):
    """[(x, width)] of Button 1, its comment, Button 2 and its comment, from `left` to `right` (v108.193).

    The buttons keep their own width; the comments share the rest equally,
    the second taking the pixel left over, so it ends exactly at `right`.
    """
    room = max(2, right - left - first_width - second_width - 3 * spacing)
    first_comment = room // 2
    places, x = [], left
    for width in (first_width, first_comment, second_width, room - first_comment):
        places.append((x, width))
        x += width + spacing
    return places


def x_in(widget, other):
    """`other`'s left edge in `widget`'s coordinates."""
    return widget.mapFromGlobal(other.mapToGlobal(QPoint(0, 0))).x()


def control_height(control):
    """A control's height: its fixed height, else its size hint's."""
    if control.minimumHeight() == control.maximumHeight() and control.minimumHeight() > 0:
        return control.minimumHeight()
    return max(control.minimumHeight(), control.sizeHint().height())


class JustifiedRow(QWidget):
    """A row that places its controls itself, from the Profile row's ends (v108.193)."""

    def __init__(self, profile_button, selector, spacing, parent=None):
        """A row from `profile_button`'s left edge to `selector`'s right edge, `spacing` between controls."""
        super().__init__(parent)
        self.profile_button, self.selector, self.spacing = profile_button, selector, int(spacing)
        self.controls = []
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.place)

    def adopt(self, *controls):
        """Make the controls this row's own, in its order."""
        for control in controls:
            control.setParent(self)
            control.show()
            self.controls.append(control)

    def watch(self, *widgets):
        """Place the controls again whenever one of `widgets` moves, changes size or is shown."""
        for widget in widgets:
            widget.installEventFilter(self)

    def eventFilter(self, obj, event):
        """A watched widget moved or changed size: place the controls again (soon)."""
        if event.type() in WATCHED:
            self._timer.start()
        return False

    def event(self, event):
        """A control's size hint changed (its text or font): a new size for the row, then a new place."""
        if event.type() == QEvent.LayoutRequest:
            self.updateGeometry()
            self._timer.start()
        return super().event(event)

    def resizeEvent(self, event):
        """The row changed size: place the controls now."""
        self.place()
        super().resizeEvent(event)

    def row_height(self):
        """The tallest control's height."""
        return max([control_height(c) for c in self.controls] or [0])

    def span(self):
        """(left, right, measured): the Profile row's ends in this row's coordinates.

        Before the Profile row has been laid out (`measured` False), the
        row's own ends.
        """
        try:
            left = x_in(self, self.profile_button)
            right = x_in(self, self.selector) + self.selector.width()
        except RuntimeError:  # being destroyed
            return 0, self.width(), False
        if self.selector.width() <= 0 or right - left < self.minimumSizeHint().width():
            return 0, self.width(), False
        return left, right, True

    def put(self, control, x, width):
        """Give a control its place: `x`, `width`, centred in the row's height."""
        height = control_height(control)
        control.setGeometry(int(x), max(0, (self.height() - height) // 2), max(1, int(width)), height)

    def place(self):
        """Place the controls (each row says how)."""

    def widths(self, hint=True):
        """The row's width from its controls' size hints (or minimums)."""
        return 0

    def sizeHint(self):
        """Its controls' size hints side by side, as a layout gave them."""
        return QSize(self.widths(True), self.row_height())

    def minimumSizeHint(self):
        """Its controls' minimum widths side by side: the editor is no wider for the row."""
        return QSize(self.widths(False), self.row_height())


def _width(control, hint):
    """A control's width for the row's size: its size hint's (or minimum's), at least its minimum width."""
    size = control.sizeHint() if hint else control.minimumSizeHint()
    return max(size.width(), control.minimumWidth())


class TargetRow(JustifiedRow):
    """Target, Save/Reload, Save as, Load and the camera, from Profile: to the Auto Load selector's end."""

    def __init__(self, profile_button, name_box, selector, target, buttons, camera, spacing, compact=False):
        """The row for these controls; `compact` (Display below 100%): Target its text's width."""
        super().__init__(profile_button, selector, spacing)
        self.name_box, self.target, self.buttons = name_box, target, tuple(buttons)
        self.camera, self.compact = camera, compact
        self.extra = camera  # the name v108.190 gave it
        self.adopt(target, *self.buttons, *((camera,) if camera is not None else ()))
        self.watch(profile_button, name_box, selector)

    def widths(self, hint=True):
        """Target and the three with their gaps.

        The camera is not counted: it stands under the Auto Load selector
        (no wider than it), whose width the Profile row already holds, so
        the header, and the credit grown into the Refresh button's room, are
        as before.
        """
        return sum(_width(c, hint) for c in (self.target, *self.buttons)) + BUTTONS * self.spacing

    def places(self):
        """[(x, width)] of Target, the three and the camera now."""
        left, right, _measured = self.span()
        selector_width = max(1, self.selector.width() or self.selector.sizeHint().width())
        if self.compact:
            target_width = self.target.sizeHint().width()
        else:
            target_width = profile_button_widths(right - left, self.spacing, selector_width)[0]
        minimums = [_width(c, False) for c in (self.target, *self.buttons)]
        wanted = [b.sizeHint().width() for b in self.buttons]
        camera = 0
        if self.camera is not None:
            camera = camera_width_for(
                control_height(self.camera), self.camera.minimumSizeHint().width(), selector_width
            )
        return target_row_places(left, right, self.spacing, target_width, camera, minimums, wanted)

    def place(self):
        """Put Target, the three and the camera in their places, and size the camera's icon to its button."""
        try:
            places = self.places()
            for control, (x, width) in zip((self.target, *self.buttons), places):
                self.put(control, x, width)
            if self.camera is not None:
                self.put(self.camera, *places[-1])
                from .capture_dialog import fit_camera_icon

                fit_camera_icon(self.camera, CAMERA_ICON)
        except RuntimeError:  # the window is being destroyed
            pass

    def beside_width(self):
        """The Auto Load selector's width (its size hint's before it is shown)."""
        return self.selector.width() if self.selector.isVisible() else self.selector.sizeHint().width()


class ButtonRow(JustifiedRow):
    """Button 1, its comment, Button 2 and its comment, from Profile: to the Auto Load selector's end."""

    def __init__(
        self, profile_button, selector, first, first_comment, second, second_comment, spacing, watch=()
    ):
        """The row for these controls; `watch`: more widgets whose moves move the Profile row (its parents)."""
        super().__init__(profile_button, selector, spacing)
        self.first, self.second = first, second
        self.comments = (first_comment, second_comment)
        self.adopt(first, first_comment, second, second_comment)
        self.watch(profile_button, selector, *watch)

    def widths(self, hint=True):
        """The buttons and comments with their three gaps."""
        controls = (self.first, *self.comments, self.second)
        return sum(_width(c, hint) for c in controls) + 3 * self.spacing

    def places(self):
        """[(x, width)] of Button 1, its comment, Button 2 and its comment now."""
        left, right, _measured = self.span()
        return button_row_places(
            left, right, self.spacing, self.first.sizeHint().width(), self.second.sizeHint().width()
        )

    def place(self):
        """Put the buttons and comments in their places."""
        try:
            controls = (self.first, self.comments[0], self.second, self.comments[1])
            for control, (x, width) in zip(controls, self.places()):
                self.put(control, x, width)
        except RuntimeError:  # the window is being destroyed
            pass
