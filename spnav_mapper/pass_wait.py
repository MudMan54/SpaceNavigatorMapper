"""Pass Wait (v108.211): a lower bind waits a moment before it starts; a push that goes on to a higher bind skips it.

A push to a high band passes through every lower band on the way. With crouch
from 30% and prone from 67%, going prone sends crouch first, 0 to 70 ms before
prone (an Axis History export of 2026-11-29: ten prone pushes, crouch first every
time, twice in the same 16 ms sample). The game then gets crouch and prone at
once.

With a Pass Wait, a bind that is not running does not start the moment its
band is reached: it waits that long first. If within that time the axis
reaches a higher band on the same side (any enabled bind starting above it,
a Tick too), the bind is skipped for the rest of the stroke: nothing is sent
for it, and it starts again only after the axis has gone back below its band
(less the hysteresis). If the axis stays in the band for the whole wait
without reaching a higher one, the bind starts then, that much later than
without a Pass Wait. A brush through the band shorter than the wait sends
nothing, which also keeps a short bounce of the spring quiet.

Not for a Tick bind (it taps on the crossing itself); a bind with nothing
above it on its side starts at once, as without a Pass Wait. Off (0) by
default, so profiles behave as before until a time is chosen.
"""

PASS_MS_DEFAULT = 0  # off until a time is chosen on the bind's menu
PASS_MS_RECOMMENDED = 100  # that export's slowest push from crouch's band to prone's took 70 ms
PASS_MS_MAX = 300
# The Bind button's right-click menu offers these (0: Off).
PASS_MS_CHOICES = (0, 50, 80, 100, 150, 200, 300)


def clamp_pass_ms(value, default=PASS_MS_DEFAULT):
    """A Pass Wait in ms, 0 (off) to 300 (`default` for one that is not a number)."""
    try:
        return max(0, min(PASS_MS_MAX, int(value)))
    except (TypeError, ValueError):
        return max(0, min(PASS_MS_MAX, int(default)))


def pass_text(ms):
    """'100 ms', or 'Off' for 0."""
    return f"{int(ms)} ms" if int(ms) > 0 else "Off"
