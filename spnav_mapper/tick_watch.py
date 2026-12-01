"""Late GUI ticks, in the start-up log (v108.206).

Every bind's NoBack, Rebound and Hold works on the axis samples of the GUI
tick (GUI_MS, 16 ms). A tick that comes late, because the Mapper was busy
drawing or Windows did not run it, takes one sample where there would have
been several: a quick spring return can then look different to the binds.
The crouch key was seen firing after a prone return under PyQt6 (v108.205);
these lines say whether ticks came late while keys were being sent.

Only while output is allowed (keys go to the target); at most one line per
REPORT_S, and none while every tick came on time.
"""

GAP_MS = 50.0  # a tick this long after the one before is late (they are 16 ms apart)
REPORT_S = 30.0


class TickWatch:
    """Counts late GUI ticks while keys are being sent; `note` writes the log line."""

    def __init__(self, note, gap_ms=GAP_MS, report_s=REPORT_S):
        """A watch with nothing seen yet."""
        self.note, self.gap_ms, self.report_s = note, float(gap_ms), float(report_s)
        self.last = None  # the previous tick's time, while sending
        self.since = None  # when this report's period started
        self.ticks = 0
        self.gaps = []

    def tick(self, now, sending):
        """A GUI tick at `now` (seconds); `sending`: output allowed. True when a log line was written."""
        if not sending:
            self.last = None  # a pause in sending is no late tick
            return self._report(now)
        if self.since is None:
            self.since = now
        if self.last is not None:
            self.ticks += 1
            gap = (now - self.last) * 1000.0
            if gap >= self.gap_ms:
                self.gaps.append(gap)
        self.last = now
        return self._report(now)

    def _report(self, now):
        """Write the period's line when it is over and had late ticks; start a new period."""
        if self.since is None or now - self.since < self.report_s:
            return False
        wrote = False
        if self.gaps:
            self.note(
                f"GUI ticks: {len(self.gaps)} of {self.ticks} came {self.gap_ms:g} ms or more after the one "
                f"before while sending keys, in {now - self.since:.0f} s "
                f"(longest {max(self.gaps):.0f} ms; they are 16 ms apart)."
            )
            wrote = True
        self.since = now if self.last is not None else None
        self.ticks, self.gaps = 0, []
        return wrote
