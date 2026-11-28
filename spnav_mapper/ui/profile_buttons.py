"""The two rows under the Profile row, justified with it (v108.165; v108.193).

Target's row and Button 1's row start where the "Profile:" button starts and
end where the Auto Load selector ends, in every Display size:

* Target's row: Target (two fifths of the row; its text's width at the
  Display sizes below 100%), then Profile Edit (v108.200), Save/Reload,
  Save as and Load sharing the room equally up to where the Auto Load
  selector ends, each at least its text's width (v108.195), the same gap
  between all. (v108.190 to v108.196 a camera button ended the row;
  v108.197: screenshots are taken from the Profile Note window.)
* Button 1's row (under the header): Button 1 and Button 2 at their own
  width; their two comment boxes share the rest equally.

Each row places its controls itself, from where the Profile row's controls
are, whenever one of them moves or changes size; no layout shares the room
out by guesswork, so the edges meet exactly. A row's minimum width is its
controls' minimum widths.
"""

from PyQt6.QtCore import QEvent, QPoint, QSize, QTimer
from PyQt6.QtWidgets import QSizePolicy, QWidget

BUTTONS = 3  # Save/Reload, Save as and Load: Target's share of the row is reckoned with three, as before
WATCHED = (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show)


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


def target_row_places(left, right, spacing, target_width, minimums=(), wanted=(), count=None):
    """[(x, width)] of Target and the buttons after it (v108.193; v108.195; v108.197; v108.200).

    Target starts at `left`; the `count` buttons after it (Profile Edit,
    Save/Reload, Save as and Load; three before v108.200) share the room up
    to `right`, where the Auto Load selector ends, each at least its `wanted`
    width (its text's), so none is cut off, the same gap between all.
    `minimums` are the minimum widths, Target's first: Target gives up width,
    down to its own minimum, for the others to keep theirs.

    v108.206: each button needs its own width (its text's or its minimum),
    no more. Before, each needed the widest one's: with five buttons in a
    narrow row (PyQt6's text a little wider than PyQt5's) the four then
    "could not fit", shared the room equally, and Save/Reload, the widest
    (bold), was cut off at both ends although the room held all four.
    """
    if count is None:
        count = max(BUTTONS, len(wanted), len(minimums) - 1)
    minimums = list(minimums) + [0] * (count + 1 - len(minimums))
    wanted = list(wanted) + [0] * (count - len(wanted))
    target_min = minimums[0]
    needs = [max(int(w), int(m)) for w, m in zip(wanted[:count], minimums[1 : count + 1])]
    target_width = max(int(target_width), target_min)
    room = right - left - target_width - count * spacing
    need = sum(needs)
    if room < need:
        target_width = max(target_min, target_width - (need - room))
        room = right - left - target_width - count * spacing
    places = [(left, target_width)]
    x = left + target_width + spacing
    for width in share_room(room, needs):
        places.append((x, width))
        x += width + spacing
    return places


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
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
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
        if event.type() == QEvent.Type.LayoutRequest:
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
    """Target, Profile Edit, Save/Reload, Save as and Load, from Profile: to the Auto Load selector's end."""

    def __init__(self, profile_button, name_box, selector, target, buttons, spacing, compact=False):
        """The row for these controls; `compact` (Display below 100%): Target its text's width."""
        super().__init__(profile_button, selector, spacing)
        self.name_box, self.target, self.buttons = name_box, target, tuple(buttons)
        self.compact = compact
        self.adopt(target, *self.buttons)
        self.watch(profile_button, name_box, selector)

    def widths(self, hint=True):
        """Target and the buttons after it, with their gaps.

        v108.200: the size hint leaves Profile Edit out, as the row was before
        it came (Target, two fifths of the row, gives it its room), so the
        editor and its header are as wide as before and the credit keeps its
        size (as with the camera button, v108.195); the minimum counts every
        button, so none is ever cut off.
        """
        controls = (self.target, *self.buttons)
        if hint:
            controls = (self.target, *self.buttons[-BUTTONS:])
        return sum(_width(c, hint) for c in controls) + (len(controls) - 1) * self.spacing

    def places(self):
        """[(x, width)] of Target and the buttons after it now."""
        left, right, _measured = self.span()
        selector_width = max(1, self.selector.width() or self.selector.sizeHint().width())
        if self.compact:
            target_width = self.target.sizeHint().width()
        else:
            target_width = profile_button_widths(right - left, self.spacing, selector_width)[0]
        minimums = [_width(c, False) for c in (self.target, *self.buttons)]
        wanted = [b.sizeHint().width() for b in self.buttons]
        return target_row_places(
            left, right, self.spacing, target_width, minimums, wanted, count=len(self.buttons)
        )

    def place(self):
        """Put Target and the buttons after it in their places."""
        try:
            for control, (x, width) in zip((self.target, *self.buttons), self.places()):
                self.put(control, x, width)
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


def fit_report(row, pad_x):
    """A log line: each header button's width, the room its style sheet's padding (`pad_x` a side)
    leaves for text, and its text's width (v108.206); "cut off" where the text is wider."""
    from .widgets import text_width

    parts = []
    for control in (row.target, *row.buttons):
        try:
            text = control.text().replace("&", "")
            font = control.font()
            need, room = text_width(font, text), control.width() - 2 * int(pad_x)
        except (AttributeError, RuntimeError):
            continue
        bold = " bold" if font.bold() else ""
        cut = ", cut off" if room < need else ""
        parts.append(f"{text} {control.width()} px ({room} for{bold} text of {need}{cut})")
    try:
        font = row.buttons[0].font()
        size = f"{font.pointSizeF():g} pt" if font.pointSizeF() > 0 else f"{font.pixelSize()} px"
        which = f" in {font.family()} {size}"
    except (AttributeError, IndexError, RuntimeError):
        which = ""
    try:
        left, right, measured = row.span()
        hints = [c.sizeHint().width() for c in (row.target, *row.buttons)]
        span = f" Row {right - left} px{'' if measured else ' (not laid out)'}, size hints {hints}."
    except (AttributeError, RuntimeError, TypeError):
        span = ""
    return "Header buttons" + which + ": " + "; ".join(parts) + "." + span
