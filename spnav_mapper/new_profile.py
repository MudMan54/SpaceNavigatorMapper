"""An empty profile, for the Save/Reload prompt's New Profile (v108.221; no Qt)."""

from .settings import AXES

# The profile-wide values a new window starts with (also used by MainWindow).
PROFILE_DEFAULTS = {"hys_pct": 3, "min_hold_ms": 60, "hold_ignore_max": True, "tap_down_ms": 45}
EMPTY_AXIS_DEAD = 5  # an axis panel's DZone% before any profile is loaded


def empty_profile(version, auto_select_mode, auto_mode, led_on):
    """Profile data with nothing set: no binds, no Button 1/2 keys or comments, no target,
    no note, images or game settings, and the profile-wide values at their defaults.

    The Auto Load / Manual On / Off choice and the Device LED stay as they are now
    (`auto_select_mode`, `auto_mode`, `led_on`): they say how the Mapper is used on
    this PC, not what a game needs. An axis with no binds listed gets six empty
    binds when it is loaded.
    """
    cfg = {
        "axes": {name: {"dead": EMPTY_AXIS_DEAD, "selected": 0, "binds": []} for name in AXES},
        "target": None,
        "quick_key1": None,
        "quick_key2": None,
        "comment1": "",
        "comment2": "",
        "led_on": bool(led_on),
    }
    cfg.update(PROFILE_DEFAULTS)
    cfg.update(
        {
            "auto_mode": bool(auto_mode),
            "auto_select_mode": auto_select_mode,
            "version": version,
            "target_exe": "",
            "target_file_description": "",
            "target_product_name": "",
            "target_app_name": "",
        }
    )
    return cfg
