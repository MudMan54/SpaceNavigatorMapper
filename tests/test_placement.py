"""Window placement on two monitors with different scale factors (v108.119, v108.130, v108.137)."""

import json
import pathlib
import subprocess
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
D1, D2 = r"\\.\DISPLAY1", r"\\.\DISPLAY2"


@pytest.fixture(scope="module")
def results():
    out = subprocess.run(
        [sys.executable, "-I", str(HERE / "placement_cases.py")],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_save_uses_the_monitor_windows_reports(results):
    # Before v108.119 this saved nothing and the next start (for example the
    # restart after a Display % change) used an older record on the other monitor.
    assert results["save in the logical gap"] == [D2, 100, 200]
    assert results["gap without Windows' answer saves nothing"] is None


def test_native_offsets_are_scaled_to_the_monitor(results):
    assert results["save on the 150% monitor"] == [D1, 200, 100]


def test_qt_geometry_still_used_without_windows(results):
    assert results["save without Windows' answer"] == [D2, 100, 200]


@pytest.mark.parametrize(
    "case, moved_back",
    [
        ("restore on the saved monitor", 0),
        ("restore that strays is moved back", 1),
        ("restore keeps straying", 2),  # bounded: never fights Windows forever
    ],
)
def test_restore_returns_to_the_saved_monitor(results, case, moved_back):
    result = results[case]
    assert result["screen"] == D2
    assert result["rect"] == [3940, 200, 300, 120]
    assert result["moved_back"] == moved_back
    assert result["checking"] is False


def test_restore_on_primary(results):
    result = results["restore on the primary monitor"]
    assert (result["screen"], result["rect"], result["moved_back"]) == (D1, [40, 60, 300, 120], 0)


# v108.130: Display > Positions Saved.
def test_checked_monitor_is_always_used(results):
    saved = results["positions saved"]
    assert saved["checked: start-up"] == [D2, 3840 + 500, 300]
    assert saved["checked: shown again"] == [D2, 3840 + 500, 300]
    # v108.132: no position saved on the checked monitor: centred there. v108.137:
    # the removed compact view's position there does not count.
    assert saved["checked: not saved yet"] == [D2, 3840 + (1920 - 300) // 2, (1040 - 120) // 2]


def test_checked_monitor_missing_uses_primary(results):
    assert results["positions saved"]["checked monitor missing"] == [D1, 700, 500]


def test_nothing_checked(results):
    saved = results["positions saved"]
    assert saved["none checked: start-up"] == [D1, (2560 - 300) // 2, (1400 - 120) // 2]
    # v108.133: nothing saved, so shown again it is centred on its monitor.
    assert saved["none checked: shown again"] == [D2, 3840 + (1920 - 300) // 2, (1040 - 120) // 2]
    # v108.132: a Display % restart with nothing checked is centred on the monitor it was on.
    assert saved["none checked: Display restart"] == [D2, 3840 + (1920 - 300) // 2, (1040 - 120) // 2]


def test_checking_a_monitor_saves_the_current_position(results):
    assert results["positions saved"]["checking saves now"] == {
        "monitor": D2,
        "saved on D2": {"relative_x": 70, "relative_y": 80, "w": 300, "h": 120},
        "preference": D2,
    }


def test_menus_and_submenus_are_one_point_larger(results):
    assert results["menu fonts"] == {t: [10.0, 10.0] for t in ("Auto-Profiles", "Options", "Display")}


def test_menus_get_the_same_extra_points_at_every_display_size(results):
    # v108.131/132: menus two points larger and the headings three, at 85% only.
    # v108.154: at every size; before, the headings were smaller at 100% and
    # 110% than at 85%, and the menus no larger.
    assert results["menu points"] == [
        {"factor": factor, "menus": [2.0], "headings": [3.0]} for factor in (1.0, 0.85, 1.10)
    ]


def test_only_the_menu_bar_headings_grow(results):
    # v108.133: three points larger.
    assert results["menu-bar headings"] == {"headings": 12.0, "corner title": 9.0, "menu": 9.0}


def test_restarted_copy_comes_to_the_front(results):
    result = results["restart comes to the front"]
    assert result["granted"] == [4321]
    assert result["raised"] == [result["window"]]


def test_comments_scroll_except_while_edited(results):
    assert results["scrolling comments"] == {"painted": ["scrolling", "plain"], "is a line edit": True}


def test_tray_profiles_menu_loads_the_chosen_profile(results):
    # v108.136: tray right-click > Profiles.
    assert results["tray profiles"] == {
        "listed": [["Game", True], ["Notes", False]],
        "loaded": ["Notes.json"],
        "message": ["Active profile: Notes"],
        "after": [["Game", False], ["Notes", True]],
        "none": [["No profiles in the config folder", False]],  # v108.203: "config"
    }


# v108.137: the compact view is removed.
def test_old_compact_records_are_dropped_when_saved(results):
    assert results["old window_state.json"] == {"views": ["full"], "per_monitor": {D2: ["full"]}}


def test_second_launch_asks_the_running_copy_to_show_itself(results):
    # Before v108.137 a second launch called ShowWindow on the running copy's
    # window; hidden in the tray, it then showed unpainted: completely white.
    result = results["second launch"]
    assert result["found"] is True
    # Only the Qt window titled "SpaceNavigator Mapper…", not an Explorer folder
    # of that name; no ShowWindow or SetForegroundWindow from the second copy.
    assert result["calls"] == [["AllowSetForegroundWindow", 777], ["PostMessage", 0x200, 0xC1A5]]
    # v108.205: the message is caught by a window subclass (comctl32), not nativeEvent (which crashed
    # PyQt6 at winId()); it answers 0, and any other message goes on to Qt (DefSubclassProc).
    assert result["listening"] is True
    assert result["handled"] == 0
    assert result["other message"] == [7, [["DefSubclassProc", 0x0200]]]
    assert result["subclass off when the window goes"] is True
    assert result["restored"] == ["restored"]  # the tray's own restore path, once
    assert result["visible"] is True
    assert result["minimized comes back"] == [True, False]


def test_version_label_uses_the_comment_size(results):
    assert results["version label"] == {"points": 10.5, "family": "Segoe UI"}


# v108.139: a bind with NoBack has a white line along its bottom.
def test_noback_line_sweeps_toward_its_sides(results):
    assert results["noback glow"] == {
        "sides": ["-", "+-", "+"],
        "resting (pointer away)": [1.0, 170],
        "grows from the middle": True,
        "starts again": True,
        "moving": [True, False],
        "same phase as the title": True,
        "shown": [True, True, False],
    }


# v108.140: v108.139 put the comments one row below their Bind buttons.
def test_comments_share_their_bind_buttons_rows(results):
    assert results["axis panel"]["rows"] == [[i, i] for i in range(6)]


def test_bind_dir_line_along_the_top(results):
    # None: no line; NEG left; POS right; FULL both ways. Green, on top of the
    # button's own style; the NoBack line stays white along the bottom.
    panel = results["axis panel"]
    assert panel["bind dir line"] == ["", "-", "+", "+-"]
    assert panel["line edges"] == ["top", "bottom"]
    assert panel["green"] == [34, 197, 94]
    assert panel["button style kept"] is True


def test_tray_menu_is_two_points_larger(results):
    assert results["tray menu"] == [2.0, 2.0]


# v108.141: macros.
def test_macro_editor_builds_the_steps(results):
    editor = results["macro editor"]
    assert editor["shown"] == ["1. Tap Q", "2. Tap CTRL+S", "3. Delay 250 ms", "4. Down SHIFT", "5. Up SHIFT"]
    # The delay edited to 120 ms and moved up, Q changed to Enter, Shift up deleted.
    assert editor["saved"] == [
        [{"tap": ["enter"]}, {"delay": 120}, {"tap": ["ctrl", "s"]}, {"down": ["shift"]}]
    ]
    assert editor["count"] == "4 of 50 steps"


def test_a_macro_bind_in_the_panel(results):
    bind = results["macro bind"]
    # Mode = Macro shows Play; Repeat also shows "Repeat every".
    assert bind["rows (once, then repeat)"] == [True, False, True, True]
    # Double-click and right-click > Edit macro… open the macro editor.
    assert bind["editor opened"] == ["X Bind #1: macro", "X Bind #1: macro"]
    assert bind["label"] == "Macro (3)"
    # v108.184: the tip's top line names the axis and the bind's direction.
    assert bind["tip"][0] == "X axis, Bind #1: [None]"
    assert bind["tip"][1:5] == ["Macro, plays repeatedly:", "Tap Q", "Delay 100 ms", "Tap W"]
    steps = [{"tap": ["q"]}, {"delay": 100}, {"tap": ["w"]}]
    assert bind["saved"] == {"mode": "Macro", "macro": steps, "macro_repeat": True}
    assert bind["loaded"] == ["Macro", steps, True, "Macro (3)"]
    # Another Mode uses the key again; the steps are kept for later.
    assert bind["back to Hold"] == ["Bind #1", True, False]


def test_key_picker(results):
    # Ctrl, then S, then Shift: each click reports the combination so far.
    picker = results["key picker"]
    assert picker["with modifiers"] == [["ctrl"], ["ctrl", "s"], ["ctrl", "shift", "s"]]
    # A symbol is its own key combination; the modifier buttons are disabled.
    assert picker["symbol"] == [["shift", "1"], [False, False, False]]
    assert picker["backslash"] == ["backslash"]
    assert picker["symbol unselected"] == [["ctrl", "shift"], [True, True, True]]
    assert picker["key toggled"] == [["ctrl", "shift", "f5"], ["ctrl", "shift"]]
    assert picker["cleared"] is None
    assert picker["preset"] == [["ctrl"], "s"]


def test_device_presence_is_checked_once_a_second(results):
    # Listing HID devices every 16 ms GUI tick was slow; now once a second,
    # and an unplugged device is still noticed within about a second.
    presence = results["device presence"]
    assert presence["opened"] and presence["back"]
    assert presence["checks in 2 s"] <= 3
    assert presence["unplug noticed within"] <= 1.1


def test_editor_and_fonts_fit_smaller_screens(results):
    # v108.151: at 1920x1080 and 125% or 150%, the editor and its fonts are drawn
    # smaller, to the share of the screen they take on 3840x2160 at 225%. Before,
    # 150% drew them 36% larger a share of the screen.
    fits = results["fit to the screen"]
    reference = fits["3840x2160 at 225%"]
    assert reference["fit"] == 1.0 and fits["1920x1080 at 100%"]["fit"] == 1.0
    assert fits["1920x1080 at 125%"]["fit"] == 0.904 and fits["1920x1080 at 150%"]["fit"] == 0.747
    for label in ("1920x1080 at 100%", "1920x1080 at 125%", "1920x1080 at 150%"):
        fit = fits[label]
        assert fit["layout share"] <= reference["layout share"] * 1.03, label
        assert fit["font share"] <= reference["font share"] * 1.05, label
    assert fits["1920x1080 at 150%"]["app font"] == round(9.0 * 0.747, 2)  # the Qt controls' font too


def test_default_font_after_a_windows_scale_change(results):
    # v108.152: Windows' default GUI font is made for the DPI signed in with; Qt 5.15
    # converts it with the monitor's current DPI (QTBUG-101951). After 225% -> 100%
    # without signing out, a new start got an 18 pt default font instead of 8 pt.
    fonts = results["stale default font"]
    assert fonts["unchanged since sign-in"]["app font"] == ["MS Shell Dlg 2", 8.0]
    assert not any("since sign-in" in n for n in fonts["unchanged since sign-in"]["notes"])
    assert fonts["225% to 100%"]["app font"] == ["MS Shell Dlg 2", 8.0]
    assert any("was 18 pt, now 8 pt" in n for n in fonts["225% to 100%"]["notes"])
    # then sized like every other font: Display % x the fit to the screen
    assert fonts["225% to 125%"]["app font"][1] == round(8.0 * fonts["225% to 125%"]["size factor"], 2)
    assert fonts["100% to 225%"]["app font"] == ["MS Shell Dlg 2", 8.25]
    # v108.204: Qt 6 starts with another font (Segoe UI 9 pt); the Mapper keeps the one PyQt5 had,
    # in the real font Windows draws "MS Shell Dlg 2" with (Qt 6's DirectWrite finds only real ones).
    assert fonts["Qt 6's own default font"]["app font"] == ["MS Shell Dlg 2", 8.0]
    assert any(
        "as with PyQt5 (Qt gave Segoe UI 9 pt)" in n for n in fonts["Qt 6's own default font"]["notes"]
    )
    assert fonts["Windows draws it in Tahoma"]["app font"] == ["Tahoma", 8.0]
    assert fonts["no answer from Windows"]["app font"] == ["MS Shell Dlg 2", 18.0]
    assert fonts["no answer from Windows"]["notes"] == []


def test_editor_grows_to_its_content_once_shown(results):
    # v108.153: the size measured before the window is shown misses the control
    # heights fitted once it is styled; without a saved position, the content
    # stayed slightly larger than the window until Positions Saved was checked.
    settle = results["settle"]
    # D1's work area (Qt pixels): 2560 x 1400, with an 8 px frame each side
    assert settle["centred"]["before"] == [1130, 640, 300, 120]
    assert settle["centred"]["after"] == [1110, 625, 340, 150]  # still centred
    assert settle["saved position"]["after"] == [100, 200, 340, 150]  # same place
    assert settle["never shrinks"]["after"] == settle["never shrinks"]["before"]
    assert settle["never shrinks"]["grown"] == 0
    assert settle["only as far as the monitor"]["after"] == [8, 625, 2544, 150]
    assert all(settle[k]["grown"] == 1 for k in ("centred", "saved position"))


def test_menu_closes_once_the_mouse_has_left(results):
    # v108.160: Auto-Profiles, Options and Display stay open while the mouse is over the
    # drop-down, its submenu or the menu bar, and close 0.4 s after it has left them.
    auto = results["menu autoclose"]
    away = auto["away"]["steps"]
    assert [step[0] for step in away] == [False, False, False, False, False, True]
    assert away[-1][1] == [False, False] and not auto["away"]["watching"]  # the submenu closes too
    # Away for a moment (crossing a gap) and back: stays open.
    assert not any(step[0] for step in auto["back"]["steps"]) and auto["back"]["watching"]
    # Opened from the keyboard, the mouse never over it: stays open.
    assert not any(step[0] for step in auto["keyboard"]["steps"])
    # Moving along the menu bar to another heading: stays open.
    assert not any(step[0] for step in auto["along the bar"]["steps"])
    assert auto["steps"] == [
        [False, True, None],
        [False, False, None],
        [False, True, 1.0],
        [False, True, 1.0],
        [True, True, 1.0],
    ]


def test_settle_keeps_a_strayed_window_on_its_monitor(results):
    # v108.163: Windows moved the just-shown editor to the 150% monitor and the content
    # grew before it was moved back. Before, the growth was placed on that monitor and
    # the editor stayed there ([200, 100, 340, 150] on DISPLAY1).
    strayed = results["settle while strayed"]
    assert strayed["content grows"] == {"windows says": D2, "rect": [3940, 200, 340, 150], "moved back": 1}
    assert strayed["content the same"] == {"windows says": D2, "rect": [3940, 200, 300, 120], "moved back": 1}


def test_monitor_changes_offer_a_restart(results):
    # v108.163: the Qt factors and the layout are fixed at start-up; a monitor connected
    # later, or one whose resolution or scaling changed, needs a restart.
    change = results["monitor change"]
    for label in ("same monitors", "disconnected: nothing to ask", "taskbar moved: nothing to ask"):
        assert change[label]["asked"] == [False] and change[label]["boxes"] == [], label
    added = change["monitor connected later"]
    assert added["asked"] == [True] and added["restarts"] == 1
    assert added["boxes"] == [
        [
            "question",
            "Monitors Changed",
            ["Display 2 — 1920 × 1080, 100% (connected since the Mapper started)"],
        ]
    ]
    assert change["one monitor, connected later"]["boxes"][0][2] == [
        "Display 1 — 3840 × 2160, 150% (connected since the Mapper started)"
    ]
    assert change["scaling changed"]["boxes"][0][2] == [
        "Display 2 — 1920 × 1080, 125% (was 1920 × 1080, 100%)"
    ]
    # No: not asked again for the same monitors; asked again once they change again.
    declined = change["declined: not asked again"]
    assert declined["asked"] == [True, False] and declined["restarts"] == 0 and len(declined["boxes"]) == 1
    assert change["declined: asked for other monitors"] is True
    # Hidden in the tray: asked once the editor is shown.
    hidden = change["hidden: asked once shown"]
    assert hidden["asked"] == [False] and len(hidden["boxes"]) == 1 and hidden["restarts"] == 1
    assert not hidden["pending"]
    # A screen-added signal: checked once the monitors have been quiet for a moment.
    assert change["signal: not yet"] == 0 and change["screen added signal"]["restarts"] == 1
    # QT_SCREEN_SCALE_FACTORS set by the user: never second-guessed.
    assert change["user's own factors"] == []


def test_refit_uses_the_monitor_windows_reports(results):
    # v108.163: Qt named the 150% monitor; the editor stays on DISPLAY2 and fits its work
    # area (1920 wide, an 8 px frame each side). Before, it was fitted into DISPLAY1.
    refit = results["refit after a drag"]
    assert refit["rect"] == [3848, 200, 1904, 150]
    assert refit["note"] == [rf"Re-fitted the editor to {D2} (scale 1.000): 1904x150"]


def test_profile_buttons_end_where_the_profile_box_ends(results):
    lined = results["profile buttons"]
    tight = lined["tight row"]  # v108.206: nobody cut short while the room holds them all
    assert all(w >= n for w, n in zip(tight["widths"], tight["needs"])) and tight["ends"] == 560
    target, each = lined["widths"]
    assert target == round(2 * (1000 - 3 * 8) / 5) == 390  # Target as wide as before
    assert each == 126 and target + 3 * (8 + each) == 1000 - 200 - 8  # Load ends with the name box
    assert lined["compact"] == [120, (700 - 150 - 4 * 6 - 120) // 3]  # Target keeps its text width
    # v108.193: the row starts where Profile: starts (24) and ends where the selector ends (1060).
    # v108.197: no camera button: Save/Reload, Save as and Load share the room up to the
    # selector's end, each at least its text's width.
    row = lined["target row"]
    target = round(2 * (1036 - 3 * 8) / 5)
    assert row[0] == [0, 0, target] and lined["target row parents"] and len(row) == 4
    assert row[1][1] == 2  # 48 px buttons centred in the 52 px row
    room = 1036 - target - 3 * 8
    widths = [r[2] for r in row[1:4]]
    assert sum(widths) == room and row[3][0] + row[3][2] == 1036  # Load ends where the selector ends
    assert all(w >= h for w, h in zip(widths, lined["hints"])) and max(widths) - min(widths) <= 2
    assert [r[0] for r in row[1:4]] == [
        target + 8,
        target + 16 + widths[0],
        target + 24 + widths[0] + widths[1],
    ]
    long = lined["long save"]
    assert long[1][1] == lined["long hint"]  # Save/Reload gets its text's width
    assert long[2][1] >= lined["hints"][1] and long[3][1] >= lined["hints"][2]
    assert long[3][0] + long[3][1] == 1036
    wider = lined["wider selector"]
    assert wider[3][0] + wider[3][1] == 1036  # the selector grew: Load still ends with it
    width, hint, _load_x = lined["compact row"]
    assert width == hint and lined["compact load right"] == 1036
    minimum, controls = lined["minimum"]
    assert minimum == controls


def test_button_row_is_justified_with_the_profile_row(results):
    lined = results["profile buttons"]
    first, second = lined["button widths"]
    row = lined["button row"]
    # From Profile:'s left edge (24, the row being at 12) to the selector's right edge (1060).
    assert row[0] == [24 - 12, first] and row[2][1] == second  # the buttons keep their own width
    assert row[3][0] + row[3][1] == 1060 - 12
    assert abs(row[1][1] - row[3][1]) <= 1  # the comments share the rest
    assert row[1][0] == row[0][0] + first + 12 and row[2][0] == row[1][0] + row[1][1] + 12
    # Not laid out yet: the row's own ends.
    assert lined["not laid out"] == [0, 1200]


def test_taskbar_restore_and_exit_launches(results):
    # v108.165: the taskbar's Restore SpaceNavigator Mapper (--restore) and a second start
    # bring the running copy forward without a message box; Exit (--exit) asks it to exit
    # and starts nothing, running or not.
    launches = results["taskbar launches"]
    for label in ("restore, running", "second start, running"):
        assert launches[label] == {
            "requests": ["restore"],
            "posted": ["restore"],
            "asked": [],
            "boxes": [],
            "code": 0,
        }, label
    assert launches["second start, window not found"]["boxes"] == ["SpaceNavigator Mapper — already running"]
    for label in ("exit, running", "exit, none running"):
        assert launches[label]["requests"] == ["exit"] and launches[label]["code"] == 0, label
        assert launches[label]["boxes"] == [] and launches[label]["asked"] == [], label
    # The running copy answers the exit message by exiting as Options > Exit does.
    assert launches["exit message"] == [True, 0] and launches["exited"] == [True]
    restore_id, exit_id = launches["message ids"]
    assert restore_id != exit_id


def test_another_version_running_is_not_shown_quietly(results):
    # v108.168: a start of this version found another one running. Since v108.165 it
    # quietly showed the old copy, so the new version seemed to have none of its changes.
    launches = results["taskbar launches"]
    question = "SpaceNavigator Mapper v108.164 is already running (perhaps hidden in the notification area)."
    kept = launches["older running, kept"]  # No: the old copy is shown
    assert kept["asked"] == [question] and kept["posted"] == ["restore"] and kept["code"] == 0
    replaced = launches["older running, replaced"]  # Yes: it exits and this one starts
    assert replaced["posted"] == ["exit"] and replaced["code"] == "started" and replaced["boxes"] == []
    stuck = launches["older running, does not exit"]  # a copy from before v108.165 ignores Exit
    assert stuck["asked"] == [
        "An older SpaceNavigator Mapper is already running (perhaps hidden in the notification area)."
    ]
    assert stuck["boxes"] == ["SpaceNavigator Mapper — another version is running"] and stuck["code"] == 0
    # The taskbar's Restore shows the running copy, whichever version it is.
    assert launches["older running, taskbar restore"]["asked"] == []
    assert launches["version numbers"] == [108168, "v108.164", 0, ""]
    assert launches["three-part versions"] == [
        1000000,
        1000001,
        1002003,
        108221,
        "v1.0.0",
        "v1.2.3",
        "v108.221",
        0,
        0,
        0,
    ]


def test_button_comments_as_wide_as_an_axis_comment(results):
    # v108.173: Button 1 and 2's comment boxes take an axis bind comment's width when it
    # is laid out (and again whenever it changes size); they still scroll long comments.
    match = results["match width"]
    assert match["after"] == [[263, 263], [263, 263]] and match["again"] is False
    assert match["scrolls"] is True


def test_keys_to_a_program_running_as_administrator(results):
    # v108.174: Windows blocks keys from a program that is not running as administrator to
    # one that is. The Mapper says so when it sends keys to one (the tray once a program a
    # session), asks when one is picked as target, and restarts as administrator.
    e = results["elevation"]
    assert [e["no keys sent"], e["output off"], e["admin program"], e["again"]] == [False, False, True, True]
    assert [e["plain program"], e["cannot tell"]] == [False, False]  # never without reason
    assert e["tray"] == [
        "admin_game.exe runs as administrator, so Windows blocks the Mapper's keys. "
        "Exit the Mapper, start it again and allow Windows' prompt."
    ]
    assert e["status"].startswith("⚠ admin_game.exe runs as administrator")
    assert e["asked"] == ["Program Running as Administrator"] * 2 and e["restarts"] == [True]
    assert e["plain target asks"] is False
    assert e["as administrator"] == [False, False]  # running as administrator: nothing to say
    # v108.206: no Options item; a start that declined Windows' prompt says so in the status bar.
    assert e["guard"] == "ElevationGuard"
    assert e["declined status"].startswith("⚠ Not running as administrator: the Windows prompt was declined")
    # Windows' prompt accepted: this copy closes for the new one; declined: nothing changes.
    assert e["restart"]["accepted"][:2] == [True, "runas"] and e["closed"] == ["Restart as Administrator"]
    assert e["restart"]["declined"] == [
        False,
        "runas",
        "Not restarted as administrator: the Windows prompt was declined.",
    ]


def test_rebound_is_set_from_the_bind_buttons_menu(results):
    # v108.177: the rebound settle guard, per bind, in the Bind button's right-click menu: for a
    # Tick bind and a bind with NoBack on, kept in the profile for the binds that use it.
    # v108.178: named Rebound (it was Settle in the v108.177 test), ghosted (disabled) for a bind
    # with no use for it. v108.179: off until a time is chosen (150 ms in the earlier tests).
    s = results["bind rebound"]
    assert s["choices"] == [
        "Off",
        "50 ms",
        "100 ms",
        "150 ms",
        "200 ms",
        "250 ms",
        "300 ms",
        "400 ms",
        "500 ms",
    ]
    assert s["hold without noback"] == ["Rebound: Off", False, ["Off"]]
    assert s["tick"] == ["Rebound: Off", True, ["Off"]]
    # v108.178: the menu stays open, so it is brought up to date in place: NoBack clicked
    # (Rebound is no longer ghosted), then 250 ms (the line and the check mark follow).
    assert s["hold with noback"] == ["Rebound: Off", True, ["Off"]]
    assert s["same menu after 250 ms"] == ["Rebound: 250 ms", True, ["250 ms"]]
    assert s["after choosing"] == [
        ["Rebound: 250 ms", True, ["250 ms"]],
        ["Rebound: 150 ms", True, ["150 ms"]],
    ]
    assert s["off again"] == ["Rebound: Off", True, ["Off"]]
    # v108.211: Pass Wait joins the menu of a bind that is not a Tick.
    assert s["tips"] == [
        [
            "Rebound: 250 ms (quiet through the spring's rebound)",
            "Right-click: Bind Enabled, NoBack, Rebound, Pass Wait, Copy, Paste, Edit macro, Reset axis",
        ],
        ["Right-click: Bind Enabled, NoBack, Rebound, Pass Wait, Copy, Paste, Edit macro, Reset axis"],
        ["Rebound: Off", "Right-click: Bind Enabled, Rebound, Copy, Paste, Edit macro, Reset axis"],
    ]
    assert s["menu tips"] == [
        "Rebound (the rebound settle guard)",
        "Rebound is for a Tick bind and for a bind with NoBack on",
        "Rebound is off for this bind",
    ]
    assert s["recommended"] == ["150 ms"]
    # Saved for the binds that use it; a profile without it (from before v108.177, or a bind
    # that had no use for it) and a new bind have it off.
    assert s["saved"] == [250, None, 0, 150, 100] and s["loaded"] == [250, 0, 0, 150, 100]
    assert s["older profile"] == [0, 0] and s["new bind"] == 0
    # v108.178: the bouncing dot at the end of the button, on the side(s) Rebound works:
    # POS + NoBack: right; no Rebound: none; Tick with Rebound off: none; FULL Tick: both; NEG: left.
    assert s["dots"] == [["+", True], None, ["", False], ["+-", True], ["-", True], None]
    # v108.180: a button with the dot keeps blank space at both sides of its label (the label
    # stays centred), enough for the dot and its gap; the others are as they were.
    space = s["side space"]
    assert space[0] == space[3] == space[4] > 0 and space[1] == space[2] == space[5] == 0
    assert s["room for the dot"] == [True, True, True]
    assert s["wider by"] == 2 * space[0]


def test_rebound_off_recommends_a_starting_point_at_once(results):
    # v108.179: with the pointer on "Rebound: Off" a tip recommending 150 ms comes up at once
    # (no hover wait), only where Rebound applies and is off. It leaves like any tip, when the
    # pointer moves on to the times.
    s = results["bind rebound"]
    assert s["popup, no use for it"] is None  # ghosted: nothing to recommend
    assert s["popup, off"] == "Rebound is off for this bind" and s["popup beside the menu"]
    assert s["popup, time chosen"] is None


def test_rebound_dot_bounces_and_comes_to_rest(results):
    # v108.178: like a ball let go. v108.179: a dot bouncing up and down at the end of the button
    # (an upright line moving sideways before): it starts at the top, touches the bottom four
    # times, bounces lower each time, rests at the bottom and fades; at rest with the pointer away.
    dot = results["rebound dot"]
    assert dot["attribute"] and dot["sides"] == "+-"
    assert dot["at rest"] == [0.0, 170]
    assert dot["starts at the top"] == 1.0
    assert dot["touches the bottom"] == [0.0, 0.0, 0.0, 0.0]
    heights = dot["bounce heights"]
    assert heights == sorted(heights, reverse=True) and 0 < heights[-1] < heights[0] < 1
    assert dot["rests at the bottom"] and dot["fades at rest"]
    assert dot["up and down only"] == [True, True]
    assert dot["ends"][0] > 100 and dot["ends"][1] < 20  # the right end and the left end of a 120 px button
    assert dot["inside the button"] and dot["no side"] == []


def test_a_click_on_a_setting_leaves_the_drop_down_open(results):
    # v108.178: Qt closes a menu on every click. A click on a setting (an item with a check
    # mark) is taken before the menu sees it: the setting changes and the menu stays, and is
    # brought up to date. Everything else is left to the menu, which closes: a command, an item
    # that opens a window (marked), a ghosted item, a submenu's heading, the right button.
    m = results["menus stay open"]
    assert m["watched"] == [True, True]  # the submenu too
    assert m["setting"] == [True, True, ["menu"]]
    assert m["setting again"] == [True, False]
    assert not any(m["others"].values()), m["others"]
    assert m["untouched"] == [False, False, False]
    # A Bind button's menu closes like the menu bar's: not before the mouse has been over it
    # (it opens beside the button), then 0.4 s after the mouse has left it.
    assert m["popup"] == [[False, True], [False, True], [False, True], [False, True], [True, False]]


def test_tips_are_shown_in_the_mappers_own_window(results):
    # v108.178: white on black, in the drop-downs' font, wrapped at the comment box's width, at
    # the edge of what they explain (never under the pointer) and inside the window.
    t = results["tips"]
    assert t["nothing to show"] is False and t["handled"] is True  # Qt's own tip is not shown as well
    assert t["text"] == "Save these settings as a new profile." and t["visible"]
    assert t["font"] == 11.0
    assert t["beside the button"] == [6, 0]  # after its right edge, level with its top
    assert t["again is the same tip"] == [True, True]
    assert t["stays while over the button"] is True
    assert t["leaves with the pointer"] == [False, True]  # ... and the next tip may come up quickly
    assert t["leaves on a key"] == [False, True]
    assert t["wrapped"] == [True, 300, 300] and t["inside the window"]
    assert t["menu"][0] == "tuple"
    assert t["show time"] == [10000, 14000]


def test_a_bind_is_copied_and_pasted_with_all_its_settings_and_its_comment(results):
    # v108.181: Copy and Paste on a Bind button's right-click menu. Copy takes everything that
    # makes the bind what it is, and its comment; Paste puts it into any bind, of any axis.
    c = results["bind copy and paste"]
    assert c["menu"] == [
        "Bind Enabled",
        "NoBack",
        "Rebound: Off",
        "Pass Wait: Off",  # v108.211
        "Copy",
        "Paste",
        "Undo Paste",
        "Edit macro…",
        "Reset Z axis",
    ]
    # Nothing copied yet: Paste is ghosted and says why.
    assert c["paste before a copy"] is False and c["paste tip before"] == "Nothing copied yet"
    assert c["copied"] == [
        "Z Bind #2",
        "Copied Z Bind #2. Right-click a bind > Paste.",
        0,
    ]  # copying edits nothing
    assert c["paste after a copy"] == [True, True]  # its tip names the bind it was copied from
    # The bind pasted into was holding its key: released first, and it starts from rest.
    assert c["released"] == [[["q"], False]]
    assert c["pasted"] == {
        "direction": "Plus",
        "combo": ["ctrl", "c"],  # as copied: the source was changed afterwards
        "mode": "Press/Repeat",
        "min": 37,
        "max": 66,
        "repeat_ms": 140,
        "tap_ms": 45,
        "comment": "crouch",
        "noback_plus": True,
        "noback_minus": False,  # the bind's own NoBack - is replaced too
        "settle_ms": 250,
        "dead": 12,
    }
    assert c["state"] == [False, "crouch", "CTRL+C"]
    assert c["quick bind shows it"] == ["Plus", "Press/Repeat"]  # it was the selected bind
    assert c["said"] == "Pasted Z Bind #2 into X Bind #4. Undo Paste takes it back."
    assert c["edits"] == 1  # a paste is a change to the profile (Auto Load offers Manual On)
    assert c["other binds untouched"] and c["again"]
    assert c["tips"] == [
        "Right-click: Bind Enabled, NoBack, Rebound, Pass Wait, Copy, Paste, Edit macro, Reset axis"
    ]
    assert c["after clear"] == [False, False]


def test_a_paste_can_be_undone(results):
    # v108.182: Undo Paste on any Bind button's menu takes the last paste back: the bind it went
    # into is as it was, comment included, and at rest. One step, once.
    c = results["bind copy and paste"]
    assert c["undo before a paste"] == [False, "Nothing to undo"]
    assert c["undo after a paste"] == [True, True]  # its tip names the bind: "X Bind #4"
    assert c["undone"] == [True, "lean left", "Q"]
    assert c["undone, at rest"] is False
    assert c["said after undo"] == "Paste undone: X Bind #4 is as it was."
    assert c["edits after undo"] == 2  # the undo is a change to the profile too
    assert c["undo once only"] == [False, False]
    # Loading that axis from a profile, or resetting it, leaves nothing to undo (another axis
    # being loaded does not matter).
    assert c["forgotten on load"] == ["X Bind #1", ""]
    assert c["forgotten on reset"] == ""


def test_a_bind_is_switched_off_and_on_from_its_menu(results):
    # v108.183: Bind Enabled, a check mark at the top of a Bind button's menu. Unticked, the
    # bind is switched off: it keeps its settings and its comment, sends nothing, shows ghosted
    # without its lines and dot; ticked again it is as before.
    e = results["bind enabled"]
    assert e["menu"][0] == "Bind Enabled" and e["ticked"] and e["checkable"]
    assert e["on"] == ["bound", "C", [True, True, True]]  # Bind Dir line, NoBack line, Rebound dot
    assert e["released"] == [[["c"], False]]  # it was holding its key: let go at once
    assert e["off"] == ["ghosted", "C", [False, False, False]]
    assert e["unticked in the same menu"] is False  # the menu stays open and shows it
    assert e["said off"] == "Z Bind #2 is switched off: it sends nothing."
    assert e["tip off"] == [
        "Z axis, Bind #2: POS (+)",
        "Switched off: sends nothing (right-click > Bind Enabled)",
    ]
    assert e["sent while off"] == []
    assert e["selected while off"] == "selected, ghosted"
    # Only a bind that is off says so in the profile; a profile from before has every bind on.
    assert e["saved"] == [None, False, None] and e["loaded"] == [True, False, True]
    assert e["keeps its settings"] == [["c"], "Hold", 37, "crouch", 150]
    assert e["older profile"] is True
    assert e["pasted"] is False  # Copy and Paste carry it
    assert e["menu shows it off"] is False
    assert e["on again"] == [["bound", "C", [True, True, True]], True, "Z Bind #2 is on.", None]
    assert e["edits"] == 3  # off, the paste, on: each a change to the profile
    assert e["after reset"] is True


def test_the_border_blinks_whenever_no_keys_are_sent_green_for_the_axis_moved_most(results):
    # v108.184: the panel border blinked only with the Target off, so never in Manual On, where
    # the Target is always on. It blinks whenever the axis moves and no keys are being sent: the
    # Mapper itself in front (it never types into itself) or the Target off. The axis moved the
    # most blinks green, the others blue.
    b = results["border blink"]
    assert b["manual on, mapper in front"] == [True, ["#22c55e", "#86efac"]]  # green: moved the most
    assert b["another axis, moved less"] == [True, ["#60a5fa", "#93c5fd"]]  # blue
    assert b["keys being sent"] == [False, [None, None]]  # the game in front: no blink
    assert b["target off"] == [True, ["#22c55e", "#86efac"]]  # as before, and green for the most moved
    assert b["inside the dead zone"] == [False, [None, None]]
    # The most moved: the largest beyond its own dead zone; none at rest or inside the dead zones.
    assert b["moved most"] == [None, "Y", None, "X"]
    # The Bind button's own blink, when its band is reached, follows the same rule.
    assert b["bind blink"] == [True, True]


def test_a_bind_buttons_tip_names_the_axis_and_the_direction(results):
    # v108.184: the top line of the tip, kept up to date with the Bind Dir.
    assert results["border blink"]["tip top lines"] == [
        "Z axis, Bind #3: [None]",
        "Z axis, Bind #3: POS (+)",
        "Z axis, Bind #3: NEG (-)",
        "Z axis, Bind #3: Full",
    ]


def test_a_bind_button_blinks_with_the_border_and_does_not_flicker(results):
    # v108.185: a Bind button whose band is reached while no keys are being sent was greyed on
    # every tick and restored by a timer 120 ms later, so it flickered some sixty times a second
    # for as long as the band was held (in Manual On too since v108.184). It blinks grey in step
    # with the panel's border instead.
    b = results["border blink"]
    assert b["blinks with the border"] == [[True, False], [False, False], [True, False]]
    assert b["style changes in half a second"] == 3  # with the border's timer; some thirty before
    assert b["blinking"] == [0]
    assert b["both in their bands"] == [[0, 1], [True, True]]
    assert b["one band left"] == [[0], [True, False]]  # its own style again at once
    assert b["keys being sent again"] == [[], [True, True]]


def test_reset_gives_each_bind_its_dzone_back(results):
    # v108.185: Reset set the axis's dead zone but left each bind the DZone it had. A bind with
    # DZone 0% stayed at 0% and, reset to Full with Min 0%, was reached with the puck at rest:
    # with a key picked, its button blinked at once (and its key would have been held all the time).
    b = results["border blink"]
    assert b["DZone after reset"] == [5]
    assert b["at rest after reset"] == [0, [], False]  # nothing reached, nothing blinking


def test_a_paused_axis_history_view_outlives_the_rolling_window(results):
    # v108.186: Pause froze only the clock; the view still read the live history, whose rolling
    # 30 s window kept trimming, so a paused view drained away from the left in ~20 s (with 10 s
    # shown). Pause now freezes a copy: the view holds for as long as needed, the summary and
    # Save as CSV read the same frozen view, and Resume returns to live.
    # v108.187: 10 s are kept (30 before) and 5 shown; the scroll bar goes back over the rest.
    h = results["history pause"]
    assert h["taps before pause"] == 3  # of the four taps in 12 s, the first is older than 10 s
    assert h["paused view"] == [True, 1]  # the 5 s in view at the pause hold the last tap
    assert h["scrolled back"] == [5.0, 2, 3]  # 5 s back: the two taps before; the capture has all 3
    assert h["live rolled on"] == [0, True]  # half a minute later the live window has none left
    assert h["paused view unchanged"] is True
    assert h["summary still has the taps"] is True
    assert h["resume returns to live"] == [0, True]


def test_axis_history_attaches_on_the_monitor_windows_names(results):
    # v108.189: the editor is on the second monitor, and Qt names the first (it can, with
    # monitors at different scale factors). Opening Axis History attached moves the editor to
    # the top left of the monitor Windows has it on; before, Qt was asked, and the editor went
    # to the top left of the other monitor.
    h = results["history monitor"]
    assert (h["qt names"], h["screen"]) == ("\\\\.\\DISPLAY1", "\\\\.\\DISPLAY2")
    assert h["editor"] == [3840 - 7, 0, 300, 400]  # the second monitor starts at x=3840
    x, y, width, _height = h["history"]
    assert x > h["editor"][0] and y == 0 and x + width <= 3840 + 1920 + 16
    assert h["notes"] == ["Axis History attached on \\\\.\\DISPLAY2: editor moved from 4340,200 to 3833,0"]
    assert h["editor back"] is True  # closing puts it back


def test_pyqt6_monitors_keep_their_windows_names(results):
    # v108.204: Qt 6.4+ names a screen by its monitor ("DELL P2418HT", "DELL P2418HT (2)"); the
    # Mapper still knows it as Windows does, by its top-left corner, so saved positions, Positions
    # Saved and the capture monitor of v108.203's files keep working.
    qt6 = results["qt6"]
    assert qt6["names"] == [D1, D2]
    assert qt6["record"] == D2 and qt6["found by name"] == [True, True]
    assert qt6["after a move"] == D2


def test_pyqt6_gets_the_factors_as_a_list_in_its_order(results):
    # v108.204: Qt 6 matches "name=factor" with its own names, so the factors go as a plain list,
    # the primary monitor first (Qt's order), even when Windows lists another one first.
    factors = results["qt6"]["factors"]
    assert factors["to Qt"] == "2.0400;1.0000" and "=" not in factors["to Qt"]
    assert factors["named, for the log"] == rf"{D1}=2.0400;{D2}=1.0000"
    assert results["qt6"]["factors as handed"] == []
    assert results["qt6"]["factors not as handed"] == [
        f"Monitor scaling: Qt draws {D1} at 1.5000, not 2.0400"
    ]


def test_pyqt6_dpi_awareness_and_enums(results):
    qt6 = results["qt6"]
    # Per-monitor v2, as Qt 6 would ask for it, set before the monitors are measured.
    assert qt6["awareness"] == ["per-monitor v2", [["SetProcessDpiAwarenessContext", -4]]]
    # drawText's int: AlignLeft 0x1 | AlignVCenter 0x80 | TextSingleLine 0x100 (two kinds PyQt6 cannot OR).
    assert qt6["flags"] == 0x181
    # A mouse event's position() / globalPosition(); a context-menu event's pos() / globalPos().
    assert qt6["points"] == [[3, 4], [30, 40], [5, 6], [50, 60]] and qt6["no point"] is None


def test_pass_wait_is_set_from_the_bind_buttons_menu(results):
    # v108.211: Pass Wait, a submenu of times on the Bind button's right-click menu, off until one
    # is chosen; ghosted for a Tick and for a bind without a Bind Dir; saved with the profile
    # (left out when off), loaded again, and off for a profile from before it.
    p = results["bind pass wait"]
    assert p["choices"] == ["Off", "50 ms", "80 ms", "100 ms", "150 ms", "200 ms", "300 ms"]
    assert p["hold"] == ["Pass Wait: Off", True, ["Off"]]
    assert p["tick"] == ["Pass Wait: Off", False, ["Off"]]
    assert p["no bind dir"] == ["Pass Wait: Off", False, ["Off"]]
    assert p["menu tips"][0].startswith("Pass Wait is off for this bind")
    assert "not for a Tick" in p["menu tips"][1] and "Bind Dir first" in p["menu tips"][2]
    assert p["recommended"] == ["100 ms"]
    assert p["after 100 ms"] == ["Pass Wait: 100 ms", True, ["100 ms"]]
    assert p["tip line"] == ["Pass Wait: 100 ms (sends nothing when a push reaches a higher bind first)"]
    assert p["saved"] == [100, None, None]
    assert p["loaded"] == [100, 0, 0]
    assert p["older profile"] == 0
    assert p["off again"] == [["Pass Wait: Off", True, ["Off"]], False]
