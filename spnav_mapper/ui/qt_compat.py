"""Small helpers for what PyQt6 does differently from PyQt5 (v108.204).

PyQt6's enums are Python enums, not ints: Qt.AlignmentFlag and Qt.TextFlag cannot
be OR-ed together, and int() of most of them fails. Mouse events give their
position as position() / globalPosition() (QPointF); a context-menu or tool-tip
event still has pos() / globalPos().
"""

from PyQt6.QtCore import QPoint


def flags_int(*flags):
    """The C++ "int flags" of QPainter.drawText and friends: every flag's value OR-ed together."""
    total = 0
    for flag in flags:
        total |= int(flag) if isinstance(flag, int) else int(flag.value)
    return total


def global_point(event):
    """Where on the screen a mouse, context-menu or tool-tip event happened (QPoint)."""
    for name in ("globalPosition", "globalPos"):
        try:
            point = getattr(event, name)()
        except (AttributeError, TypeError):
            continue
        if point is None:
            return None
        return point.toPoint() if hasattr(point, "toPoint") else QPoint(point)
    return None


def local_point(event):
    """Where in the widget a mouse, context-menu or tool-tip event happened (QPoint)."""
    for name in ("position", "pos"):
        try:
            point = getattr(event, name)()
        except (AttributeError, TypeError):
            continue
        if point is None:
            return None
        return point.toPoint() if hasattr(point, "toPoint") else QPoint(point)
    return None
