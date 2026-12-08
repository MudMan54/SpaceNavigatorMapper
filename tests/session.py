"""Drive one scripted Mapper session under tests/fakeqt.py; write checkpoints as JSON.

    python tests/session.py package <repo root>                      out.json [script] [sandbox root]
    python tests/session.py single  <SpaceNavigator_Mapper_..._Complete.py> out.json [script] [sandbox root]

script: full (default), restart, restart_tray, tray_exit, fresh, tray, switch, v187, v189,
v189_again (the next start in the sandbox v189 left), v190.

The whole app starts through bootstrap.launch() with a seeded configs/
folder, then the script clicks, types and moves the axes. Every checkpoint
records what a user could see (widget tree, menus, status bar, tray), the
effects (keys sent, HID reports, dialogs, processes, registry writes), the
configs/ files and any exception that escaped a Qt callback.

Runs in its own interpreter, because the fakes patch PyQt6, ctypes, time and
sys.platform. Sandbox paths and the launcher name are replaced by <SBX> and
<ENTRY> so runs of different builds can be compared.
"""

import json
import os
import re
import shutil
import sys
import traceback

KIND, SRC, OUT = sys.argv[1:4]
SCRIPT = sys.argv[4] if len(sys.argv) > 4 else "full"
import tempfile  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fakeqt  # noqa: E402

SBX_ROOT = sys.argv[5] if len(sys.argv) > 5 else os.path.join(tempfile.gettempdir(), "spnav_sbx")
# "<script>_again": the next start in the sandbox <script> left (its configs/ as it exited).
AGAIN = SCRIPT.endswith("_again")
SBX = os.path.join(SBX_ROOT, f"{KIND}_{SCRIPT[:-6] if AGAIN else SCRIPT}")
# v108.203: the profiles and settings are in Documents\SpaceNavigator Mapper\config (the sandbox's
# Documents); before, in configs/ beside the launcher (OLD: the "v203" script seeds that one).
DOCS = os.path.join(SBX, "Documents")
CFG = os.path.join(DOCS, "SpaceNavigator Mapper", "config")
OLD = os.path.join(SBX, "configs")
os.environ["SPNAV_DOCUMENTS_DIR"] = DOCS
if AGAIN:
    shutil.rmtree(SBX + "/spnav_mapper", ignore_errors=True)
else:
    shutil.rmtree(SBX, ignore_errors=True)
    os.makedirs(OLD if SCRIPT == "v203" else CFG)
    os.makedirs(SBX + "/logs")
os.environ["LOCALAPPDATA"] = SBX + "/logs"
for k in ("QT_SCREEN_SCALE_FACTORS", "SPNAV_AUTO_SCREEN_FACTORS", "SPNAV_UI_SCALE"):
    os.environ.pop(k, None)

if KIND == "single":
    entry = os.path.join(SBX, "SpaceNavigator_Mapper.py")
    shutil.copy(SRC, entry)
else:
    shutil.copytree(os.path.join(SRC, "spnav_mapper"), os.path.join(SBX, "spnav_mapper"))
    entry = os.path.join(SBX, "main.py")
    shutil.copy(os.path.join(SRC, "main.py"), entry)


def bind(direction=None, combo=None, mode="Hold", lo=0, hi=100, comment="", dead=5):
    return {
        "direction": direction,
        "combo": combo,
        "mode": mode,
        "min": lo,
        "max": hi,
        "comment": comment,
        "dead": dead,
    }


EMPTY = bind()


def axis(binds, plus=False, minus=False, selected=0):
    # An old (v108.137 and earlier) profile: NoBack + / NoBack - for the whole
    # axis side; loading gives each bind on that side its own NoBack.
    binds = binds + [EMPTY] * (6 - len(binds))
    return {"dead": 5, "selected": selected, "binds": binds, "suppress_plus": plus, "suppress_minus": minus}


PROFILE = {
    "axes": {
        "X": axis(
            [
                bind("Plus", ["a"], "Press/Release", 10, 40, "A tap"),
                bind("Plus", ["b"], "Press/Release", 40, 100, "B tap"),
                bind("Minus", ["c"], "Hold", 10, 100, "C hold"),
            ],
            plus=True,
        ),
        "Y": axis([bind("Full", ["ctrl", "d"], "Press/Repeat", 20, 100, "repeat")]),
        "Z": axis(
            [
                bind("Plus", ["e"], "Hold", 10, 40, "E"),
                bind("Plus", ["f"], "Tick", 60, 100, "tick"),
                bind("Minus", ["g"], "Release-only", 30, 100, "rel"),
            ],
            plus=True,
            minus=True,
            selected=1,
        ),
        "Rx": axis([]),
        "Ry": axis([bind("Minus", ["space"], "Hold", 15, 100, "jump")]),
        "Rz": axis([]),
    },
    "target": None,
    "quick_key1": ["ctrl", "s"],
    "quick_key2": ["f5"],
    "led_on": False,
    "hys_pct": 3,
    "min_hold_ms": 60,
    "hold_ignore_max": True,
    "tap_down_ms": 45,
    "auto_mode": False,
    "auto_select_mode": "Manual On",
    "version": "v108.117",
    "comment1": "Save game",
    "comment2": "Quick load",
    "target_exe": "",
    "target_file_description": "",
    "target_product_name": "",
    "target_app_name": "",
}


SEED = OLD if SCRIPT == "v203" else CFG  # v108.203: "v203" seeds the old configs folder


def _seed():
    with open(SEED + "/game.json", "w", encoding="utf-8") as f:
        json.dump(PROFILE, f, indent=2)
    with open(SEED + "/last_path.txt", "w", encoding="utf-8") as f:
        f.write(SEED + "/game.json")
    NOTES = json.loads(json.dumps(PROFILE))
    NOTES["axes"]["X"] = axis([bind("Plus", ["n"], "Hold", 10, 100, "N")])
    NOTES["comment1"] = "Notes profile"
    NOTES["target_exe"] = "C:/Tools/notes.exe"
    with open(SEED + "/notes.json", "w", encoding="utf-8") as f:
        json.dump(NOTES, f, indent=2)
    with open(SEED + "/auto_profiles.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "groups": [
                    {
                        "name": "Game",
                        "enabled": True,
                        "match": {"exe": ["game.exe"]},
                        "profiles": [{"path": "game.json", "priority": 0, "enabled": True}],
                    },
                    {
                        "name": "Notes",
                        "enabled": True,
                        "match": {"exe": ["notes.exe"]},
                        "profiles": [{"path": "notes.json", "priority": 0, "enabled": True}],
                    },
                ]
            },
            f,
            indent=2,
        )
    with open(SEED + "/window_state.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "version": 5,
                "views": {
                    "full": {
                        "screen_name": r"\\.\DISPLAY1",
                        "serial": "",
                        "screen_geometry": {"x": 0, "y": 0, "w": 2560, "h": 1440},
                        "relative_x": 300,
                        "relative_y": 200,
                        "x": 300,
                        "y": 200,
                        "w": 500,
                        "h": 200,
                    }
                },
            },
            f,
        )


if SCRIPT != "fresh" and not AGAIN:
    _seed()
if SCRIPT == "v203":
    # Before v108.203: the profiles beside the Mapper; last_path.txt and a rule with full paths.
    with open(OLD + "/auto_profiles.json", encoding="utf-8") as f:
        RULES = json.load(f)
    RULES["groups"][1]["profiles"][0]["path"] = OLD + "/notes.json"
    with open(OLD + "/auto_profiles.json", "w", encoding="utf-8") as f:
        json.dump(RULES, f, indent=2)
    os.makedirs(OLD + "/backups")
    with open(OLD + "/backups/game_2026-11-01_10-00-00_1.json", "w", encoding="utf-8") as f:
        json.dump(PROFILE, f)

env = fakeqt.install()
env.win32.windows = [
    (0x5001, "My Game", 777, "C:/Games/MyGame/game.exe"),
    (0x5002, "Notes", 778, "C:/Tools/notes.exe"),
]
env.win32.foreground = 0x5001
CHECKPOINTS = []
_seen = [0]


def named(text):
    """A text with the sandbox's folders named: <CFG> the config folder, <SBX> the rest."""
    text = text.replace(CFG, "<CFG>").replace(CFG.replace("/", "\\\\"), "<CFG>")
    return text.replace(SBX, "<SBX>")


def configs_listing():
    out = {}
    for root, _dirs, files in os.walk(CFG):
        for name in sorted(files):
            path = os.path.join(root, name)
            rel = os.path.relpath(path, CFG)
            rel = re.sub(r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_\d+", "<stamp>", rel)
            try:
                text = open(path, encoding="utf-8").read()
            except UnicodeDecodeError:
                text = "<binary>"
            out[rel] = out.get(rel, []) + [named(text)]
    return out


def checkpoint(label):
    win = env.main_window()
    effects = env.effects[_seen[0] :]
    _seen[0] = len(env.effects)
    CHECKPOINTS.append(
        {
            "label": label,
            "snapshot": fakeqt.snapshot(win),
            "effects": [list(map(lambda v: named(v) if isinstance(v, str) else v, e)) for e in effects],
            "errors": list(env.errors),
            "configs": configs_listing(),
            "attrs": probe(win),
        }
    )
    env.errors.clear()


def probe(win):
    """App state that drives behaviour but is not a widget property."""
    if win is None:
        return None
    out = {}
    for k in (
        "activated",
        "target_hwnd",
        "profile_path",
        "hys_pct",
        "min_hold_ms",
        "hold_ignore_max",
        "tap_down_ms",
        "quick_key1",
        "quick_key2",
    ):
        v = getattr(win, k, "<missing>")
        out[k] = named(v) if isinstance(v, str) else repr(v)
    label, axes = getattr(win, "lbl3", None), getattr(win, "axes", {})
    if label is not None and axes:
        comment = next(iter(axes.values())).slot_comments[0]
        out["version_label"] = {
            "points": label.font().pointSizeF(),
            "comment_points": comment.font().pointSizeF(),
            "right_aligned": bool(label.alignment() & fakeqt.Qt.AlignmentFlag.AlignRight),
        }
    axes = getattr(win, "axes", {})
    out["axes"] = {n: json.loads(json.dumps(p.get_config(), default=repr)) for n, p in axes.items()}
    # The lines on each Bind button, as the side(s) they sweep to: white
    # NoBack along the bottom (v108.139), green Bind Dir along the top (v108.140).
    for key, attribute in (("noback_lines", "_noback_glow"), ("dir_lines", "_dir_line")):
        lines = {}
        for n, p in axes.items():
            row = []
            for btn in getattr(p, "slot_btns", ()):
                line = getattr(btn, attribute, None)
                shown = line is not None and line._wanted and hasattr(line, "sides")
                row.append(line.sides() if shown else "")
            lines[n] = row
        out[key] = lines
    if getattr(win, "_menu_check", None):
        out["menu_check"] = win._menu_check
    if getattr(win, "_edit_probe", None):
        out["edit_probe"] = win._edit_probe
    if getattr(win, "_menu_tips_check", None):
        out["menu_tips_check"] = win._menu_tips_check
    if getattr(win, "_noback_follow", None):
        out["noback_follow"] = win._noback_follow
    # v108.161: the NoBack items of the last Bind button menu opened (text, enabled, checked)
    menu = getattr(axes.get("X"), "_bind_menu", None) if axes else None
    if menu is not None:
        out["bind_menu"] = [
            [a.text(), a.isEnabled(), a.isChecked()] for a in menu.actions() if a.text().startswith("NoBack")
        ]
        # v108.217: the border of the menu and of its submenus (Rebound, Pass Wait)
        out["bind_menu_borders"] = [menu.styleSheet()] + [
            a.menu().styleSheet() for a in menu.actions() if a.menu() is not None
        ]
    pdf = getattr(win, "_readme_pdf", None)
    if pdf:  # v108.145: the README PDF the title's right-click opened
        with open(pdf, "rb") as stream:
            data = stream.read()
        out["readme_pdf"] = {
            "path": pdf.replace(SBX, "<SBX>"),
            "size": len(data),
            "pdf": data[:5] == b"%PDF-",
        }
    # v108.151: no maximize ("full window") button
    out["maximize_button"] = bool(win.windowFlags() & fakeqt.Qt.WindowType.WindowMaximizeButtonHint)
    out["comment1"] = win.comment1.text()
    switch = getattr(win, "_switch_probe", None)
    if switch is not None:  # v108.147: Switch to… opened with the Mapper in front
        out["switch_to"] = switch
    history_window = getattr(win, "_axis_history_window", None)
    out["app_font"] = round(fakeqt.QCoreApplication._app_font.pointSizeF(), 2)
    x_panel = (getattr(win, "axes", None) or {}).get("X")
    if x_panel is not None and (x_panel.history is not None or history_window is not None):
        # v108.149: Options > Axis History
        import re as _re

        window = history_window
        out["axis_history"] = {
            "on": x_panel.history is not None,
            "checked": win._axis_history_action.isChecked(),
            "window": bool(window is not None and window.isVisible()),
            "axes": window.shown_axes() if window else None,
            "together": window.together() if window else None,
            "lanes": [lane.axes for lane in window.lanes] if window else None,
            "summary": [_re.sub(r"<[^>]+>", "", line) for line in window.summary_label.text().split("<br>")]
            if window
            else None,
            "samples": len(x_panel.history.samples) if x_panel.history else 0,
            "events": [[e[1], e[2], e[3]] for e in x_panel.history.events] if x_panel.history else [],
            "shapes": [sorted({s[0] for s in window.shapes(lane.axes, 800, 400)}) for lane in window.lanes]
            if window
            else [],
            # v108.158: NoBack in white (labels in the first graph) and its recorded states
            "noback_labels": [
                s[3]
                for s in window.shapes(window.lanes[0].axes, 800, 400)
                if s[0] == "text" and s[4] == "noback"
            ]
            if window and window.lanes
            else None,
            "noback_states": [[n[1], n[2]] for n in x_panel.history.noback] if x_panel.history else [],
            "dots": [
                [s[4], s[5]]
                for s in window.shapes(window.lanes[0].axes, 800, 400)
                if s[0] == "circle" and s[3] >= 5
            ]
            if window and window.lanes
            else None,
            "text_size": window.text_size if window else None,
            "font": round(window.text_font.pointSizeF(), 2) if window else None,
            "lane_fonts": sorted({round(lane.font().pointSizeF(), 2) for lane in window.lanes})
            if window
            else None,
            "sheet": window.styleSheet() if window else None,
            "all_button": window.all_btn.isChecked() if window else None,
            "empty_label": (not window.empty_label.isHidden()) if window else None,
            # v108.157: the Target is on while the window is open
            "target": [win.target_btn.text(), win.target_btn.isChecked(), win.activated, win.auto_chk.mode()],
            "focusable": sorted(
                {
                    type(c).__name__
                    for c in window.findChildren(fakeqt.QWidget)
                    if c.focusPolicy() != fakeqt.Qt.FocusPolicy.NoFocus
                }
            )
            if window
            else None,
            "lane_min_height": window.lanes[0].minimumHeight() if window and window.lanes else None,
            "size": [window.width(), window.height()] if window else None,
        }
        if window is not None and hasattr(window, "time_bar"):  # v108.187
            frame = win.frameGeometry()
            texts = (
                [s[3] for s in window.shapes(window.lanes[0].axes, 800, 400) if s[0] == "text"]
                if window.lanes
                else []
            )
            out["axis_history"].update(
                {
                    "attached": window.attached(),
                    "pos": [window.x(), window.y()],
                    "editor_frame": [frame.x(), frame.y(), frame.width(), frame.height()],
                    "editor_pos": [win.x(), win.y()],
                    "editor_size": [win.width(), win.height()],
                    "scroll": [window.time_bar.value(), window.time_bar.maximum(), window.ago()],
                    "paused": window.paused_at is not None,
                    "times": texts[-3:],
                    "dot_labels": [t for t in texts if " tap" in t or " down" in t or " up" in t],
                    "keys": [
                        [row["axis"], row["bind"] + 1, row["key"], row["what"], row["sent"]]
                        for row in window.key_rows()
                    ],
                    "keys_rows": window.keys_label.text().count("<tr>"),
                    "legend": [window.legend_btn.isChecked(), not window.hint_label.isHidden()],
                    "buttons": [b.text() for b in window.findChildren(fakeqt.QPushButton)],
                }
            )
    if getattr(win, "_v187", None):
        out["v187"] = json.loads(json.dumps(win._v187, default=repr))
    if getattr(win, "_v190", None):
        out["v190"] = json.loads(json.dumps(win._v190, default=repr))
    if getattr(win, "_v203", None):
        out["v203"] = json.loads(json.dumps(win._v203, default=repr))
    if getattr(win, "_v221", None):
        out["v221"] = json.loads(json.dumps(win._v221, default=repr))
    if hasattr(win, "profile_note"):  # v108.187: the profile's note and the profile name's colour
        tray = getattr(win, "_tray", None)
        out["note"] = {
            "text": win.profile_note,
            "important": win.profile_note_important,
            "seen": win._note_seen,
            "flashing": win._note_flash_timer.isActive(),
            "colour": win.profile_display._name_colour,
            "sheet": win.profile_display.styleSheet(),
            "tip": win.profile_display.toolTip().splitlines()[0],
            "tray": tray.toolTip() if tray is not None else None,
        }
    prompt = getattr(win, "_save_reload_probe", None)
    if prompt is not None:  # v108.148: the Save/Reload prompt last shown
        out["save_reload"] = prompt
    menu = getattr(win, "help_menu", None)
    if menu is not None and getattr(win, "_help_opened", False):
        # v108.217: the Help menu (the title's right-click drop-down until v108.216)
        bar = [a.text() for a in win.menuBar().actions()]
        display = next((a.menu() for a in win.menuBar().actions() if a.text() == "Display"), None)
        out["help_menu"] = {
            "items": [(a.text(), a.isEnabled()) for a in menu.actions() if a.text()],
            "tips": [a.toolTip() for a in menu.actions() if a.text()],
            "points": menu.font().pointSizeF(),
            "display_points": display.font().pointSizeF() if display is not None else None,
            "bar": bar,
            "title_menu": win.title_label.contextMenuPolicy().name,
            "title_tip": win.title_label.toolTip(),
        }
    viewer = getattr(win, "_readme_viewer", None)
    if viewer is not None:
        out["readme"] = {
            "shown": viewer.isVisible(),
            "title": viewer.windowTitle(),
            "markdown": viewer.browser.isMarkdown(),
            "text": viewer.browser.toPlainText(),
            "text_size": [viewer.size_box.currentText(), viewer.browser.font().pointSizeF()],
        }
    return out


def stroke(axis_index, points, step_ms=16, per=4):
    """Move one axis through device-unit points (-350..350), sampling every step."""
    hid = env.hid
    for a, b in zip(points, points[1:]):
        n = max(1, int(abs(b - a) / (350 * per / 100.0)))
        for i in range(1, n + 1):
            v = a + (b - a) * i / n
            vals = [0] * 6
            vals[axis_index] = v
            hid.push_axes(*vals)
            env.advance(step_ms)
    env.advance(100)


def _try_action(win, *paths):
    from fakeqt import find_action

    for path in paths:
        try:
            find_action(win, *path).trigger()
            return True
        except LookupError:
            continue
    raise LookupError(paths)


def _tray(win):
    return getattr(win, "_tray", None) or win._v10871_tray


def step(label, fn, settle=300):
    try:
        fn()
        env.advance(settle)
        checkpoint(label)
    except Exception:
        env.advance(settle)
        checkpoint(label)
        CHECKPOINTS[-1]["step_failure"] = traceback.format_exc().splitlines()[-1]


ARRIVED_NOTE = "Bind Prone to Ctrl (Hold) in the game.\nRun the Mapper as Administrator."


def v187(W):
    """v108.187: Min Hold, the profile's note, and the Axis History window beside the editor."""
    from fakeqt import QPushButton, find_action, find_widget

    notes = sys.modules["spnav_mapper.ui.profile_note_dialog"]
    game, other = CFG + "/game.json", CFG + "/notes.json"
    W()._v187 = {}

    def save_reload():
        dialogs = sys.modules["spnav_mapper.ui.save_reload_dialog"].SaveReloadDialog
        saved_exec, dialogs.exec = dialogs.exec, lambda dialog: 1
        try:
            find_widget(W().centralWidget(), QPushButton, text="Save/Reload").click()
        finally:
            dialogs.exec = saved_exec

    # --- Min Hold: the Tap Dwell line of a Hold bind ---
    def min_hold():
        z = W().axes["Z"]
        z._select_slot(0)  # E: Hold, + side, from 15% (DZone 5 + Min 10) to 40%
        probe = {
            "label": z.tap_lbl.text(),
            "enabled": [z.tap_lbl.isEnabled(), z.tap_dec.isEnabled(), z.tap_inc.isEnabled()],
            "tip": z.tap_lbl.toolTip().split(":")[0],
            "saved at 0": "min_hold_ms" in z.get_config()["binds"][0],
        }
        for _ in range(120):
            z.tap_inc.click()
        probe["at the top"] = [z.tap_lbl.text(), z.binds[0]["min_hold_ms"]]
        for _ in range(65):
            z.tap_dec.click()
        probe["set"] = [
            z.tap_lbl.text(),
            z.binds[0]["min_hold_ms"],
            z.get_config()["binds"][0]["min_hold_ms"],
        ]
        probe["button tip"] = [t for t in z.slot_btns[0].toolTip().splitlines() if t.startswith("Min Hold")]
        z.qb_mode.choose("Tick")
        probe["tick"] = [z.tap_lbl.text(), z.tap_lbl.toolTip().split(":")[0]]
        z.qb_mode.choose("Release-only")
        probe["release-only"] = [z.tap_lbl.isEnabled(), z.tap_lbl.toolTip().splitlines()[0]]
        z.qb_mode.choose("Hold")
        probe["hold again"] = z.tap_lbl.text()
        probe["tap dwell untouched"] = z.binds[0]["tap_ms"]
        probe["others"] = [b.get("min_hold_ms") for b in z.get_config()["binds"][1:]]
        W()._v187["min hold"] = probe

    def flick():
        # Z in E's band for an instant: about 29% for one sample, then back to rest.
        env.hid.push_axes(0, 0, 100, 0, 0, 0)
        env.advance(16)
        env.hid.push_axes(0, 0, 0, 0, 0, 0)
        env.advance(600)

    step("min hold: quick bind", min_hold)
    step("min hold: a flick", flick)
    step("min hold: save/reload", save_reload, 400)

    # --- The profile's note ---
    step("note: none yet", lambda: None)
    step(
        "note: saved, important",
        lambda: notes.save_note(
            W(), "Set Prone to Hold in the game.\r\nRun the Mapper as Administrator.  ", True
        ),
    )

    def load_other_then_game():
        W()._load_config_from_path(other)
        W()._load_config_from_path(game)
        colours = []
        for _ in range(4):
            colours.append(W().profile_display._name_colour)
            env.advance(500)
        W()._v187["flash colours"] = colours

    def note_arrives(text):
        # As a shared profile brings it: the note is in the file, and was never opened on this PC.
        def run():
            pure = sys.modules["spnav_mapper.profile_note"]
            pure.write_note_to_profile(game, text, True, CFG + "/backups")
            load_other_then_game()

        return run

    # v108.189: written here, it is read here, at later loads too.
    step("note: loaded again, still read", load_other_then_game)
    step("note: another arrives with the profile, it flashes", note_arrives(ARRIVED_NOTE))
    step("note: opened from Options", lambda: find_action(W(), "Options", "Profile Note…").trigger())
    step("note: save/reload, still read", save_reload, 400)
    step("note: loaded once more, still read", load_other_then_game)

    def click_the_flashing_name():
        note_arrives(ARRIVED_NOTE + "\nAnd bind Prone to Ctrl.")()
        W().profile_display.mousePressEvent(None)

    step("note: a click on the flashing name opens it", click_the_flashing_name)
    step("note: right-click opens it", lambda: W().profile_display.contextMenuEvent(None))

    def dialog_saves():
        dialog = notes.ProfileNoteDialog(W())
        W()._v187["dialog"] = [
            dialog.windowTitle(),
            dialog.text_edit.toPlainText(),
            dialog.important_chk.isChecked(),
            dialog.where.text(),
        ]
        # v108.188: the whole window in the drop-downs' font.
        menu_font = sys.modules["spnav_mapper.ui.window_chrome"].dropdown_font(W()).pointSizeF()
        W()._v187["dialog fonts"] = {
            "menu": round(menu_font, 2),
            "controls": sorted(
                {round(w.font().pointSizeF(), 2) for w in dialog.findChildren(fakeqt.QWidget)}
            ),
            "text": round(dialog.text_edit.font().pointSizeF(), 2),
            "sheet": dialog.styleSheet(),
            "text sheet": dialog.text_edit.styleSheet().split("padding:4px; ")[1],
        }
        dialog.text_edit.setPlainText("Only a remark.")
        dialog.important_chk.setChecked(False)
        dialog.save()

    step("note: changed in its dialog, not important", dialog_saves)
    step("note: removed", lambda: notes.save_note(W(), "   ", True))

    # --- Axis History beside the editor ---
    def paint():
        window = W()._axis_history_window
        window.refresh()
        for lane in window.lanes:
            lane.paintEvent(None)

    def history_on():
        find_action(W(), "Options", "Axis History").trigger()
        env.advance(300)  # joined again once shown
        stroke(0, [0, 300, 0, -250, 0])
        W()._axis_history_window.set_axes(["X", "Z"])
        flick()
        paint()

    def pause():
        W()._axis_history_window.toggle_pause()
        paint()

    def scroll_back():
        bar = W()._axis_history_window.time_bar
        bar.setValue(bar.minimum())
        paint()

    def editor_moved():
        # Moved by hand while the window is open: the window stays beside it, the place is remembered.
        W().move(200, 60)
        fakeqt.send_event(W(), "Move")

    def editor_resized():
        W().resize(W().width() - 40, W().height() - 100)
        fakeqt.send_event(W(), "Resize")

    def press(mask):
        # A press and release of the puck's Button 1 (mask 1) or Button 2 (mask 2).
        env.hid.push_buttons(mask)
        env.advance(100)
        env.hid.push_buttons(0)
        env.advance(100)

    def export():
        fakeqt.QFileDialog.ANSWERS = [CFG + "/capture"]
        W()._axis_history_window.export()

    def open_history():
        find_action(W(), "Options", "Axis History").trigger()
        env.advance(300)

    step("history: attached to the editor", history_on)
    step("history: paused, the dots labelled", pause)
    step("history: scrolled back", scroll_back)
    step("history: resumed", pause)
    # v108.188: the puck's Button 1 freezes and resumes while the window is open.
    step("history: Button 1 freezes", lambda: press(1))
    step("history: Button 1 again resumes", lambda: press(1))
    step("history: Button 1 a third time freezes", lambda: press(1))  # v108.189: and so on
    step("history: Button 1 a fourth time resumes", lambda: press(1))
    step("history: Button 2 is its bind's", lambda: press(2))
    step("history: exported", export)
    step("history: legend", lambda: W()._axis_history_window.legend_btn.click())
    step("history: the editor moved", editor_moved)
    step("history: closed", lambda: W()._axis_history_window.close())
    step("history: Button 1 is its bind's again", lambda: press(1))
    step("history: opened again", open_history)
    step("history: the editor resized", editor_resized)
    step("history: not attached", lambda: W()._axis_history_window.attach_check.setChecked(False))
    step("history: attached again", lambda: W()._axis_history_window.attach_check.setChecked(True))
    step("history: closed again", lambda: W()._axis_history_window.close())
    step("history: open at exit", open_history)  # the editor is aside; the Mapper exits like that
    step("exit", lambda: find_action(W(), "Options", "Exit SpaceNavigator Mapper").trigger(), 500)


def v189(W):
    """v108.189: an opened note stays read at the next start; Axis History open at exit."""
    from fakeqt import find_action

    pure = sys.modules["spnav_mapper.profile_note"]
    game, other = CFG + "/game.json", CFG + "/notes.json"

    def note_arrives(text):
        def run():
            pure.write_note_to_profile(game, text, True, CFG + "/backups")
            W()._load_config_from_path(other)
            W()._load_config_from_path(game)

        return run

    def open_history():
        find_action(W(), "Options", "Axis History").trigger()
        env.advance(300)

    if SCRIPT == "v189":
        step("note: arrives with the profile, it flashes", note_arrives(ARRIVED_NOTE))
        step("note: opened", lambda: find_action(W(), "Options", "Profile Note…").trigger())

        def positions_saved():
            placement = sys.modules["spnav_mapper.ui.placement"]
            placement.set_positions_monitor(W(), fakeqt.QGuiApplication.primaryScreen())

        step("positions saved: this monitor", positions_saved)
        step("editor: moved", lambda: W().move(300, 31))
        step("history: open at exit", open_history)  # the editor is aside; the Mapper exits like that
    else:
        # The next start: the note opened before the exit is read; Axis History is open again.
        step("history: closed", lambda: W()._axis_history_window.close())
        step("note: another arrives, it flashes", note_arrives(ARRIVED_NOTE + "\nAnd bind Prone to Ctrl."))
    step("exit", lambda: find_action(W(), "Options", "Exit SpaceNavigator Mapper").trigger(), 500)


MW4_SETTINGS = (
    "// Fullscreen mode\r\n"
    "DisplayMode@0;22564;43096 = Fullscreen // one of Windowed, Fullscreen, Fullscreen borderless window, "
    "Fullscreen borderless extended window\r\n\r\n"
    "// Monitor name of the monitor used to display the game\r\n"
    "Monitor@0;2059;35888 = ASUS VG32VQR\r\n\r\n"
    "/// Fullscreen mode preference\r\n"
    "PreferredDisplayMode@0;15994;11445 = Fullscreen // one of Fullscreen, Fullscreen borderless window, "
    "Fullscreen borderless extended window\r\n"
)


def v203(W):
    """v108.203: the configs folder beside the Mapper copied into Documents\\SpaceNavigator Mapper\\config
    once, and every save and load in its folder."""
    from fakeqt import find_action

    def read(path):
        with open(path, encoding="utf-8") as stream:
            return json.load(stream)

    def listing(folder):
        out = []
        for root, _dirs, files in os.walk(folder):
            out += [os.path.relpath(os.path.join(root, f), folder).replace(os.sep, "/") for f in files]
        return sorted(out)

    def where_moved():
        rules = read(CFG + "/auto_profiles.json")
        W()._v203 = {
            "new": listing(CFG),
            "old": listing(OLD),
            "last path": named(open(CFG + "/last_path.txt", encoding="utf-8").read()),
            "old last path": named(open(OLD + "/last_path.txt", encoding="utf-8").read()),
            "rule paths": [named(g["profiles"][0]["path"]) for g in rules["groups"]],
            "loaded": named(W().profile_path or ""),
            "note": open(CFG + "/copied_from.txt", encoding="utf-8").read().replace(SBX, "<SBX>"),
        }

    step("moved: the configs folder copied", where_moved)

    def saves():
        probe = W()._v203["saves"] = {}
        before_old = open(OLD + "/game.json", encoding="utf-8").read()
        fakeqt.QFileDialog.STARTS.clear()
        W().save_config_quick()  # Save/Reload's save: the profile and its backup
        probe["quick"] = [named(W().profile_path), len(os.listdir(CFG + "/backups"))]
        fakeqt.QFileDialog.ANSWERS = [CFG + "/copy.json"]
        W().save_config()  # Save as…
        fakeqt.QFileDialog.ANSWERS = [CFG + "/game.json"]
        W().load_config()  # Load…
        fakeqt.QFileDialog.ANSWERS = [""]
        find_action(W(), "Options", "Load Backup")._submenu.aboutToShow.emit()  # filled when it opens
        find_action(W(), "Options", "Load Backup", "Browse all backups…").trigger()
        find_action(W(), "Options", "Axis History").trigger()
        env.advance(300)
        fakeqt.QFileDialog.ANSWERS = [""]
        W()._axis_history_window.export()
        probe["starts"] = [[title, named(start)] for _kind, title, start in fakeqt.QFileDialog.STARTS]
        probe["old untouched"] = open(OLD + "/game.json", encoding="utf-8").read() == before_old
        probe["folders"] = sorted(os.listdir(DOCS + "/SpaceNavigator Mapper"))
        W()._axis_history_window.close()

    step("saves and loads: each in its folder", saves)
    step("exit", lambda: find_action(W(), "Options", "Exit SpaceNavigator Mapper").trigger(), 500)


def v221(W):
    """v108.221: the Save/Reload prompt's Save a Copy and New Profile."""
    from fakeqt import QPushButton, find_widget

    W()._v221 = {}

    def read(name):
        with open(CFG + "/" + name, encoding="utf-8") as stream:
            return json.load(stream)

    def prompt(name=None, button=None):
        """Click the editor's Save/Reload, type `name`, then press `button` ("Save/Reload",
        "Save a Copy" or "New Profile"), or Cancel when None."""
        dialogs = sys.modules["spnav_mapper.ui.save_reload_dialog"].SaveReloadDialog
        seen = W()._v221["prompt"] = {}

        def exec_(dialog):
            if name is not None:
                dialog.name_edit.setText(name)
            buttons = [b for b in dialog.findChildren(QPushButton)]
            seen.update(
                name=dialog.name_edit.text(),
                note=dialog.note.text().splitlines(),
                buttons=[b.text() for b in buttons],
                enabled={b.text(): b.isEnabled() for b in buttons},
                fonts=sorted({round(w.font().pointSizeF(), 2) for w in buttons}),
            )
            if button is None:
                return 0
            next(b for b in buttons if b.text() == button).click()
            return dialog.result()

        saved_exec = dialogs.exec
        dialogs.exec = exec_
        try:
            find_widget(W().centralWidget(), QPushButton, text="Save/Reload").click()
        finally:
            dialogs.exec = saved_exec

    def window_state():
        win = W()
        return {
            "loaded": named(win.profile_path or ""),
            "combos": sorted({str(b["combo"]) for a in win.axes.values() for b in a.binds}),
            "comments": [win.comment1.text(), win.comment2.text()],
            "buttons": [win.quick_key1, win.quick_key2],
            "note": win.profile_note,
            "target": [win.target_hwnd, win.target_exe_path, win.combo.currentText()],
            "led": win.led_chk.isChecked(),
            "mode": win._get_auto_select_mode(),
            "last path": named(open(CFG + "/last_path.txt", encoding="utf-8").read()),
        }

    def loaded():
        W()._load_config_from_path(CFG + "/game.json")
        W().comment2.setText("Changed here")
        W().profile_note = "Game note"
        W()._v221["window"] = window_state()
        W()._v221["game"] = read("game.json")

    step("v221: game.json loaded and changed", loaded, 200)
    step("v221: the loaded name: no copy, no new profile", lambda: prompt(), 300)

    def copy(name):
        prompt(name, "Save a Copy")
        W()._v221["window"] = window_state()
        W()._v221["copy"] = read(name + ".json")

    step("v221: save a copy", lambda: copy("game copy"), 300)

    def copy_again():
        W().comment2.setText("Changed twice")
        copy("game copy")

    step("v221: save a copy over the copy", copy_again, 300)
    step("v221: new profile refused for a name in use", lambda: prompt("notes"), 300)

    def program_copy():
        W()._load_config_from_path(CFG + "/notes.json")  # its target: notes.exe, in Auto-Profiles
        W()._v221["rules before"] = read("auto_profiles.json")
        copy("notes copy")
        W()._v221["rules after"] = read("auto_profiles.json")

    step("v221: a copy is not put in Auto-Profiles", program_copy, 300)

    def new():
        prompt("blank", "New Profile")
        W()._v221["window"] = window_state()
        W()._v221["blank"] = read("blank.json")
        W()._v221["game now"] = read("game.json")

    step("v221: new profile", new, 300)

    def save_new():
        prompt(None, "Save/Reload")
        W()._v221["window"] = window_state()
        W()._v221["blank"] = read("blank.json")

    step("v221: save/reload the new profile", save_new, 300)

    def game_again():
        W()._load_config_from_path(CFG + "/game.json")
        W()._v221["window"] = window_state()

    step("v221: game.json loaded again", game_again, 200)


def v190(W):
    """v108.190, v108.197: Image Capture in the Profile Note window, the note's images, the viewer, Copy to Profiles."""
    import importlib

    from fakeqt import QPushButton, QRect, QScreen, find_action

    capture = importlib.import_module("spnav_mapper.ui.image_capture")
    pictures = importlib.import_module("spnav_mapper.ui.note_pictures")
    notes = importlib.import_module("spnav_mapper.ui.profile_note_dialog")
    viewer = importlib.import_module("spnav_mapper.ui.image_viewer")
    D1, D2 = r"\\.\DISPLAY1", r"\\.\DISPLAY2"
    game, other = CFG + "/game.json", CFG + "/notes.json"
    players = SBX + "/logs/Activision/Call of Duty/players"  # LOCALAPPDATA is <SBX>/logs here
    mw4 = players + "/s.1.0.cod26.txt"
    W()._v190 = {}
    W()._tones = []  # the beeps Image Capture plays

    def read(path):
        with open(path, encoding="utf-8") as stream:
            return json.load(stream)

    def note_of(path):
        return read(path).get("note") or {}

    def button_row():
        # v108.197: no camera button: Save/Reload, Save as and Load end where the Auto Load
        # selector ends; the header's controls are given places in one frame (the fake lays
        # nothing out).
        row = W()._profile_buttons
        W().profile_button.setGeometry(24, 10, 120, 54)
        W().profile_display.setGeometry(152, 10, 1200, 54)
        W().auto_chk.setGeometry(1360, 10, 200, 54)
        row.setGeometry(24, 70, 1536, 52)
        row.place()
        load = row.buttons[-1].geometry()

        def places():
            return [[c.geometry().x(), c.geometry().width(), c.sizeHint().width()] for c in row.controls]

        W()._v190["button"] = {
            "row": [c.text() for c in row.controls],
            "load right": load.x() + load.width(),
            "camera": hasattr(W(), "_camera_btn") or hasattr(row, "camera"),
            "widths": [b.geometry().width() for b in row.buttons],
            "hints": [b.sizeHint().width() for b in row.buttons],
            "places": places(),
            "spacing": row.spacing,
        }
        # v108.200: a narrower editor: Target gives up width, the others keep their text.
        W().profile_display.setGeometry(152, 10, 560, 54)
        W().auto_chk.setGeometry(720, 10, 200, 54)
        row.setGeometry(24, 70, 896, 52)
        row.place()
        W()._v190["button"]["narrow"] = places()
        W().profile_display.setGeometry(152, 10, 1200, 54)
        W().auto_chk.setGeometry(1360, 10, 200, 54)
        row.setGeometry(24, 70, 1536, 52)
        row.place()
        # Profile Edit opens the profile's note.
        W()._profile_note_dialog = None
        W().profile_edit_btn.click()
        opened = W()._profile_note_dialog
        W()._v190["button"]["profile edit"] = [
            type(opened).__name__,
            W().profile_edit_btn.objectName(),
            round(W().profile_edit_btn.font().pointSizeF(), 2),
            round(
                importlib.import_module("spnav_mapper.ui.window_chrome").dropdown_font(W()).pointSizeF(), 2
            ),
        ]

    step("header: Target's row without a camera button", button_row)

    def two_monitors():
        # The game (My Game, game.exe) is on the second monitor, an ASUS VG32VQR; the Mapper on the first.
        s2 = QScreen(D2, QRect(2560, 0, 3840, 2160), QRect(2560, 0, 3840, 2120))
        fakeqt.QCoreApplication._screens.append(s2)
        env.win32.monitors.append((D2, 2560, 0, 3840, 2160, 2120, 96, False))
        env.win32.window_monitor = lambda h: D2 if h == 0x5001 else D1
        env.win32.monitor_names = {D1: "DELL U2723QE", D2: "ASUS VG32VQR"}
        env.win32.documents = SBX + "/Documents"
        os.makedirs(players, exist_ok=True)
        with open(mw4, "wb") as stream:
            stream.write(MW4_SETTINGS.encode("utf-8"))
        W().target_exe_path = "C:/Games/MyGame/game.exe"
        W().target_hwnd = 0x5001

    step("capture: two monitors, the game on the second", two_monitors)

    def fonts_of(window):
        """v108.192: the point sizes in a window, and the size its style sheet gives."""
        widgets = [window] + window.findChildren(fakeqt.QWidget)
        sheet = window.styleSheet()
        return {
            "sizes": sorted({round(w.font().pointSizeF(), 2) for w in widgets}),
            "sheet": sheet[sheet.index("font-size:") :].split(";")[0] if "font-size:" in sheet else "",
        }

    def dropdown_size():
        from spnav_mapper.ui.window_chrome import dropdown_font

        return round(dropdown_font(W()).pointSizeF(), 2)

    def layout_order(dialog):
        """What the Profile Note window holds, top to bottom (inside its red frame)."""
        out = []
        for item in dialog.body_layout._items:
            obj = item.obj
            if item.kind == "w":
                name = type(obj).__name__
                text = obj.text() if hasattr(obj, "text") and callable(obj.text) else ""
                out.append(f"{name}: {text[:24]}" if text else name)
            elif item.kind == "l":
                inner = [type(i.obj).__name__ for i in obj._items if i.kind == "w"]
                out.append("row: " + ", ".join(inner))
        return out

    def panel_probe(dialog):
        panel = dialog.capture_panel
        return {
            "screens": [panel.screen_combo.itemText(i) for i in range(panel.screen_combo.count())],
            "chosen": panel.chosen_screen(),
            "why": panel.screen_combo.toolTip(),
            "file": panel.file_edit.text().replace(SBX, "<SBX>"),
            "placeholder": panel.file_edit.placeholderText(),
            "tip": panel.file_edit.toolTip(),
            "warning": panel.warning.text(),
            "amber": panel.warning.styleSheet(),
            "preview": [panel.preview.maximumWidth(), panel.preview.maximumHeight()],
            "rows": [
                [
                    it.obj.text() if it.kind == "w" and hasattr(it.obj, "text") else it.kind
                    for it in row._items
                ]
                for row in (i.obj for i in panel.layout()._items if i.kind == "l")
            ],
            "backup": [panel.game_backup.label.text(), panel.backup_btn.objectName()],
        }

    def note_layout():
        S_ = importlib.import_module("spnav_mapper.ui.scaling")
        dialog = notes.ProfileNoteDialog(W())
        strip = dialog.pictures
        panel = dialog.capture_panel
        W()._v190["layout"] = {
            "lines": [dialog.profile_line.text(), dialog.saved_line.text(), dialog.pictures_line.text()],
            "columns": [
                [dialog.close_btn.maximumWidth(), panel.browse_btn.maximumWidth()],
                [
                    dialog.save_btn.maximumWidth(),
                    panel.clear_btn.maximumWidth(),
                    panel.backup_btn.maximumWidth(),
                ],
            ],
            "bottom": [it.obj.text() for it in dialog.body_layout._items[-1].obj._items if it.kind == "w"],
            "gaps": [
                dialog.body_layout.spacing(),
                panel.layout().spacing(),
                strip.layout().spacing(),
                S_.P(10),
            ],
            "save": [dialog.save_btn.objectName(), dialog.save_btn.text()],
            "frame": dialog.body.styleSheet(),
            "P": [S_.P(240), S_.P(180)],
            "order": layout_order(dialog),
            "buttons": [it.obj.text() if it.kind == "w" else it.kind for it in strip.button_row._items],
            "checks": [c.text() for c in dialog.findChildren(fakeqt.QCheckBox)],
            "panel": panel_probe(dialog),
            "where": dialog.where.text(),
            "fonts": fonts_of(dialog),
            "dropdown": dropdown_size(),
            "empty": strip.empty.text(),
        }
        dialog.show()  # shown: as wide as the Mapper, its title bar red, the editor ghosted
        shade = W()._note_shade
        W()._v190["layout"]["width"] = [dialog.width(), W().width(), dialog.x(), W().frameGeometry().x()]
        W()._v190["layout"]["shown"] = {
            "red title": dialog._red_title,
            "header shown": dialog.header.isVisible(),
            "shade": [shade.isVisible(), shade.width() == W().width(), shade.styleSheet()],
        }
        fakeqt.QFileDialog.ANSWERS = [mw4]
        dialog.capture_panel.browse()
        W()._v190["layout"]["file chosen"] = panel_probe(dialog)
        W()._v190["layout"]["capture in the file"] = read(game).get("capture")
        dialog.reject()
        W()._v190["layout"]["shade after"] = getattr(W(), "_note_shade", None) is None
        # On Windows 10 the title bar keeps its colour: a red header inside the window instead.
        win32 = importlib.import_module("spnav_mapper.win32")
        coloured = win32.color_title_bar
        win32.color_title_bar = lambda *a, **k: False
        try:
            plain = notes.ProfileNoteDialog(W())
            plain.show()
            W()._v190["layout"]["windows 10"] = [plain.header.isVisible(), plain.header.text()]
            plain.reject()
        finally:
            win32.color_title_bar = coloured

    step("note window: capture settings, Image Capture…, Select All", note_layout)

    def put(width, height, colour=None):
        """Print Screen, in the game: Windows puts an image on the clipboard."""
        image = fakeqt.QImage(width, height)
        if colour is not None:
            image._c = colour
        fakeqt.CLIPBOARD.put_from_windows(image)
        env.advance(300)  # the Mapper reads the clipboard 150 ms after it changes
        return image

    def typed(text, run):
        """`run()` opens the caption window: `text` is typed in it, then OK."""
        saved = fakeqt.QDialog.exec

        def ok(dialog):
            prompt, box = W()._caption_prompt
            if prompt is dialog:
                box.setText(text)
                return 1
            return saved(dialog)

        fakeqt.QDialog.exec = ok
        try:
            return run()
        finally:
            fakeqt.QDialog.exec = saved

    def prompt_probe(prompt):
        return {
            "title": prompt.windowTitle(),
            "text": prompt.text.text(),
            "count": prompt.count.text(),
            "checks": [c.text() for c in prompt.findChildren(fakeqt.QCheckBox)],
            "buttons": sorted(b.text() for b in prompt.findChildren(QPushButton)),
            "end": prompt.end_btn.objectName(),
            "red title": getattr(prompt, "_red_title", None),
            "fonts": fonts_of(prompt),
            "modality": repr(prompt.windowModality()),
            "visible": prompt.isVisible(),
        }

    def captured():
        dialog = notes.ProfileNoteDialog(W())
        session = dialog.start_capture()  # Image Capture…
        prompt = session["prompt"]
        probe = {"prompt": prompt_probe(prompt), "watching": capture.capture_on(W())}
        put(2560 + 3840, 2160)  # Print Screen: the whole desktop, both monitors
        probe["after print"] = [prompt.count.text(), prompt.status.text(), list(W()._tones)]
        probe["in the file"] = [(i["width"], i["height"]) for i in note_of(game).get("images", [])]
        probe["thumbnails"] = len(dialog.pictures.tiles)
        prompt.end_btn.click()  # End Capture
        probe["ended"] = [capture.capture_on(W()), prompt.isVisible(), dialog.pictures.message.text()]
        put(1920, 1080)  # after End Capture: not saved
        probe["after end"] = len(note_of(game).get("images", []))
        tile = dialog.pictures.tiles[0]
        typed("Movement   tab ", lambda: tile.caption.mouseDoubleClickEvent(None))  # a double-click: type it
        probe["caption window"] = [
            W()._caption_prompt[0].windowTitle(),
            W()._caption_prompt[1].maxLength(),
            tile.caption.text(),
        ]
        dialog.save()
        saved = read(game)
        probe["images"] = [
            (i["format"], i["width"], i["height"], i["caption"]) for i in saved["note"]["images"]
        ]
        probe["text"] = saved["note"]["text"]
        probe["capture"] = saved.get("capture")
        probe["last_config has them"] = "images" in (read(CFG + "/last_config.json").get("note") or {})
        probe["tip"] = W().profile_display.toolTip()
        W()._v190["captured"] = probe

    step("image capture: Print Screen saved, cut to the game's monitor", captured, 400)

    def ignored():
        dialog = notes.ProfileNoteDialog(W())
        session = dialog.start_capture()
        prompt = session["prompt"]
        before = len(note_of(game).get("images", []))
        W()._tones.clear()
        put(2560 + 3840, 2160, 0xFF000000)  # exclusive fullscreen: black
        black = [prompt.status.text(), list(W()._tones)]
        fakeqt.CLIPBOARD.setText("some text")  # text copied meanwhile
        pictures.copy_to_clipboard(dialog.images[:1])  # the note window's own Copy
        dialog.reject()  # closing the window ends the capture
        W()._v190["ignored"] = {
            "black": black,
            "added": len(note_of(game).get("images", [])) - before,
            "tones": list(W()._tones),
            "watching": capture.capture_on(W()),
            "ended": W()._last_image_capture,
        }

    step("image capture: black not saved; text and the Mapper's own copy ignored", ignored, 400)

    def by_hand():
        dialog = notes.ProfileNoteDialog(W())
        dialog.capture_panel.screen_combo.setCurrentIndex(0)  # the first monitor, by hand
        dialog.start_capture()
        put(2560 + 3840, 2160)
        index = len(dialog.images) - 1
        window = dialog.pictures.view(index)  # View: the caption is typed in the viewer's top row
        window.caption_edit.setText("Combat tab")
        window.caption_edit.textEdited.emit("Combat tab")
        long_caption = "Combat tab: Aim assist Precision, ADS Hold"
        probe = {
            "viewer caption": [
                window.caption_edit.maxLength(),
                window.caption_edit.placeholderText(),
                dialog.pictures.tiles[index].caption.text(),
            ],
            "bar": [type(it.obj).__name__ for it in window.layout()._items[0].obj._items if it.kind == "w"],
        }
        tile_box = dialog.pictures.tiles[index].caption
        probe["short scrolls"] = tile_box.scrolls()
        tile_box.setText(long_caption)
        probe["long scrolls"] = [tile_box.scrolls(), tile_box.timer.isActive()]
        for _ in range(60):
            tile_box._tick()
        probe["ticker"] = [tile_box.ticker.offset, tile_box.ticker.pause]
        tile_box.setText("Combat tab")
        window.caption_edit.setFixedWidth(160)  # a narrow viewer
        window.caption_edit.setText(long_caption)
        window.caption_edit.clearFocus()
        window.caption_edit._running()
        probe["viewer long"] = [window.caption_edit.scrolls(), window.caption_edit.styleSheet()]
        window.caption_edit.setFocus()
        window.caption_edit._running()
        probe["viewer typing"] = [window.caption_edit.scrolls(), window.caption_edit.styleSheet()]
        window.caption_edit.setText("Combat tab")
        window.close()
        dialog.save()  # Save Note: the caption, and the capture ends
        saved = read(game)
        probe["images"] = [(i["width"], i["height"], i["caption"]) for i in saved["note"]["images"]]
        probe["screen"] = saved.get("capture", {}).get("screen")
        probe["ended"] = W()._last_image_capture["why"]
        W()._v190["by hand"] = probe

    step("image capture: the first monitor by hand, a caption typed in the viewer", by_hand, 400)

    def dialog_probe(dialog):
        strip = dialog.pictures
        return {
            "tiles": [(t.taken.text() != "", t.caption.text()) for t in strip.tiles],
            "where": dialog.where.text(),
            "lines": [dialog.profile_line.text(), dialog.saved_line.text(), dialog.pictures_line.text()],
            "modality": repr(dialog.windowModality()),
            "fonts": sorted({round(w.font().pointSizeF(), 2) for w in dialog.findChildren(fakeqt.QWidget)}),
            "buttons": {b.text(): b.isEnabled() for b in dialog.findChildren(QPushButton)},
        }

    def note_window():
        dialog = W()._v190_dialog = notes.ProfileNoteDialog(W())
        W()._v190["dialog"] = dialog_probe(dialog)
        dialog.pictures.tiles[0]._menu()  # the thumbnail's right-click menu
        W()._v190["thumbnail menu"] = [
            round(dialog.pictures._last_menu.font().pointSizeF(), 2),
            dropdown_size(),
        ]
        W()._v190["thumbnail menu items"] = [a.text() for a in dialog.pictures._last_menu._actions]

    step("note: the window shows the screenshots", note_window)

    def paste_a_screenshot():
        dialog = W()._v190_dialog
        image = fakeqt.QImage(1920, 1080)
        fakeqt.CLIPBOARD.setImage(image)
        dialog.pictures.paste()  # the Paste button (Ctrl+V away from the text)
        mime = fakeqt.QMimeData()
        mime.setImageData(fakeqt.QImage(1280, 720))
        fakeqt.CLIPBOARD.setMimeData(mime)
        dialog.text_edit.insertFromMimeData(mime)  # Ctrl+V in the text box
        text_only = fakeqt.QMimeData()
        text_only.setText("not an image")
        W()._v190["paste"] = {
            "count": len(dialog.images),
            "message": dialog.pictures.message.text(),
            "can paste an image": dialog.text_edit.canInsertFromMimeData(mime),
        }
        dialog.pictures.set_caption(2, "Pasted one")
        dialog.save()
        W()._v190["saved"] = [(i["width"], i["caption"]) for i in note_of(game)["images"]]

    step("note: pasted images, then Save Note", paste_a_screenshot)

    def viewer_window():
        window = viewer.open_viewer(W(), W().profile_note_images, 0)
        W()._v190["viewer fonts"] = fonts_of(window)
        canvas = window.canvas
        canvas.resize(1280, 720)
        canvas.fit_now()
        fit = (round(canvas.zoom, 4), [round(v, 1) for v in canvas.offset])
        canvas.zoom_steps(2, (640, 360))
        zoomed = round(canvas.zoom, 4)
        window.step(1)
        caption = window.caption.text()
        canvas.paintEvent(None)

        # v108.219: the wheel steps through the images (toward you the next, round from the
        # last to the first); half notches add up; Ctrl with the wheel zooms.
        class Wheel:
            def __init__(self, dy, ctrl=False):
                self.dy, self.ctrl, self.taken = dy, ctrl, False

            def angleDelta(self):
                return fakeqt.QPoint(0, self.dy)

            def modifiers(self):
                mods = fakeqt.Qt.KeyboardModifier
                return mods.ControlModifier if self.ctrl else mods.NoModifier

            def position(self):
                return fakeqt.QPointF(640, 360)

            def accept(self):
                self.taken = True

        wheel = []
        for dy in (-120, -120, -120, 120, -60, -60, 240):
            canvas.wheelEvent(Wheel(dy))
            wheel.append(window.index)
        before = round(canvas.zoom, 4)
        canvas.wheelEvent(Wheel(120, ctrl=True))
        ctrl_wheel = [window.index, round(canvas.zoom, 4) > before]
        window.close()
        W()._v190["viewer"] = {
            "fit": fit,
            "zoomed": zoomed,
            "stepped": caption,
            "wheel": wheel,
            "ctrl wheel": ctrl_wheel,
            "tips": [window.prev_btn.toolTip(), window.next_btn.toolTip(), window.in_btn.toolTip()],
            "geometry saved": "note_viewer_geometry" in read(CFG + "/ui_preferences.json"),
            "kept": len(getattr(W(), "_note_viewers", [])),
        }

    step("viewer: fit, zoom, the next image", viewer_window)

    def compare():
        window = viewer.open_compare(W(), W().profile_note_images[:2])
        W()._v190["compare fonts"] = fonts_of(window)
        left, right = window.canvases
        for c in (left, right):
            c.resize(800, 600)
        left.zoom_to(1.0, (400, 300))
        linked = [round(right.zoom, 3), right.fit]
        window.link_chk.setChecked(False)
        left.zoom_steps(-1)
        W()._v190["compare"] = {"linked": linked, "unlinked": [round(left.zoom, 3), round(right.zoom, 3)]}
        window.close()

    step("viewer: compare, zoom linked", compare)

    def copy_paste_between_profiles():
        pictures.copy_to_clipboard(W().profile_note_images[:1])
        W()._load_config_from_path(other)
        dialog = notes.ProfileNoteDialog(W())
        dialog.pictures.paste()
        dialog.save()
        W()._v190["pasted into notes"] = [i["caption"] for i in note_of(other)["images"]]
        W()._load_config_from_path(game)

    step("note: copied, pasted into another profile's note", copy_paste_between_profiles)

    def copy_to(replace=False):
        def run():
            dialogs = pictures.CopyToProfilesDialog
            saved = dialogs.exec

            def tick(dialog):
                for box in dialog.boxes:
                    box.setChecked(True)
                dialog.replace_chk.setChecked(replace)
                W()._v190.setdefault("copy lists", []).append([b.text() for b in dialog.boxes])
                W()._v190["copy fonts"] = fonts_of(dialog)
                return 1

            dialogs.exec = tick
            try:
                images = [dict(i) for i in W().profile_note_images]
                if replace:
                    images[0]["data"] = images[1]["data"][:-8] + "AAAAAA=="  # a new image, the same caption
                line = pictures.copy_to_profiles(W(), images)
            finally:
                dialogs.exec = saved
            W()._v190.setdefault("copied", []).append(
                [line, [i["caption"] for i in note_of(other)["images"]], note_of(other)["text"]]
            )

        return run

    def note_text_in_other():
        notes_cfg = read(other)
        notes_cfg["note"]["text"] = "Notes' own note."
        with open(other, "w", encoding="utf-8") as stream:
            json.dump(notes_cfg, stream)

    step("copy to profiles: the other profile has its own note", note_text_in_other)
    step("copy to profiles: copied", copy_to())
    step("copy to profiles: again, nothing doubles up", copy_to())

    def remove():
        dialog = notes.ProfileNoteDialog(W())
        dialog.pictures.tiles[0].select.setChecked(True)
        fakeqt.QMessageBox.ANSWER = fakeqt.QMessageBox.StandardButton.Yes
        dialog.pictures.remove(dialog.pictures.selected())
        fakeqt.QMessageBox.ANSWER = None
        dialog.save()
        W()._v190["removed"] = [i["caption"] for i in note_of(game)["images"]]

    step("note: an image removed", remove)

    def profile_popup():
        # v108.193: the Profile pop-up lists programs by name, in the drop-downs' font; a
        # program with two windows has each one's title after its name; the tip has the rest.
        env.win32.windows.append((0x5009, "My Game — Settings", 777, "C:/Games/MyGame/game.exe"))
        env.win32.windows.append(
            (0x500A, "notes.txt - Notepad++", 901, "C:/Program Files/Notepad++/notepad++.exe")
        )
        fakeqt.QMenu.CHOICES = []
        W()._show_target_picker(None)
        menu = W()._target_menu
        actions = [a for a in menu._actions if not a._sep]
        W()._v190["popup"] = {
            "labels": [a.text() for a in actions],
            "tips": [a.toolTip() for a in actions[1:3]],
            "font": [round(menu.font().pointSizeF(), 2), dropdown_size()],
        }
        env.win32.windows = [w for w in env.win32.windows if w[0] not in (0x5009, 0x500A)]

    step("profile pop-up: program names", profile_popup)

    def header_fonts():
        win = W()
        controls = [win.target_btn, *win._profile_buttons.buttons, win.key1_btn, win.key2_btn]
        controls.append(win.auto_chk)
        W()._v190["header fonts"] = {
            "sizes": sorted({round(c.font().pointSizeF(), 2) for c in controls}),
            "list": round(win.auto_chk.view().font().pointSizeF(), 2),
            "dropdown": dropdown_size(),
            "app": round(fakeqt.QApplication.font().pointSizeF(), 2),
        }
        dialogs = sys.modules["spnav_mapper.ui.save_reload_dialog"]
        prompt = dialogs.SaveReloadDialog(win, CFG + "/game.json")
        W()._v190["save reload fonts"] = fonts_of(prompt)

    step("header: the drop-downs' font", header_fonts)

    # --- v108.194: the game's settings folder, zipped into the profile (v108.197 in the Image
    # Capture window; v108.198 back in the Profile Note window) ---
    def game_backup():
        import base64
        import io
        import zipfile

        account = players + "/1234567890"  # the account-ID subfolder
        os.makedirs(account, exist_ok=True)
        with open(account + "/g.cod26.1.0.l.txt", "w", encoding="utf-8") as stream:
            stream.write("SensitivityX@0;1;2 = 5.0\n")
        for junk in ("/crash.dmp", "/game.log"):
            with open(players + junk, "wb") as stream:
                stream.write(b"not a setting")
        env.win32.processes = ["System", "explorer.exe", "GAME.EXE"]  # the game runs
        W().target_exe_path = (
            "C:/Games/MyGame/game.exe"  # the profile's target (reloading game.json cleared it)
        )
        note = notes.ProfileNoteDialog(W())
        backup = note.capture_panel.game_backup  # v108.198: in the Profile Note window

        class Status:  # what the backup says: the note window's message line
            @staticmethod
            def text():
                return note.pictures.message.text()

        prompt = type("Shown", (), {"status": Status})()
        acts = backup.actions
        probe = {
            "placeholder": note.capture_panel.file_edit.placeholderText(),
            "label before": backup.label.text(),
            "enabled before": {k: a.isEnabled() for k, a in acts.items()},
            "menu font": [round(backup.menu.font().pointSizeF(), 2), dropdown_size()],
        }
        backup.backup()
        if "game_files" not in read(game):
            raise AssertionError(
                "not backed up: " + Status.text() + " | " + repr(note.capture_panel.settings)
            )
        entry = read(game)["game_files"]
        names = zipfile.ZipFile(io.BytesIO(base64.b64decode(entry["data"]))).namelist()
        probe["backup"] = {
            "name": entry["name"],
            "folder": entry["folder"],
            "files": entry["files"],
            "names": names,
            "last_config has it": "game_files" in read(CFG + "/last_config.json"),
            "label": backup.label.text(),
            "status": prompt.status.text(),
            "enabled": {k: a.isEnabled() for k, a in acts.items()},
        }
        with open(mw4, "rb") as stream:
            original = stream.read()
        with open(mw4, "wb") as stream:
            stream.write(original.replace(b"ASUS VG32VQR", b"DELL U2723QE"))
        with open(account + "/new.txt", "w", encoding="utf-8") as stream:
            stream.write("x\n")
        probe["compare"] = backup.compare().replace(SBX, "<SBX>").splitlines()
        app = W().geometry()
        probe["compare window"] = [list(W()._last_report._fitted_to), [app.x(), app.width(), app.height()]]
        # v108.220: the menu opens inside the Mapper's window.
        frame = W().frameGeometry()
        x, _y = backup.show_menu()
        probe["menu inside"] = [
            x >= frame.x(),
            x + backup.menu.sizeHint().width() <= frame.x() + frame.width(),
        ]
        # v108.219: only the settings that changed, in their own report window.
        probe["changes"] = {
            "text": backup.view_changes().replace(SBX, "<SBX>").splitlines(),
            "status": prompt.status.text(),
            "title": W()._last_report.windowTitle(),
            "window": list(W()._last_report._fitted_to),
            "menu": [a.text() for a in backup.menu.actions() if a.text()][:3],
        }
        fakeqt.QMessageBox.ANSWER = None
        probe["restore while open"] = [backup.restore(), prompt.status.text()]
        env.win32.processes = ["System", "explorer.exe"]  # the game has closed
        fakeqt.QMessageBox.ANSWER = fakeqt.QMessageBox.StandardButton.Yes
        probe["restored"] = [backup.restore(), prompt.status.text().replace(SBX, "<SBX>")]
        with open(mw4, "rb") as stream:
            probe["file back"] = stream.read() == original
        probe["new file kept"] = os.path.isfile(account + "/new.txt")
        kept = CFG + "/backups/game_settings"
        befores = sorted(n for n in os.listdir(kept) if "before-restore" in n)
        probe["before"] = befores
        with zipfile.ZipFile(kept + "/" + befores[-1]) as archive, archive.open("s.1.0.cod26.txt") as member:
            probe["before has the changed file"] = b"DELL U2723QE" in member.read()
        fakeqt.QFileDialog.ANSWERS = [SBX + "/logs/exported"]
        exported = backup.export_zip()
        probe["export"] = [os.path.basename(exported), len(zipfile.ZipFile(exported).namelist())]
        fakeqt.QFileDialog.ANSWERS = [SBX + "/logs/game for sharing.json"]
        shared = read(backup.share_copy())
        probe["share"] = ["game_files" in shared, "images" in (shared.get("note") or {})]
        # v108.203: Export ZIP opens in Documents\SpaceNavigator Mapper\zips, the copy for sharing in
        # ...\shares; Browse for a backup ZIP (above it in the menu) opens in zips and puts the ZIP in
        # the profile as its backup.
        starts = [s for s in fakeqt.QFileDialog.STARTS if s[1] in ("Export ZIP", "Save a Copy for Sharing")]
        probe["starts"] = [[title, named(start)] for _kind, title, start in starts[-2:]]
        probe["menu"] = [a.text() for a in backup.menu._actions if a.text()]
        fakeqt.QFileDialog.ANSWERS = [exported]
        fakeqt.QMessageBox.ANSWER = fakeqt.QMessageBox.StandardButton.Yes  # replace the backup there
        browsed = backup.browse_zip()
        kept = read(game).get("game_files") or {}
        probe["browse"] = {
            "start": named(fakeqt.QFileDialog.STARTS[-1][2]),
            "entry": [browsed["name"], browsed["files"], browsed["folder"] == entry["folder"]],
            "in the file": [kept.get("name"), kept.get("files")],
            "status": prompt.status.text(),
            "zips made": os.path.isdir(DOCS + "/SpaceNavigator Mapper/zips"),
        }
        with open(SBX + "/logs/not a zip.zip", "w", encoding="utf-8") as stream:
            stream.write("plain text")
        fakeqt.QFileDialog.ANSWERS = [SBX + "/logs/not a zip.zip"]
        probe["browse bad"] = [
            backup.browse_zip(),
            prompt.status.text(),
            (read(game).get("game_files") or {}).get("name"),
        ]
        W().game_files = dict(W().game_files, pc="000000000000")
        probe["other pc"] = [backup.restore(), prompt.status.text()]
        probe["removed"] = [backup.remove_backup(), "game_files" in read(game), backup.label.text()]
        fakeqt.QMessageBox.ANSWER = None
        env.win32.processes = None
        note.reject()
        W()._v190["game backup"] = probe

    step("game settings: backup, compare, restore, export, share", game_backup)

    # --- v108.195, v108.197: the Profile Note window's check marks, Select All, saved date ---
    def note_window_195():
        S_ = importlib.import_module("spnav_mapper.ui.scaling").S
        dialog = notes.ProfileNoteDialog(W())
        strip = dialog.pictures
        probe = {
            "intro": dialog.intro.text(),
            "where": dialog.where.text(),
            "lines": [dialog.profile_line.text(), dialog.saved_line.text(), dialog.pictures_line.text()],
            "save tip": dialog.save_btn.toolTip(),
            "note box": [
                dialog.text_edit.minimumHeight(),
                dialog.text_edit.sizeHint().height(),
                S_(220),  # its least height before v108.195
                dialog.text_edit.lines_height(1) - dialog.text_edit.lines_height(0),
            ],
            "heights": [strip.scroll.maximumHeight(), strip.tile_height()],
            "tile order": [type(it.obj).__name__ for it in strip.tiles[0].layout()._items if it.kind == "w"],
            "caption width": [strip.tiles[0].caption.maximumWidth(), strip.thumb_size()[0]],
        }
        tile = strip.tiles[0]
        check = tile.select
        probe["check"] = {
            "class": type(check).__name__,
            "name": check.objectName(),
            "text": check.text(),
            "checkable": check.isCheckable(),
            "size": [
                check.maximumWidth(),
                check.maximumHeight(),
                importlib.import_module("spnav_mapper.ui.scaling").P(26),
            ],
            "on the image": check.parent() is tile.picture,
            "sheet": "#16a34a" in check.styleSheet(),
        }
        frames = [tile.styleSheet()]
        tile.picture.mousePressEvent(None)  # a click on the image ticks it
        frames.append(tile.styleSheet())
        probe["clicked"] = [check.isChecked(), strip.selected(), strip.remove_btn.isEnabled()]
        before = len(getattr(W(), "_note_viewers", []))
        tile.picture.mouseDoubleClickEvent(None)  # its second click opens it; the tick is taken back
        opened = len(getattr(W(), "_note_viewers", [])) - before
        probe["double-clicked"] = [check.isChecked(), strip.selected(), opened]
        if opened:
            W()._note_viewers[-1].close()
        probe["frames"] = ["#16a34a" in f for f in frames]
        # v108.198: an image opened in Windows' viewer, edited and saved there, comes back.
        path = pictures.open_in_windows(dialog.images[0], dialog)
        viewer_window = viewer.open_viewer(W(), dialog.images, 0, dialog)
        before_edit = [dialog.images[0]["width"], dialog.images[0]["height"]]
        with open(path, "wb") as stream:
            stream.write(pictures.png_bytes(fakeqt.QImage(1000, 500)))
        env.advance(1200)
        probe["thumb"] = [
            list(strip.thumb_size()),
            [importlib.import_module("spnav_mapper.ui.scaling").P(n) for n in (240, 180)],
        ]
        probe["edited"] = {
            "before": before_edit,
            "after": [dialog.images[0]["width"], dialog.images[0]["height"]],
            "message": strip.message.text(),
            "viewer": viewer_window.caption.text().split("   ·   ")[-1],
            "temp": os.path.basename(path).startswith("note_"),
        }
        viewer_window.close()
        # v108.197: Select All, then (all selected) Select None.
        names = [strip.select_btn.text()]
        strip.select_btn.click()
        names.append(strip.select_btn.text())
        all_selected = strip.selected()
        strip.select_btn.click()
        names.append(strip.select_btn.text())
        probe["select all"] = [names, all_selected, strip.selected()]
        dialog.text_edit.setPlainText(dialog.text_edit.toPlainText())
        dialog.save()
        saved = read(game)["note"].get("saved", "")
        again = notes.ProfileNoteDialog(W())
        probe["saved"] = [saved, again.saved_line.text(), W().profile_note_saved == saved]
        again.reject()
        probe["pressed"] = {
            "main": [
                rule
                for rule in (
                    "QPushButton:pressed",
                    "QPushButton#TargetButton:pressed",
                    "QPushButton#QuickYellow:pressed",
                    "QPushButton#SaveAsButton:pressed",
                    "QPushButton#ProfileButton:pressed",
                )
                if rule in W().styleSheet()
            ],
            "viewer": "QPushButton:pressed" in viewer.DARK_SHEET,
        }
        W()._v190["note 195"] = probe

    step("note window: check marks, Select All, saved date", note_window_195)

    # --- v108.191, v108.197: the settings captured page after page as one set ---
    def press(mask):
        env.hid.push_buttons(mask)
        env.advance(100)
        env.hid.push_buttons(0)
        env.advance(300)

    def images_in_file():
        return note_of(game).get("images", [])

    def series_pages():
        dialog = notes.ProfileNoteDialog(W())
        dialog.capture_panel.screen_combo.setCurrentIndex(
            1
        )  # the game's monitor again: the hand-picked one forgotten
        prompt = dialog.start_capture()["prompt"]
        probe0 = {"half box": hasattr(prompt, "half_chk")}  # v108.203: removed
        W()._tones.clear()
        before = len(images_in_file())
        put(2560 + 3840, 2160, 0xFF101820)  # page 1 (alone, an image of its own)
        probe = dict(
            probe0, **{"one in the file": [len(images_in_file()) - before, images_in_file()[-1].get("set")]}
        )
        put(2560 + 3840, 2160, 0xFF203040)  # scrolled: page 2; page 1 joins the set
        probe["two"] = [i.get("page") for i in images_in_file()[before:]]
        fakeqt.CLIPBOARD.put_from_windows(fakeqt.CLIPBOARD.image())  # the same, told twice at once
        env.advance(300)
        probe["echo"] = [prompt.status.text(), list(W()._tones)]
        # v108.201: the Snipping Tool's second copy, a few seconds later: nothing again, no tone.
        env.advance(2700)
        fakeqt.CLIPBOARD.put_from_windows(fakeqt.CLIPBOARD.image())
        env.advance(300)
        probe["snipping tool"] = [prompt.status.text(), list(W()._tones), prompt.count.text()]
        probe["scrolled to"] = [
            dialog.pictures.scroll._ensured is dialog.pictures.tiles[-1],
            dialog.pictures._scroll_target == len(dialog.pictures.tiles) - 1,
        ]
        env.advance(11000)
        put(2560 + 3840, 2160, 0xFF203040)  # Print Screen again, not scrolled: the same image
        probe["same"] = prompt.status.text()
        put(1600, 900, 0xFF304050)  # Alt+Print Screen: the game's window only, kept as it is
        press(1)  # the puck's Button 1 sends its keys while capturing
        probe["count"] = prompt.count.text()
        prompt.end_btn.click()
        pages = images_in_file()[before:]
        probe["pages"] = [(i.get("page"), i.get("set") == pages[0].get("set"), i["width"]) for i in pages]
        probe["tones"] = list(W()._tones)
        probe["ended"] = W()._last_image_capture["line"]
        probe["screen"] = read(game).get("capture", {}).get("screen")
        probe["half"] = read(CFG + "/ui_preferences.json").get("note_images_half")  # v108.203: never written
        dialog.reject()
        W()._v190["series"] = probe

    step("image capture: pages of one set", series_pages)

    def series_in_the_note():
        dialog = notes.ProfileNoteDialog(W())
        strip = dialog.pictures
        index = next(n for n, i in enumerate(dialog.images) if i.get("page") == 1)
        labels = [t.taken.text().split(" · ")[-1] for t in strip.tiles[index : index + 3]]
        strip.tiles[index].select.setChecked(True)
        selected = strip.selected()
        typed("Gameplay", lambda: strip.edit_caption(index + 1))  # one page's caption, its own
        captions = [i["caption"] for i in dialog.images[index : index + 3]]
        viewer_window = viewer.open_viewer(W(), dialog.images, index + 1, dialog)
        W()._v190["series note"] = {
            "labels": labels,
            "selected": [n - index for n in selected],
            "captions": captions,
            "viewer": viewer_window.caption.text().split("   ·   ")[0].split(" — ", 1)[1],
            "viewer box": viewer_window.caption_edit.text(),
        }
        viewer_window.close()
        # v108.199: the caption typed is not saved: the warning, and Close closes without it.
        fakeqt.QMessageBox.CLICK = "Close"
        try:
            dialog.reject()
        finally:
            fakeqt.QMessageBox.CLICK = None
        W()._v190["series note"]["closed"] = [dialog.isVisible(), (dialog._unsaved_box or {}).get("info")]

    step("image capture: the set in the note", series_in_the_note)

    # --- v108.199: closing the Profile Note window with changes not saved ---
    def unsaved_warning():
        QMB = fakeqt.QMessageBox
        probe = W()._v190["unsaved"] = {}
        saved_before = note_of(game)
        # Nothing changed: it closes at once, without the warning.
        dialog = notes.ProfileNoteDialog(W())
        dialog.show()
        dialog.reject()
        probe["unchanged"] = [dialog.isVisible(), getattr(dialog, "_unsaved_box", None)]
        # Text typed; the warning closed without a click (Esc and its × do nothing): still open.
        dialog = notes.ProfileNoteDialog(W())
        dialog.show()
        dialog.text_edit.setPlainText(saved_before.get("text", "") + "\nCrouch: C (Toggle).")
        dialog.important_chk.setChecked(not dialog.important_chk.isChecked())
        dialog.reject()
        probe["no click"] = [dialog.isVisible(), dialog._unsaved_box, note_of(game) == saved_before]
        probe["dropdown"] = dropdown_size()
        # Close: closed, nothing written.
        QMB.CLICK = "Close"
        try:
            dialog.reject()
        finally:
            QMB.CLICK = None
        probe["close"] = [dialog.isVisible(), note_of(game) == saved_before, W()._note_shade is None]
        # Save: written, then closed (the X of the title bar, as the Close button and Esc).
        dialog = notes.ProfileNoteDialog(W())
        dialog.show()
        dialog.text_edit.setPlainText(saved_before.get("text", "") + "\nCrouch: C (Toggle).")
        dialog.pictures.remove([0])  # an image removed too (its question answered Yes)
        QMB.CLICK = "Save"
        try:
            dialog.reject()
        finally:
            QMB.CLICK = None
        after = note_of(game)
        probe["save"] = [
            dialog.isVisible(),
            after.get("text", "").endswith("Crouch: C (Toggle)."),
            len(after.get("images") or []) - len(saved_before.get("images") or []),
            dialog._unsaved_box["info"],
        ]
        # Saved: no warning the next time.
        dialog = notes.ProfileNoteDialog(W())
        dialog.show()
        dialog.reject()
        probe["after save"] = [dialog.isVisible(), getattr(dialog, "_unsaved_box", None)]

    step("note window: closing with changes not saved", unsaved_warning)

    # --- v108.200: the note window's colours, the wheel, and editing sets ---
    def notes_images():
        return importlib.import_module("spnav_mapper.note_images")

    def notes_pictures():
        return importlib.import_module("spnav_mapper.ui.note_pictures")

    def note_window_200():
        probe = W()._v190["note 200"] = {}
        dialog = notes.ProfileNoteDialog(W())
        dialog.show()
        strip, panel = dialog.pictures, dialog.capture_panel
        sheet = W().styleSheet()
        probe["names"] = {
            b.text(): b.objectName()
            for b in (
                strip.capture_btn,
                strip.add_btn,
                strip.paste_btn,
                strip.view_btn,
                strip.compare_btn,
                strip.copy_btn,
                strip.copy_to_btn,
                strip.select_btn,
                strip.remove_btn,
                panel.backup_btn,
                dialog.save_btn,
            )
        }

        def rule(name):
            return next(line.strip() for line in sheet.splitlines() if line.strip().startswith(name + " {"))

        probe["rules"] = [rule("QPushButton#StripButton"), rule("QPushButton#GreenButton"), rule("QComboBox")]
        probe["monitor"] = panel.row_labels[0].text()
        probe["captions"] = [notes_images().CAPTION_TYPED, notes_images().CAPTION_MAX]
        # The mouse wheel over the thumbnails scrolls them sideways: a notch, one thumbnail.
        bar = strip.scroll.horizontalScrollBar()
        bar.setRange(0, 5000)
        step_px = strip.tiles[0].maximumWidth() + strip.row.spacing()

        class Wheel:
            def __init__(self, dy):
                self.dy = dy

            def type(self):
                return fakeqt.QEvent.Type.Wheel

            def angleDelta(self):
                return fakeqt.QPoint(0, self.dy)

        taken = strip._wheel.eventFilter(strip.scroll.viewport(), Wheel(-240))  # two notches toward you
        probe["wheel"] = [taken, bar.value() == 2 * step_px]
        strip._wheel.eventFilter(strip.scroll.viewport(), Wheel(120))
        probe["wheel back"] = bar.value() == step_px
        probe["other events"] = strip._wheel.eventFilter(
            strip.scroll.viewport(), fakeqt.QEvent(fakeqt.QEvent.Type.Show)
        )
        # A page of a set selected: the whole set, each with a double frame; an image alone, a thin one.
        first = next(n for n, i in enumerate(dialog.images) if i.get("set"))
        members = strip.members(first)
        lone = next(n for n, i in enumerate(dialog.images) if not i.get("set"))
        strip.tiles[members[-1]].select.setChecked(True)
        strip.tiles[lone].select.setChecked(True)
        probe["set selected"] = [strip.selected() == sorted(members + [lone]), len(members)]
        probe["frames"] = {
            "set": ["double" in strip.tiles[n].styleSheet() for n in members],
            "alone": strip.tiles[lone].styleSheet(),
            "unselected": next(t.styleSheet() for t in strip.tiles if not t.select.isChecked()),
        }
        # The right-click menu of a page and of an image alone.
        strip.tiles[members[0]]._menu()
        probe["page menu"] = [(a.text(), a.isEnabled()) for a in strip._last_menu._actions if a.text()]
        strip.tiles[lone]._menu()
        probe["alone menu"] = [(a.text(), a.isEnabled()) for a in strip._last_menu._actions if a.text()]
        strip.select_all_or_none()
        strip.select_all_or_none()  # none selected again
        # Pasted into the set: its last page.
        set_id = dialog.images[first]["set"]
        marks = {notes_images().image_mark(i) for i in dialog.images}
        put(1280, 720, 0xFF405060)
        strip.paste(into=first)
        mark = next(m for m in (notes_images().image_mark(i) for i in dialog.images) if m not in marks)

        def at():
            """Where the image pasted is now."""
            return next(n for n, i in enumerate(dialog.images) if notes_images().image_mark(i) == mark)

        def pages():
            return [
                (i.get("page"), notes_images().image_mark(i) == mark)
                for i in dialog.images
                if i.get("set") == set_id
            ]

        probe["pasted"] = [pages(), strip.message.text()]
        # The new page moved left, then taken out of the set.
        strip.move_page(at(), -1)
        probe["moved"] = pages()
        strip.take_out_of_set(at())
        out = at()
        probe["taken out"] = [pages(), dialog.images[out].get("set"), out == max(strip.members(first)) + 1]
        # Put back into the set; then it and the image alone joined into a new set.
        strip.put_into_set(out, set_id)
        probe["put back"] = pages()
        strip.take_out_of_set(at())
        out = at()
        lone = next(n for n, i in enumerate(dialog.images) if not i.get("set") and n != out)
        strip.tiles[lone].select.setChecked(True)
        strip.tiles[out].select.setChecked(True)
        joined = strip.join_selected()
        new_set = dialog.images[min(lone, out)].get("set")
        probe["joined"] = [
            joined,
            [i.get("page") for i in dialog.images if new_set and i.get("set") == new_set],
            new_set != set_id,
            strip.selected() == sorted(strip.members(at())),  # still selected, now one set
        ]
        probe["changes"] = dialog.unsaved_changes()
        # A page removed: the others numbered again; a set left with one page, an image alone.
        strip.remove([at()])
        probe["removed"] = [any(i.get("set") == new_set for i in dialog.images), [p for p, _w in pages()]]
        # Save Note writes the sets as they are now.
        dialog.save()
        kept = [i.get("page") for i in images_in_file() if i.get("set") == set_id]
        probe["saved"] = [kept, dialog.isVisible()]

    step("note window: colours, the wheel, editing sets", note_window_200)

    # --- v108.200: Image Capture saves into the selected set, or separate ---
    def capture_places():
        probe = W()._v190["places"] = {}
        dialog = notes.ProfileNoteDialog(W())
        dialog.show()
        strip = dialog.pictures
        # Nothing selected: in this capture's set, or separate (no "selected set").
        prompt = dialog.start_capture()["prompt"]
        probe["choices"] = [[b.text(), not b.isHidden(), b.isChecked()] for b in prompt.place_buttons]
        prompt.separate.setChecked(True)
        probe["one choice"] = [b.isChecked() for b in prompt.place_buttons]
        before = len(images_in_file())
        put(2560 + 3840, 2160, 0xFF506070)
        put(2560 + 3840, 2160, 0xFF607080)
        probe["separate"] = [(i.get("set"), i.get("page")) for i in images_in_file()[before:]]
        probe["separate count"] = prompt.count.text()
        prompt.end_btn.click()
        probe["separate line"] = W()._last_image_capture["line"]
        # A set selected: its next pages.
        first = next(n for n, i in enumerate(dialog.images) if i.get("set"))
        set_id = dialog.images[first]["set"]
        count = len(strip.members(first))
        strip.tiles[first].select.setChecked(True)
        prompt = dialog.start_capture()["prompt"]
        probe["selected choice"] = [prompt.selected_set.text(), not prompt.selected_set.isHidden()]
        prompt.selected_set.setChecked(True)
        put(2560 + 3840, 2160, 0xFF708090)
        put(2560 + 3840, 2160, 0xFF8090A0)
        in_file = [n for n, i in enumerate(images_in_file()) if i.get("set") == set_id]
        probe["into set"] = [[images_in_file()[n].get("page") for n in in_file], count]
        probe["together in the file"] = in_file == list(range(in_file[0], in_file[0] + len(in_file)))
        probe["in the window"] = [i.get("page") for i in dialog.images if i.get("set") == set_id]
        prompt.end_btn.click()
        probe["into line"] = W()._last_image_capture["line"]
        probe["changes"] = dialog.unsaved_changes()
        dialog.reject()

    step("image capture: into the selected set, or separate", capture_places)

    # --- v108.201: an image of a set removed alone, from the Remove button and from the viewer ---
    def remove_from_set():
        probe = W()._v190["remove 201"] = {}
        QMB = fakeqt.QMessageBox
        dialog = notes.ProfileNoteDialog(W())
        dialog.show()
        strip = dialog.pictures
        first = next(n for n, i in enumerate(dialog.images) if i.get("set"))
        set_id = dialog.images[first]["set"]
        members = strip.members(first)
        page = members[1]  # its second page, clicked: the whole set is selected
        strip.tiles[page]._picture_pressed()
        probe["selected"] = [strip.selected() == members, strip.clicked == page]
        # v108.202: the page clicked blinks, yellow then green; the set's other pages stay green.
        yellow = lambda n: "#facc15" in strip.tiles[n].styleSheet()  # noqa: E731
        blink = [[yellow(n) for n in members]]
        env.advance(notes_pictures().BLINK_MS)
        blink.append([yellow(n) for n in members])
        env.advance(notes_pictures().BLINK_MS)
        blink.append([yellow(n) for n in members])
        probe["blink"] = [blink, strip._blink_timer.isActive(), page]
        pages = lambda: len([i for i in dialog.images if i.get("set") == set_id])  # noqa: E731
        before = pages()
        # Remove: which? Cancel removes nothing.
        QMB.CLICK = "Cancel"
        try:
            strip.remove_selected()
        finally:
            QMB.CLICK = None
        probe["box"] = strip._remove_box
        probe["cancel"] = [pages() == before, strip._blink_timer.isActive()]
        # This Image: only the page clicked.
        gone = notes_images().image_mark(dialog.images[page])  # the set is still selected after Cancel
        QMB.CLICK = "This Image"
        try:
            strip.remove_selected()
        finally:
            QMB.CLICK = None
        marks = [notes_images().image_mark(i) for i in dialog.images]
        probe["this image"] = [before - pages(), gone in marks, strip.message.text(), strip.selected()]
        probe["blink after"] = [
            strip._blink_timer.isActive(),
            any(yellow(n) for n in range(len(strip.tiles))),
        ]
        probe["dropdown"] = round(
            importlib.import_module("spnav_mapper.ui.window_chrome").dropdown_font(W()).pointSizeF(), 2
        )
        # Images alone selected: the plain question, as before (no "This Image"); no blink.
        strip._remove_box = None
        lone = next(n for n, i in enumerate(dialog.images) if not i.get("set"))
        strip.tiles[lone]._picture_pressed()
        probe["alone blink"] = strip._blink_timer.isActive()
        count = len(dialog.images)
        strip.remove_selected()
        probe["alone"] = [strip._remove_box, count - len(dialog.images)]
        # The viewer's Remove: the image shown only (a page of the set), then the next is shown.
        first = next(n for n, i in enumerate(dialog.images) if i.get("set") == set_id)
        viewer_window = viewer.open_viewer(W(), dialog.images, first, dialog)
        shown = notes_images().image_mark(dialog.images[first])
        total = len(viewer_window.images)
        removed = viewer_window.remove_shown()
        probe["viewer"] = [
            removed,
            shown in [notes_images().image_mark(i) for i in dialog.images],
            len(viewer_window.images) == total - 1,
            viewer_window.remove_btn.isEnabled(),
            viewer_window.remove_btn.text(),
        ]
        # Delete in the viewer does the same.
        before_key = len(dialog.images)

        class DeleteKey:
            @staticmethod
            def key():
                return fakeqt.Qt.Key.Key_Delete

        viewer_window.keyPressEvent(DeleteKey())
        probe["delete key"] = before_key - len(dialog.images)
        viewer_window.close()
        # A viewer not opened from the note window (no owner): Remove is ghosted and does nothing.
        lone_viewer = viewer.open_viewer(W(), list(dialog.images), 0)
        probe["no owner"] = [lone_viewer.remove_btn.isEnabled(), lone_viewer.remove_shown()]
        lone_viewer.close()
        probe["changes"] = dialog.unsaved_changes()
        fakeqt.QMessageBox.CLICK = "Close"
        try:
            dialog.reject()
        finally:
            fakeqt.QMessageBox.CLICK = None

    step("note window: an image of a set removed alone", remove_from_set)
    step("exit", lambda: find_action(W(), "Options", "Exit SpaceNavigator Mapper").trigger(), 500)


def session(app):
    from fakeqt import QPushButton, QRect, QScreen, find_action, find_widget

    W = env.main_window
    env.advance(1500)
    checkpoint("startup")
    if SCRIPT == "v187":
        return v187(W)
    if SCRIPT in ("v189", "v189_again"):
        return v189(W)
    if SCRIPT == "v190":
        return v190(W)
    if SCRIPT == "v203":
        return v203(W)
    if SCRIPT == "v221":
        return v221(W)
    if SCRIPT == "tray":
        step(
            "restore from login tray",
            lambda: _tray(W()).activated.emit(fakeqt.QSystemTrayIcon.ActivationReason.DoubleClick),
            500,
        )

    step("X strokes", lambda: stroke(0, [0, 280, 0, -280, 0]))

    def yzr():
        stroke(1, [0, 300, 0], per=2)
        stroke(2, [0, 300, 0, -200, 0])
        stroke(4, [0, -200, 0])

    step("Y/Z/Ry strokes", yzr)

    def buttons():
        h = env.hid
        h.push_buttons(1)
        env.advance(100)
        h.push_buttons(0)
        env.advance(100)
        h.push_buttons(2)
        env.advance(100)
        h.push_buttons(0)
        env.advance(100)

    step("hardware buttons", buttons)

    def slots():
        p = W().axes["Z"]
        p._select_slot(0)
        env.advance(50)
        p._select_slot(1)
        env.advance(50)
        p._select_slot(2)

    step("select bind slots", slots)

    def axis_controls():
        p = W().axes["X"]
        # Right-click Bind #3 (C, minus) > NoBack + (the way back from the - side;
        # v108.161), for that bind only (v108.138).
        fakeqt.QMenu.CHOICES = ["NoBack +"]
        p.slot_btns[2].contextMenuEvent(None)
        env.advance(50)
        p.min_inc.click()
        env.advance(30)
        p.max_dec.click()
        env.advance(30)
        p.dead_inc.click()
        env.advance(30)
        p.qb_mode.choose("Tick")
        env.advance(50)
        p.qb_mode.choose("Hold")
        env.advance(50)
        p._select_slot(3)
        env.advance(30)
        p.qb_dir.choose(p.qb_dir.itemText(1))
        env.advance(30)

    step("axis panel controls", axis_controls)

    def noback_on_a_pos_bind():
        # v108.161: a POS bind offers only NoBack - (its way back); turn it off and on.
        fakeqt.QMenu.CHOICES = ["NoBack -"]
        W().axes["X"].slot_btns[0].contextMenuEvent(None)
        fakeqt.QMenu.CHOICES = ["NoBack -"]
        W().axes["X"].slot_btns[0].contextMenuEvent(None)

    step("noback - on a POS bind", noback_on_a_pos_bind)

    def noback_follows_the_bind_dir():
        # v108.161: C (NEG, NoBack on its - side) made POS: NoBack moves to its + side;
        # an older profile's NoBack - on a POS bind (D) counts for its + side.
        p = W().axes["X"]
        p._select_slot(2)
        p.qb_dir.choose("POS (+)")
        moved = [p.binds[2]["noback_plus"], p.binds[2]["noback_minus"]]
        p.qb_dir.choose("NEG (-)")
        back = [p.binds[2]["noback_plus"], p.binds[2]["noback_minus"]]
        cfg = p.get_config()
        cfg["binds"][3].update(direction="Plus", combo=["d"], noback_plus=False, noback_minus=True)
        p.set_config(cfg)
        loaded = [p.binds[3]["noback_plus"], p.binds[3]["noback_minus"]]
        cfg["binds"][3].update(direction=None, combo=None, noback_plus=False, noback_minus=False)
        p.set_config(cfg)
        W()._noback_follow = {"moved": moved, "back": back, "loaded": loaded}

    step("noback follows the bind dir", noback_follows_the_bind_dir)

    def bind_menu_of_a_tick():
        # v108.162: a Tick bind's menu has no NoBack; no separators; it opens with its
        # left edge at the button's right edge.
        out = {}
        for axis, idx in (("Z", 1), ("X", 0)):
            p = W().axes[axis]
            fakeqt.QMenu.CHOICES = []
            p.slot_btns[idx].contextMenuEvent(None)
            menu = p._bind_menu
            button = p.slot_btns[idx]
            corner = button.mapToGlobal(fakeqt.QPoint(button.width(), 0))
            out[f"{axis} #{idx + 1} {p.binds[idx]['mode']}"] = {
                "items": [a.text() for a in menu.actions()],
                "separators": sum(1 for a in menu.actions() if a._sep),
                "at": [menu.exec_pos.x(), menu.exec_pos.y()],
                "button right top": [corner.x(), corner.y()],
            }
        W()._menu_check = out

    # settle=0: no time passes, so the later steps' timers keep their phase.
    step("bind menu of a tick", bind_menu_of_a_tick, settle=0)

    def macro_on_rz():
        # v108.141: Mode = Macro, as the editor's Save leaves it.
        p = W().axes["Rz"]
        p._select_slot(0)
        p.qb_dir.choose("POS (+)")
        p.qb_mode.choose("Macro")
        p.set_macro(0, [{"tap": ["q"]}, {"delay": 100}, {"tap": ["w"]}])

    step("macro bind on Rz", macro_on_rz)
    step("Rz macro stroke", lambda: stroke(5, [0, 200, 200, 200, 0]), 400)
    step("X stroke after edits", lambda: stroke(0, [0, 300, 0, -300, 0]))

    def comments():
        W().comment1.type_text("Quicksave!")
        W().axes["X"].slot_comments[0].type_text("first")

    step("comments", comments)

    def reset_from_bind_menu(name, bind):
        fakeqt.QMenu.CHOICES = [f"Reset {name} axis"]
        W().axes[name].slot_btns[bind].contextMenuEvent(None)

    # v108.139: Reset is only in the Bind buttons' right-click menu.
    step("reset axis", lambda: reset_from_bind_menu("Y", 2))
    step("reset axis from a bind's menu", lambda: reset_from_bind_menu("Ry", 0))

    def save_reload(name=None, answer=1):
        """Click Save/Reload; its prompt (v108.148) is answered with `name` typed, OK (1) or Cancel (0)."""
        dialogs = sys.modules["spnav_mapper.ui.save_reload_dialog"].SaveReloadDialog
        seen = {}

        def exec_(dialog):
            if name is not None:
                dialog.name_edit.setText(name)
            seen.update(
                title=dialog.windowTitle(),
                name=dialog.name_edit.text(),
                note=dialog.note.text(),
                enabled=dialog.save_btn.isEnabled(),
            )
            return answer

        saved_exec = dialogs.exec
        dialogs.exec = exec_
        try:
            # The editor's button: not the prompt's own (it says Save/Reload too).
            find_widget(W().centralWidget(), QPushButton, text="Save/Reload").click()
        finally:
            dialogs.exec = saved_exec
        W()._save_reload_probe = seen

    # v108.142: Save/Reload asks first; Cancel saves nothing.
    step("save/reload cancelled", lambda: save_reload(answer=0), 400)
    step("save/reload", lambda: save_reload(), 400)

    def save_as():
        fakeqt.QFileDialog.ANSWERS = [CFG + "/copy.json"]
        find_widget(W(), QPushButton, text="Save as").click()

    step("save as", save_as)

    def load():
        fakeqt.QFileDialog.ANSWERS = [CFG + "/game.json"]
        find_widget(W(), QPushButton, text="Load").click()

    step("load", load)
    # v108.129 has no Refresh button: the list refreshes in the background.
    step("refresh", lambda: W()._maybe_auto_refresh_windows(), 600)
    step("target button", lambda: W().target_btn.click())
    step("target button again", lambda: W().target_btn.click())
    step("LED on", lambda: find_action(W(), "Options", "Device LED").trigger())
    step("LED off", lambda: find_action(W(), "Options", "Device LED").trigger())

    def menus_and_tips():
        # v108.165: Auto-Profiles has no Tap dwell (ms)… and no separator lines;
        # every item of every menu (and the tray menu) has a hover tip.
        win = W()
        menus = {a.text(): a.menu() for a in win.menuBar().actions() if a.menu() is not None}
        menus["tray"] = win._tray_menu
        for menu in list(menus.values()):
            menu.aboutToShow.emit()  # the items a menu fills in as it opens
        untipped, shown = [], []

        def walk(menu, path):
            shown.append([path, bool(getattr(menu, "_tips_visible", False))])
            for action in menu.actions():
                if action.isSeparator():
                    continue
                if not action.toolTip() or action.toolTip() == action.text():
                    untipped.append(f"{path} > {action.text()}")
                if action.menu() is not None:
                    action.menu().aboutToShow.emit()
                    walk(action.menu(), f"{path} > {action.text()}")

        for title, menu in menus.items():
            walk(menu, title)
        auto = menus["Auto-Profiles"]
        x = win.axes["X"]
        controls = {
            "Bind Dir": x.qb_dir,
            "Mode": x.qb_mode,
            "Min%": x.min_text,
            "Max%": x.max_text,
            "DZone": x.dead_lbl,
            "-": x.min_dec,
            "+": x.max_inc,
            "Button 1": win.key1_btn,
            "Button 2": win.key2_btn,
            "Target": win.target_btn,
        }
        for button in win._profile_buttons.buttons:
            controls[button.text()] = button
        controls["Tap Dwell"] = x.tap_lbl
        # v108.166: Tap Dwell, above DZone, greyed out for Hold and Release-only.
        was = x.qb_mode.currentText()
        tap = {}
        for mode in ("Hold", "Release-only", "Press/Release", "Press/Repeat", "Tick", "Macro"):
            x.qb_mode.choose(mode)
            tap[mode] = [x.tap_lbl.isEnabled(), x.tap_dec.isEnabled(), x.tap_inc.isEnabled()]
        x.qb_mode.choose("Press/Release")
        x.tap_inc.click()
        x.tap_inc.click()
        tap["after + +"] = [x.tap_lbl.text(), x.binds[x.selected_index]["tap_ms"]]
        tap["saved"] = x.get_config()["binds"][x.selected_index].get("tap_ms")
        # v108.167: Press/Repeat taps no sooner than the Tap Dwell plus 30 ms (the key up).
        x.qb_mode.choose("Press/Repeat")
        notes = {}
        for every in ("60", "100"):
            x.qb_repeat.setCurrentText(every)
            notes[every] = [x.repeat_note.text(), bool(x.repeat_note.toolTip())]
        tap["repeat notes"] = notes
        x.qb_mode.choose("Press/Release")
        for _ in range(60):
            x.tap_dec.click()
        tap["at the bottom"] = x.tap_lbl.text()
        x.binds[x.selected_index]["tap_ms"] = 45
        x.qb_mode.choose(was)
        tap["hold not saved"] = (
            "tap_ms" in x.get_config()["binds"][x.selected_index] if was == "Hold" else None
        )
        tap["grid"] = [x.tap_lbl.text(), x.dead_lbl.text()]
        # v108.168: greyed out, a − / + keeps its sign's size. (v108.187: in Release-only;
        # in Hold the line is the bind's Min Hold.)
        x.qb_mode.choose("Release-only")
        tap["ghost glyph"] = [
            "font-size:" in x.tap_dec.styleSheet(),
            "rgba(75,85,99,0.5)" in x.tap_dec.styleSheet(),
        ]
        tap["ghost label"] = x.tap_lbl.styleSheet()
        # v108.169: every style of these is for the widget only (".QPushButton { … }"),
        # so it does not reach its tip.
        tap["own styles"] = sorted(
            {
                w.styleSheet().split("{")[0].strip()
                for w in (x.tap_dec, x.tap_lbl, x.min_inc, x.dead_dec, x.repeat_note, win.title_label)
            }
        )
        x.qb_mode.choose(was)
        profile = win.profile_button
        tap["profile button"] = [
            type(profile).__name__,
            profile.objectName(),
            profile.text(),
            profile.font().italic(),
            bool(profile.toolTip()),
        ]
        win._menu_tips_check = {
            "tap dwell": tap,
            "controls without a tip": [name for name, w in controls.items() if not w.toolTip()],
            "step glyphs": [x.min_dec.text(), x.min_inc.text()],
            "step glyph px": x.min_dec.styleSheet().split("font-size:")[-1].split("px")[0],
            "auto-profiles": [a.text() for a in auto.actions()],
            "separators": sum(a.isSeparator() for a in auto.actions()),
            "untipped": untipped,
            "tips shown": [p for p, on in shown if not on],
        }

    step("tap dwell", menus_and_tips)
    step(
        "open auto_profiles.json",
        lambda: find_action(W(), "Auto-Profiles", "Open auto_profiles.json…").trigger(),
    )
    step("open folder", lambda: find_action(W(), "Auto-Profiles", "Open Auto-Profiles Folder…").trigger())
    step("reload auto-profiles", lambda: find_action(W(), "Auto-Profiles", "Reload Auto-Profiles").trigger())

    def switch_menu():
        sub = find_action(W(), "Auto-Profiles", "Switch to…")._submenu
        if sub is not None:
            sub.aboutToShow.emit()
            acts = [a for a in sub._actions if not a._sep]
            if acts:
                acts[0].trigger()

    step("switch to…", switch_menu)

    def pick_target():
        # v108.193: listed by its program's name (game.exe has no version information here).
        fakeqt.QMenu.CHOICES = ["game.exe"]
        W().profile_button.click()  # v108.169: "Profile:" is a button

    step("pick target", pick_target, 1500)

    def auto_load():
        W().auto_chk.choose("Auto Load")
        env.advance(300)
        env.win32.foreground = 0x5002
        env.advance(2500)
        env.win32.foreground = 0x5001
        env.advance(2500)

    step("auto-load switching", auto_load)
    step("auto mode manual", lambda: W().auto_chk.choose("Manual On"))

    MAPPER_WINDOW = (0x5009, "SpaceNavigator Mapper — game", env.win32.my_pid, entry)

    def mapper_in_front():
        # v108.144: Manual On sends nothing while the Mapper itself is in front.
        env.win32.windows.append(MAPPER_WINDOW)
        env.win32.foreground = MAPPER_WINDOW[0]
        stroke(0, [0, 300, 0])

    def game_in_front():
        env.win32.windows.remove(MAPPER_WINDOW)
        env.win32.foreground = 0x5001
        stroke(0, [0, 300, 0])

    step("manual: Mapper in front", mapper_in_front)
    step("manual: game in front", game_in_front)

    # v108.147: Auto Load ignores the Mapper's own window. A profile edited
    # there is not reloaded on going back to the game, and Switch to… lists
    # the target's profiles, not the Mapper's (none).
    RACER = (0x5004, "Racer", 779, "C:/Games/Racer/racer.exe")

    def racer_in_front():
        racer = json.loads(json.dumps(PROFILE))
        racer.update(comment1="Racer", auto_select_mode="Auto Load", auto_mode=True, target_exe=RACER[3])
        with open(CFG + "/racer.json", "w", encoding="utf-8") as f:
            json.dump(racer, f, indent=2)
        rules_path = CFG + "/auto_profiles.json"
        with open(rules_path, encoding="utf-8") as f:
            rules = json.load(f)
        rules["groups"].append(
            {
                "name": "Racer",
                "enabled": True,
                "match": {"exe": ["racer.exe"]},
                "profiles": [{"path": "racer.json", "priority": 0, "enabled": True}],
            }
        )
        with open(rules_path, "w", encoding="utf-8") as f:
            json.dump(rules, f, indent=2)
        os.utime(rules_path, (2_000_000_000, 2_000_000_000))  # a new modification time: reloaded
        env.win32.windows.append(RACER)
        W().auto_chk.choose("Auto Load")
        env.win32.foreground = RACER[0]
        env.advance(2500)

    def edit_in_mapper():
        env.win32.windows.append(MAPPER_WINDOW)
        env.win32.foreground = MAPPER_WINDOW[0]
        W().comment1.setText("edited in the Mapper")
        env.advance(2500)

    def back_to_racer():
        env.win32.windows.remove(MAPPER_WINDOW)
        env.win32.foreground = RACER[0]
        env.advance(2500)

    def switch_with_mapper_in_front():
        env.win32.windows.append(MAPPER_WINDOW)
        env.win32.foreground = MAPPER_WINDOW[0]
        sub = find_action(W(), "Auto-Profiles", "Switch to…")._submenu
        sub.aboutToShow.emit()
        W()._switch_probe = [a.text() for a in sub._actions if not a._sep]
        env.win32.windows.remove(MAPPER_WINDOW)
        env.win32.foreground = 0x5001

    step("auto load: racer in front", racer_in_front)
    step("auto load: edit in the Mapper", edit_in_mapper)
    step("auto load: back to the game", back_to_racer)
    step("switch to… with the Mapper in front", switch_with_mapper_in_front)
    step("auto mode manual again", lambda: W().auto_chk.choose("Manual On"))

    # v108.149: Options > Axis History records the axes and shows them as a graph.
    def paint_history():
        window = W()._axis_history_window
        window.refresh()
        for lane in window.lanes:
            lane.paintEvent(None)  # paints without errors

    def history_on():
        find_action(W(), "Options", "Axis History").trigger()
        stroke(0, [0, 300, 0, -250, 0])
        paint_history()

    def history_for_ry():
        fakeqt.QMenu.CHOICES = ["Axis History…"]
        try:
            W().axes["Ry"].contextMenuEvent(None)
        finally:
            fakeqt.QMenu.CHOICES = []

    def history_csv():
        window = W()._axis_history_window
        window.set_axes(["X", "Ry"])
        fakeqt.QFileDialog.ANSWERS = [CFG + "/x_history.csv"]
        window.export()  # v108.187: the CSV and, beside it, the chart report

    def history_together():
        # v108.155: the axes shown on one graph
        W()._axis_history_window.axis_checks["Y"].setChecked(True)
        W()._axis_history_window.layout_box.setCurrentText("One graph")
        paint_history()

    def history_separate_larger():
        W()._axis_history_window.layout_box.setCurrentText("Separate graphs")
        W()._axis_history_window.step_text_size(+1)
        paint_history()

    def history_all():
        W()._axis_history_window.all_btn.click()  # v108.156: all on (green) / all off (red)

    def history_right_click_rx():
        fakeqt.QMenu.CHOICES = ["Axis History…"]
        try:
            W().axes["Rx"].contextMenuEvent(None)
        finally:
            fakeqt.QMenu.CHOICES = []

    def history_reopen():
        from spnav_mapper.ui.axis_history_window import reopen_axis_history

        W()._axis_history_window.close()
        reopen_axis_history(W())  # what start-up does when it was open at the last exit

    def history_mapper_in_front():
        # v108.156: the Mapper (its history window) in front: no keys are sent,
        # and the history marks what the binds would have sent.
        env.win32.windows.append(MAPPER_WINDOW)
        env.win32.foreground = MAPPER_WINDOW[0]
        try:
            stroke(0, [0, 300, 0, -250, 0])
        finally:
            env.win32.windows.remove(MAPPER_WINDOW)
            env.win32.foreground = 0x5001

    def history_nested_binds():
        # v108.160: Bind #1 (A) up to 100%: it is still in its band on the way back,
        # so it would send nothing more without NoBack either: no "held" mark.
        binds = W().axes["X"].binds
        binds[0]["max"] = 100
        try:
            stroke(0, [0, 300, 0])
        finally:
            binds[0]["max"] = 40

    step("axis history on", history_on)
    step("axis history: Mapper in front", history_mapper_in_front)
    step("axis history: nested binds", history_nested_binds)
    step("axis history: right-click Ry", history_for_ry)
    step("axis history: one graph", history_together)
    step("axis history: separate, larger text", history_separate_larger)
    step("axis history: save as CSV", history_csv)
    step("axis history: All, some shown", history_all)
    step("axis history: All, all shown", history_all)
    step("axis history: window closed", lambda: W()._axis_history_window.close())
    step("axis history: stopped", lambda: stroke(0, [0, 200, 0]))
    step("axis history: right-click Rx", history_right_click_rx)
    step("axis history: reopened at start", history_reopen)
    step("axis history off", lambda: find_action(W(), "Options", "Axis History").trigger())

    # v108.157: the Target is on for the current profile while Axis History is open.
    def history_target_stroke():
        env.win32.foreground = int(W()._axis_history_window.winId())
        try:
            stroke(0, [0, 300, 0])
        finally:
            env.win32.foreground = 0x5001

    step("history target: mode Off", lambda: W().auto_chk.choose("Off"))
    step("history target: window opened", lambda: find_action(W(), "Options", "Axis History").trigger())
    step("history target: stroke, window in front", history_target_stroke)
    step("history target: window closed", lambda: W()._axis_history_window.close())
    step("history target: Manual On again", lambda: W().auto_chk.choose("Manual On"))
    step("title click minimizes", lambda: W().title_label.mousePressEvent(None), 100)
    step("taskbar restore", lambda: W().showNormal(), 100)

    def maximize():
        # v108.151: Win+Up or snapping to the top edge maximizes; the Mapper undoes it.
        W().showMaximized()
        W().changeEvent(fakeqt.QEvent(fakeqt.QEvent.Type.WindowStateChange))

    step("maximize is undone", maximize, 100)

    def readme_choice(choice, close_window=False):
        # v108.217: the README and the GitHub page are in the Help menu (v108.146 to
        # v108.216: the title's right-click drop-down).
        viewer = getattr(W(), "_readme_viewer", None)
        if close_window and viewer is not None:
            viewer.close()
        menu = W().help_menu
        W()._help_opened = True
        menu.aboutToShow.emit()
        if choice:
            next(a for a in menu.actions() if a.text() == choice).trigger()

    step("Help menu opened", lambda: readme_choice(None), 100)
    step("Help: README PDF", lambda: readme_choice("Open README (PDF)"), 100)
    step(  # v108.215
        "Help: GitHub page",
        lambda: readme_choice("https://github.com/MudMan54/SpaceNavigatorMapper"),
        100,
    )

    def readme_without_pdf_viewer():
        # No program opens PDF files: the README window opens instead.
        import os as os_module

        def refuse(*_args, **_kwargs):
            raise OSError("No application is associated with the specified file")

        opener = os_module.startfile
        os_module.startfile = refuse
        try:
            readme_choice("Open README (PDF)")
            env.advance(100)
        finally:
            os_module.startfile = opener

    step("Help: no PDF viewer", readme_without_pdf_viewer)
    step(
        "Help: README window",
        lambda: readme_choice("Open README in a window", close_window=True),
        100,
    )

    # v108.150: the README window's Text size, remembered.
    def readme_reopened():
        W()._readme_viewer.close()
        W()._readme_viewer = None
        readme_choice("Open README in a window")

    step("README window: text 150%", lambda: W()._readme_viewer.size_box.setCurrentText("150%"))
    step("README window: A+ twice", lambda: [W()._readme_viewer.step_text_size(+1) for _ in range(2)])
    step("README window: reopened", readme_reopened, 100)
    step("README window: back to 100%", lambda: W()._readme_viewer.set_text_size(1.0))

    def delete_linked_program(answer):
        # v108.145: the Profile drop-down's first entry unlinks the target program.
        fakeqt.QMessageBox.ANSWER = answer
        fakeqt.QMenu.CHOICES = ["Delete Linked Program"]
        try:
            W()._show_target_picker(None)
        finally:
            fakeqt.QMessageBox.ANSWER = None
            fakeqt.QMenu.CHOICES = []

    step("unlink program cancelled", lambda: delete_linked_program(fakeqt.QMessageBox.StandardButton.No), 200)
    step("delete linked program", lambda: delete_linked_program(fakeqt.QMessageBox.StandardButton.Yes), 400)

    # v108.148: Save/Reload's prompt can change the file name.
    def rename_setup():
        W()._load_config_from_path(CFG + "/game.json")
        W().comment2.setText("Renamed copy")

    step("save/reload: load game.json", rename_setup, 200)
    step("save/reload: a settings name is refused", lambda: save_reload("last_config"), 400)
    step("save/reload as a new name", lambda: save_reload("game race.json"), 400)
    step("save/reload: same name again", lambda: save_reload(), 400)

    def second_monitor():
        s2 = QScreen(r"\\.\DISPLAY2", QRect(2560, 0, 1920, 1080), QRect(2560, 0, 1920, 1040), 96.0, 1.25)
        fakeqt.QCoreApplication._screens.append(s2)
        W().windowHandle().setScreen(s2)

    step("moved to second monitor", second_monitor, 800)
    step("minimize", lambda: find_action(W(), "Options", "Minimize to Taskbar").trigger())
    step(
        "restore from tray",
        lambda: _tray(W()).activated.emit(fakeqt.QSystemTrayIcon.ActivationReason.DoubleClick),
    )
    step(
        "autostart on",
        lambda: find_action(W(), "Options", "Auto-start in System Tray with Windows").trigger(),
    )
    step(
        "autostart off",
        lambda: find_action(W(), "Options", "Auto-start in System Tray with Windows").trigger(),
    )
    step("close-to-tray on", lambda: find_action(W(), "Options", "Close to System Tray").trigger())
    step("close (to tray)", lambda: W().close())

    def second_launch():
        # What a second launch posts (single_instance); see v108.137. v108.205: the main
        # window's subclass (ui/window_messages.py) sees it, as Windows would hand it over.
        import ctypes

        from spnav_mapper.single_instance import restore_message_id

        ctypes.windll.user32.PostMessageW(int(W().winId()), restore_message_id(), 0, 0)

    step("second launch shows it", second_launch, 500)
    step("close-to-tray off", lambda: find_action(W(), "Options", "Close to System Tray").trigger())
    if SCRIPT == "restart":
        step("display 110%", lambda: find_action(W(), "Display", "110%").trigger(), 500)
    elif SCRIPT == "restart_tray":
        step("close-to-tray on again", lambda: find_action(W(), "Options", "Close to System Tray").trigger())
        step("display 110% with close-to-tray", lambda: find_action(W(), "Display", "110%").trigger(), 500)
    elif SCRIPT == "switch":
        # v108.165: a profile picked with Switch to… stays for that program.
        def two_racer_profiles():
            racer2 = json.loads(json.dumps(PROFILE))
            racer2.update(comment1="Racer two", auto_select_mode="Auto Load", auto_mode=True)
            with open(CFG + "/racer2.json", "w", encoding="utf-8") as f:
                json.dump(racer2, f, indent=2)
            rules_path = CFG + "/auto_profiles.json"
            with open(rules_path, encoding="utf-8") as f:
                rules = json.load(f)
            racer_rule = next(g for g in rules["groups"] if g["name"] == "Racer")
            racer_rule["profiles"] = [
                {"path": "racer.json", "priority": 0, "enabled": True},
                {"path": "racer2.json", "priority": 1, "enabled": True},
            ]
            with open(rules_path, "w", encoding="utf-8") as f:
                json.dump(rules, f, indent=2)
            os.utime(rules_path, (2_000_000_100, 2_000_000_100))
            W().auto_chk.choose("Auto Load")
            env.win32.foreground = 0x5001  # the game, then the racer
            env.advance(2500)
            W().auto_chk.choose("Auto Load")  # game.json is a Manual On profile
            env.win32.foreground = RACER[0]
            env.advance(2500)

        def pick_second():
            env.win32.windows.append(MAPPER_WINDOW)
            env.win32.foreground = MAPPER_WINDOW[0]
            sub = find_action(W(), "Auto-Profiles", "Switch to…")._submenu
            sub.aboutToShow.emit()
            next(a for a in sub._actions if a.text().startswith("racer2.json")).trigger()
            env.advance(1000)

        def racer_again():
            if MAPPER_WINDOW in env.win32.windows:
                env.win32.windows.remove(MAPPER_WINDOW)
            env.win32.foreground = RACER[0]
            env.advance(2500)

        def game_again():
            env.win32.foreground = 0x5001
            env.advance(2500)
            W().auto_chk.choose("Auto Load")  # game.json is a Manual On profile

        def reload_rules():
            find_action(W(), "Auto-Profiles", "Reload Auto-Profiles").trigger()
            env.advance(2500)

        step("switch: racer in front", two_racer_profiles)
        step("switch: racer2 picked", pick_second)
        step("switch: back to the racer", racer_again)
        step("switch: the game", game_again)
        step("switch: the racer again", racer_again)
        step("switch: rules reloaded", reload_rules)

        # v108.170: two profiles saved with the same target are both in Switch to….
        def two_profiles_one_target():
            W().auto_chk.choose("Manual On")
            W()._load_config_from_path(CFG + "/game.json")
            fakeqt.QFileDialog.ANSWERS = [CFG + "/game_two.json"]
            W().save_config()
            env.advance(300)
            env.win32.windows.append(MAPPER_WINDOW)
            env.win32.foreground = MAPPER_WINDOW[0]
            sub = find_action(W(), "Auto-Profiles", "Switch to…")._submenu
            sub.aboutToShow.emit()
            W()._switch_probe = [a.text() for a in sub._actions if not a._sep]
            env.win32.windows.remove(MAPPER_WINDOW)
            env.win32.foreground = 0x5001

        step("switch: two profiles, one target", two_profiles_one_target)

        # v108.171: in Auto Load, the first change warns and offers Manual On; going
        # back to the game keeps a loaded profile of the game (and its changes).
        def boxes_since(first):
            return [e[3] for e in env.effects[first:] if e[1] == "message-box"]

        def edit_in_auto_load(answer):
            def run():
                W().auto_chk.choose("Auto Load")
                env.advance(300)
                env.win32.windows.append(MAPPER_WINDOW)
                env.win32.foreground = MAPPER_WINDOW[0]
                first = len(env.effects)
                fakeqt.QMessageBox.ANSWER = answer
                x = W().axes["X"]
                x.min_inc.click()
                env.advance(50)
                x.min_inc.click()  # a second change: no second warning
                env.advance(50)
                fakeqt.QMessageBox.ANSWER = None
                W()._edit_probe = {"boxes": boxes_since(first), "mode": W().auto_chk.mode()}
                env.win32.windows.remove(MAPPER_WINDOW)
                env.win32.foreground = 0x5001

            return run

        def back_to_the_game_keeps_changes():
            W().auto_chk.choose("Auto Load")
            env.advance(300)
            x = W().axes["X"]
            before = x.binds[x.selected_index]["min"]
            env.win32.windows.append(MAPPER_WINDOW)
            env.win32.foreground = MAPPER_WINDOW[0]
            fakeqt.QMessageBox.ANSWER = fakeqt.QMessageBox.StandardButton.No
            x.min_inc.click()
            env.advance(50)
            fakeqt.QMessageBox.ANSWER = None
            env.win32.windows.remove(MAPPER_WINDOW)
            env.win32.foreground = 0x5001  # the game: game_two.json is one of its profiles
            env.advance(3000)
            W()._edit_probe = {
                "loaded": os.path.basename(W().profile_path or ""),
                "changed min kept": x.binds[x.selected_index]["min"] == before + 1,
            }

        step(
            "edit: Auto Load warns, Manual On chosen",
            edit_in_auto_load(fakeqt.QMessageBox.StandardButton.Yes),
        )
        step("edit: Auto Load kept", edit_in_auto_load(fakeqt.QMessageBox.StandardButton.No))
        step("edit: back to the game keeps the changes", back_to_the_game_keeps_changes)
        step("exit", lambda: find_action(W(), "Options", "Exit SpaceNavigator Mapper").trigger(), 500)
    elif SCRIPT == "tray_exit":
        step("close-to-tray on again", lambda: find_action(W(), "Options", "Close to System Tray").trigger())
        # v108.210: X first, so the tray's Exit finds the editor hidden (Qt 6 then
        # does not end the program by itself; the Mapper asks it to).
        step("X hides it in the tray", lambda: W().close())
        step(
            "tray menu exit",
            lambda: next(
                a for a in _tray(W()).contextMenu().actions() if a.text() == "Exit SpaceNavigator Mapper"
            ).trigger(),
            500,
        )
    else:
        step("exit", lambda: find_action(W(), "Options", "Exit SpaceNavigator Mapper").trigger(), 500)


env.session = session
sys.argv = [entry] + (["--start-in-tray"] if SCRIPT == "tray" else [])
os.chdir(SBX)
if KIND == "single":
    sys.path.insert(0, SBX)
    g = {"__name__": "spnav_single", "__file__": entry}
    exec(compile(open(entry, encoding="utf-8").read(), entry, "exec"), g)
else:
    sys.path.insert(0, SBX)
try:
    from spnav_mapper.bootstrap import launch

    code = launch()
except SystemExit as exc:
    code = exc.code
except BaseException:
    CHECKPOINTS.append({"label": "LAUNCH FAILURE", "trace": traceback.format_exc()})
    code = None
CHECKPOINTS.append({"label": "exit", "code": code, "errors": list(env.errors)})
text = json.dumps(CHECKPOINTS, indent=1, default=repr)
text = text.replace(SBX, "<SBX>").replace(os.path.basename(entry), "<ENTRY>")
with open(OUT, "w", encoding="utf-8") as f:
    f.write(text)
print("checkpoints:", [c["label"] for c in CHECKPOINTS])
