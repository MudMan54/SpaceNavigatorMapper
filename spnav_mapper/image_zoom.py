"""Zoom and pan of a picture in the note's viewer (v108.190; no Qt).

A picture of `width` x `height` pixels is shown at `scale` with its top
left corner at `offset` (x, y) in the view: a picture pixel (px, py) is at
offset + scale * (px, py) on the screen.
"""

MIN_SCALE, MAX_SCALE = 0.05, 8.0
STEP = 1.25  # one wheel notch or +/-: a quarter larger or smaller


def clamp_scale(scale):
    """The scale kept between MIN_SCALE and MAX_SCALE."""
    return max(MIN_SCALE, min(MAX_SCALE, float(scale)))


def fit_scale(width, height, view_width, view_height):
    """The scale that shows the whole picture in the view, never larger than 100%."""
    if width <= 0 or height <= 0 or view_width <= 0 or view_height <= 0:
        return 1.0
    return clamp_scale(min(1.0, view_width / width, view_height / height))


def stepped(scale, steps):
    """The scale `steps` notches larger (negative: smaller)."""
    return clamp_scale(scale * (STEP**steps))


def zoom_about(offset, point, old_scale, new_scale):
    """The offset that keeps the picture pixel under `point` there when the scale changes."""
    ox, oy = offset
    px, py = point
    if old_scale <= 0:
        return offset
    ratio = new_scale / old_scale
    return (px - (px - ox) * ratio, py - (py - oy) * ratio)


def clamp_offset(offset, width, height, scale, view_width, view_height):
    """The offset kept so the picture covers the view, or is centred where it is smaller."""
    shown_w, shown_h = width * scale, height * scale

    def one(value, shown, view):
        if shown <= view:
            return (view - shown) / 2.0
        return max(view - shown, min(0.0, value))

    return (one(offset[0], shown_w, view_width), one(offset[1], shown_h, view_height))


def centred(width, height, scale, view_width, view_height):
    """The offset that centres the picture in the view."""
    return ((view_width - width * scale) / 2.0, (view_height - height * scale) / 2.0)


def percent_text(scale):
    """'100%', '37%': the zoom as shown."""
    return f"{round(scale * 100)}%"
