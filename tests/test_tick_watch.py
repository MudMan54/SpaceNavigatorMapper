"""v108.206: late GUI ticks while keys are sent go to the start-up log."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from spnav_mapper.tick_watch import TickWatch  # noqa: E402


def ticks(watch, start, count, step_ms, sending=True):
    """`count` ticks `step_ms` apart from `start`; the time after the last."""
    t = start
    for _ in range(count):
        watch.tick(t, sending)
        t += step_ms / 1000.0
    return t


def test_on_time_ticks_write_nothing():
    lines = []
    watch = TickWatch(lines.append, report_s=1.0)
    ticks(watch, 0.0, 200, 16)
    assert lines == []


def test_late_ticks_are_counted_and_reported_once_a_period():
    lines = []
    watch = TickWatch(lines.append, report_s=1.0)
    t = ticks(watch, 0.0, 10, 16)
    t = ticks(watch, t + 0.104, 1, 16)  # one tick 120 ms after the one before
    t = ticks(watch, t, 60, 16)
    assert len(lines) == 1
    assert lines[0].startswith("GUI ticks: 1 of ")
    assert "longest 120 ms" in lines[0]
    ticks(watch, t, 70, 16)  # the next period: all on time
    assert len(lines) == 1


def test_a_pause_in_sending_is_no_late_tick():
    lines = []
    watch = TickWatch(lines.append, report_s=1.0)
    t = ticks(watch, 0.0, 10, 16)
    t = ticks(watch, t, 30, 16, sending=False)  # output off for a while
    ticks(watch, t, 80, 16)
    assert lines == []
