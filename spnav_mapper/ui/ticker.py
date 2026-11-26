"""A caption box whose text scrolls, as a ticker, when it is longer than the box (v108.197).

Under each thumbnail of the Profile Note window (TickerBox: a double-click on
it opens a small window to type the caption), and in the Note Screenshot
window's top row (CaptionEdit: a box to type in, which scrolls while it is
not being typed in).

The text moves one pixel at a time to the left, its start following its end
after a gap, and waits a moment each time it is back at its start. A text
that fits stands still.
"""

from PyQt5.QtCore import QSize, Qt, QTimer
from PyQt5.QtGui import QColor, QFontMetrics, QPainter
from PyQt5.QtWidgets import QFrame, QLineEdit, QWidget

from ..note_images import TICK_MS, Ticker
from .scaling import S

GAP = "      "  # between the text's end and its start again
TEXT_COLOUR = "#e5e7eb"
MUTED_COLOUR = "#94a3b8"


def text_width(font, text):
    """The width, in pixels, of `text` in `font`."""
    metrics = QFontMetrics(font)
    try:
        return metrics.horizontalAdvance(text)
    except AttributeError:  # Qt before 5.11
        return metrics.width(text)


def _draw(widget, painter, rect, text, ticker, placeholder=""):
    """Draw `text` in `rect`: still when it fits, else at the ticker's offset, twice for the loop."""
    painter.setClipRect(rect)
    if not text:
        painter.setPen(QColor(MUTED_COLOUR))
        painter.drawText(rect, int(Qt.AlignVCenter | Qt.AlignLeft), placeholder)
        return
    painter.setPen(QColor(TEXT_COLOUR))
    width = text_width(widget.font(), text)
    if width <= rect.width():
        painter.drawText(rect, int(Qt.AlignVCenter | Qt.AlignLeft), text)
        return
    cycle = width + text_width(widget.font(), GAP)
    for x in (rect.left() - ticker.offset, rect.left() - ticker.offset + cycle):
        moved = rect.translated(x - rect.left(), 0)
        moved.setWidth(width + 2)
        painter.drawText(moved, int(Qt.AlignVCenter | Qt.AlignLeft), text)


class TickerBox(QFrame):
    """A box of one line of text, read only, scrolling when the text is longer than the box.

    `on_double_click()`, when given, runs on a double-click (the thumbnail's
    caption: a small window to type it).
    """

    def __init__(self, text="", parent=None, placeholder="", on_double_click=None):
        """A box for `text`; `placeholder` shows, muted, while there is none."""
        super().__init__(parent)
        self.setObjectName("TickerBox")
        self._text, self.placeholder, self.on_double_click = str(text or ""), placeholder, on_double_click
        self.ticker = Ticker()
        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self._tick)
        self.setStyleSheet(
            f"QFrame#TickerBox {{ background-color:#0f172a; border:1px solid #475569; border-radius:{S(4)}px; }}"
        )
        self._running()

    def text(self):
        """The text shown."""
        return self._text

    def setText(self, text):
        """Show another text, from its start."""
        self._text = str(text or "")
        self.ticker.reset()
        self._running()
        self.update()

    def text_rect(self):
        """Where the text is drawn: inside the frame, with a little room each side."""
        rect = self.contentsRect()
        return rect.adjusted(S(6), 0, -S(6), 0)

    def scrolls(self):
        """True when the text is wider than its room, so it moves."""
        return bool(self._text) and text_width(self.font(), self._text) > self.text_rect().width()

    def _running(self):
        """Move the text only while it is too long and the box is shown."""
        try:
            if self.scrolls() and self.isVisible():
                if not self.timer.isActive():
                    self.timer.start()
            else:
                self.timer.stop()
                self.ticker.reset()
        except RuntimeError:  # the box is being destroyed
            pass

    def _tick(self):
        """One step of the text."""
        cycle = text_width(self.font(), self._text) + text_width(self.font(), GAP)
        self.ticker.step(cycle)
        self.update()

    def sizeHint(self):
        """One line of the font high, with the frame's room."""
        metrics = QFontMetrics(self.font())
        return QSize(S(120), metrics.height() + S(10))

    def minimumSizeHint(self):
        """As high as its size hint; any width."""
        return QSize(S(40), self.sizeHint().height())

    def paintEvent(self, event):
        """The frame, then the text (still, or where the ticker has it)."""
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            _draw(self, painter, self.text_rect(), self._text, self.ticker, self.placeholder)
        finally:
            painter.end()

    def showEvent(self, event):
        """Shown: move the text if it is too long."""
        super().showEvent(event)
        self._running()

    def hideEvent(self, event):
        """Hidden: stand still."""
        super().hideEvent(event)
        self._running()

    def resizeEvent(self, event):
        """Another width: the text may now fit, or no longer."""
        super().resizeEvent(event)
        self._running()

    def fontChange(self, *args):
        """Another font: the same."""
        self._running()

    def mouseDoubleClickEvent(self, event):
        """A double-click: the caption's own action (typing it), if any."""
        if self.on_double_click is not None:
            self.on_double_click()
        else:
            super().mouseDoubleClickEvent(event)


class _Overlay(QWidget):
    """Over a CaptionEdit while its caption scrolls: draws the moving caption (clicks go through)."""

    def __init__(self, edit):
        """An overlay for `edit`, hidden until its caption scrolls."""
        super().__init__(edit)
        self.edit = edit
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.hide()

    def paintEvent(self, event):
        """The caption where the ticker has it, in the box's text room."""
        painter = QPainter(self)
        try:
            _draw(self.edit, painter, self.edit.text_rect(), self.edit.text(), self.edit.ticker)
        finally:
            painter.end()


class CaptionEdit(QLineEdit):
    """A box to type a caption in (the Note Screenshot window). While it is not being typed in, a
    caption longer than the box scrolls, as under the thumbnails: the box's own text is hidden
    then, and an overlay draws it moving; a click in the box stops it, to type."""

    HIDDEN = "QLineEdit { color: transparent; }"

    def __init__(self, parent=None):
        """An empty box."""
        super().__init__(parent)
        self.ticker = Ticker()
        self.overlay = _Overlay(self)
        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self._tick)
        self.textChanged.connect(lambda _text: self._running())

    def text_rect(self):
        """Where the caption is drawn while it scrolls."""
        return self.contentsRect().adjusted(S(6), 0, -S(6), 0)

    def scrolls(self):
        """True when the caption is wider than the box and it is not being typed in."""
        text = self.text()
        return bool(text) and not self.hasFocus() and text_width(self.font(), text) > self.text_rect().width()

    def _running(self):
        """Move the caption only while it is too long and not being typed in."""
        try:
            moving = self.scrolls() and self.isVisible()
            if moving:
                self.overlay.setGeometry(self.rect())
                if self.styleSheet() != self.HIDDEN:
                    self.setStyleSheet(self.HIDDEN)
                self.overlay.show()
                self.overlay.raise_()
                if not self.timer.isActive():
                    self.timer.start()
            else:
                self.timer.stop()
                self.ticker.reset()
                self.overlay.hide()
                if self.styleSheet() == self.HIDDEN:
                    self.setStyleSheet("")
        except RuntimeError:  # the box is being destroyed
            pass

    def _tick(self):
        """One step of the caption."""
        cycle = text_width(self.font(), self.text()) + text_width(self.font(), GAP)
        self.ticker.step(cycle)
        self.overlay.update()

    def focusInEvent(self, event):
        """Typing: the caption stands still, as a box to type in."""
        super().focusInEvent(event)
        self._running()

    def focusOutEvent(self, event):
        """Done typing: a long caption moves again."""
        super().focusOutEvent(event)
        self._running()

    def showEvent(self, event):
        """Shown: move the caption if it is too long."""
        super().showEvent(event)
        self._running()

    def resizeEvent(self, event):
        """Another width."""
        super().resizeEvent(event)
        self._running()
