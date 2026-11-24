"""The camera button beside Load, and its prompt: a screenshot of the game into the note (v108.190).

The camera button asks first. Its prompt shows a preview of the monitor it
is about to capture and lets another be chosen, reads the display mode from
the game's own settings file (chosen with Browse… and kept in the profile),
and warns when the game runs in exclusive fullscreen: a screenshot then
comes out black, and a click on the Mapper minimizes the game. For the
formats whose file lists its own choices, "Switch to Borderless at next
launch" changes the file's Display Mode once the game has fully closed (it
rewrites the file when it exits), after a backup.

Capture hides the prompt, brings the game's window to the front and takes
the screenshot; Capture in 5 s leaves time to click back into the game. The
picture goes into the loaded profile's note and is written into its file at
once.

Which monitor, in order: the one chosen by hand for this profile, the one
the game's window is on, the one the settings file names (its "Monitor"
line, matched to the names Windows gives the monitors), the one the Mapper
is not on.

v108.191: the game's settings are captured as a set of pages, in order,
from the first page to the last tab. With "Several pages" ticked, the
capture is page 1; then, back in the game, the puck's Button 1 takes each
next page (scrolled down, or the next tab) and Button 2 ends the series, whatever keys they are bound to (their keys are not sent
meanwhile, as for Axis History's Button 1). A beep says each page was taken,
two beeps that the series ended. The pages go into the note together when it
ends: after Button 2, after MAX_PAGES pages, after SERIES_IDLE_S seconds
without a press, or when the Mapper exits.
"""

import os
import time

from PyQt5.QtCore import QSize, Qt, QTimer
from PyQt5.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from .. import game_files as gf
from .. import game_settings as gs
from ..note_images import MAX_PAGES, SHRINK_WIDTH, image_mark, new_set_id
from ..paths import CONFIG_DIR
from ..win32 import (
    bring_to_front,
    documents_folder,
    exclusive_fullscreen_now,
    monitor_friendly_names,
    program_running,
    program_windows,
    window_exists,
    window_monitor_name,
)
from .scaling import S
from .widgets import ScaledHeaderButton

CAMERA_TIP = (
    "Screenshot for the profile's note: captures the game's screen into this profile's note "
    "(it asks first, and shows which monitor).\nThe note (right-click on the profile name) shows the "
    "screenshots; a double-click opens one."
)
SETTLE_MS = 450  # after the prompt has gone and the game is in front, before the capture
DELAY_S = 5  # Capture in 5 s
PENDING_CHECK_MS = 3000  # how often a waiting switch to Borderless looks whether the game has closed
QUIET_CHECKS = 2  # the game not running at this many checks in a row: it has finished writing its file
BACKUP_FOLDER = ("backups", "game_settings")
SERIES_PREFERENCE = "capture_pages"  # ui_preferences.json: Several pages ticked last time
SERIES_NEXT, SERIES_END = 1, 2  # the puck's buttons during a series
SERIES_SETTLE_MS = 250  # after Button 1, before the page is captured (the list may still be moving)
SERIES_IDLE_S = 120  # no press for this long: the series ends (and is kept)
FILE_FILTER = "Game settings (*.txt *.txt0 *.txt1 *.cst *.ini *.cfg PROFSAVE_profile);;All files (*)"


def camera_icon(size, colour="#e5e7eb"):
    """A camera drawn in code (no icon file): body, viewfinder bump and lens."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor(colour))
        pen.setWidthF(max(1.5, size / 14.0))
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        w = h = float(size)
        painter.drawRoundedRect(
            int(w * 0.08), int(h * 0.30), int(w * 0.84), int(h * 0.56), w * 0.10, w * 0.10
        )
        painter.drawRect(int(w * 0.34), int(h * 0.16), int(w * 0.32), int(h * 0.14))
        painter.drawEllipse(int(w * 0.33), int(h * 0.40), int(w * 0.34), int(w * 0.34))
        painter.setBrush(QColor(colour))
        painter.drawEllipse(int(w * 0.73), int(h * 0.37), max(2, int(w * 0.07)), max(2, int(w * 0.07)))
    finally:
        painter.end()
    return QIcon(pixmap)


def fit_camera_icon(button, part=0.72):
    """Size the camera icon to its button (v108.193): `part` of the button's height, drawn at that size."""
    side = max(12, int(button.height() * part))
    if getattr(button, "_spnav_icon_side", 0) != side:
        button.setIcon(camera_icon(side))
        button.setIconSize(QSize(side, side))
        button._spnav_icon_side = side
    return side


def make_camera_button(win):
    """The camera button: the same height and style as Load, a camera instead of a word."""
    from .scaling import set_readable_height

    button = ScaledHeaderButton("")
    button.setObjectName("CameraButton")
    button.setIcon(camera_icon(S(32)))
    button.setIconSize(QSize(S(30), S(30)))
    button.setToolTip(CAMERA_TIP)
    button.setAccessibleName("Screenshot for the profile note")
    set_readable_height(button, S(48))
    button.clicked.connect(lambda _checked=False: open_capture(win))
    win._camera_btn = button
    return button


# --- Where things are -----------------------------------------------------------


def user_folders():
    """The placeholders' folders on this PC (Documents as Windows has it)."""
    return gs.user_folders(documents_folder())


def settings_file(win):
    """The real path, on this PC, of the profile's game settings file ("" when none is chosen)."""
    portable = getattr(win, "capture_settings", {}).get("settings_file", "")
    return gs.from_portable(portable, user_folders()) if portable else ""


def target_exe(win):
    """The profile's target program, or ""."""
    try:
        return win._target_program_path() or win.target_exe_path or ""
    except (AttributeError, OSError):
        return getattr(win, "target_exe_path", "") or ""


def game_window(win):
    """The game's window: the target window when it is still there, else the program's largest window."""
    hwnd = getattr(win, "target_hwnd", None)
    exe = target_exe(win)
    if hwnd and window_exists(hwnd):
        return int(hwnd)
    windows = program_windows(exe) if exe else []
    return windows[0] if windows else 0


def screen_choices(win, game_name=""):
    """[{"screen", "name", "number", "friendly", "label"}] for the connected monitors."""
    friendly = monitor_friendly_names()
    out = []
    for number, screen in enumerate(QGuiApplication.screens(), 1):
        name = screen.name()
        g = screen.geometry()
        short = name.rsplit("\\", 1)[-1]
        if short.upper().startswith("DISPLAY") and short[7:].isdigit():
            number = int(short[7:])
        label = f"Monitor {number}"
        if friendly.get(name):
            label += f" – {friendly[name]}"
        label += f" – {g.width()} × {g.height()}"
        if name and name == game_name:
            label += "  (the game is here)"
        out.append(
            {
                "screen": screen,
                "name": name,
                "number": number,
                "friendly": friendly.get(name, ""),
                "label": label,
            }
        )
    return out


def mapper_screen_name(win):
    """The device name of the monitor the Mapper's window is on, or ""."""
    try:
        from .placement import window_screen

        screen = window_screen(win)
        return screen.name() if screen is not None else ""
    except Exception:  # not on Windows
        return ""


def screen_named(name):
    """The connected QScreen with this device name, or None."""
    return next((s for s in QGuiApplication.screens() if s.name() == name), None)


def mode_lines(info, windows_says_exclusive=False):
    """(text, warning) about the game's display mode for the prompt; warning True when it shows in amber."""
    if not info:
        line = "No game settings file chosen: Browse… to pick it (the Mapper then reads the display mode)."
        if windows_says_exclusive:
            return "⚠ Windows reports a program in exclusive fullscreen now. " + line, True
        return line, False
    if info.get("error"):
        return f"✖ {os.path.basename(info.get('path', ''))}: {info['error']}", True
    mode = info["mode"]
    saved = time.strftime("%Y-%m-%d %H:%M", time.localtime(info["saved"])) if info.get("saved") else ""
    copies = ""
    if len(info.get("files", ())) > 1:
        copies = " (read from " + os.path.basename(info["files"][0]) + ", the copy saved last)"
    head = f"{info['label']}: Display Mode {gs.MODE_TEXT.get(mode, mode)}{copies}"
    if saved:
        head += f", saved {saved}"
    if info.get("monitor"):
        head += f"; monitor {info['monitor']}"
    if mode == gs.EXCLUSIVE:
        how = (
            "Tick Switch to Borderless below, or set it in the game (Graphics > Display > Display Mode)."
            if info.get("editable")
            else "This game's file does not list its choices, so the Mapper cannot switch it: set Borderless in the game."
        )
        return (
            f"⚠ {head}.\nIn exclusive fullscreen a screenshot comes out black, and a click on the Mapper "
            f"minimizes the game: use Capture in {DELAY_S} s. {how}",
            True,
        )
    if mode == gs.FULLSCREEN:
        return (
            f"⚠ {head}.\nIf the screenshot comes out black, the game is in exclusive fullscreen: "
            f"use Capture in {DELAY_S} s, or set it to Borderless in the game.",
            True,
        )
    if windows_says_exclusive:
        return f"⚠ {head}.\nBut Windows reports a program in exclusive fullscreen now.", True
    return f"✔ {head}.", False


class CaptureDialog(QDialog):
    """The camera button's prompt: which monitor (with a preview), the game's display mode, then Capture."""

    def __init__(self, win):
        """Build the prompt for the Mapper window `win` and its loaded profile."""
        super().__init__(win)
        self.win = win
        self.delay = 0
        name = os.path.basename(str(getattr(win, "profile_path", "") or ""))
        stem = os.path.splitext(name)[0]
        self.setWindowTitle(
            f"Screenshot for the Profile Note — {stem}" if stem else "Screenshot for the Profile Note"
        )
        try:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        except (AttributeError, TypeError):
            pass
        self.settings = dict(getattr(win, "capture_settings", {}) or {})
        self.info = None
        self.borderless_offered = False
        self.game_hwnd = game_window(win)
        self.game_name = window_monitor_name(self.game_hwnd) if self.game_hwnd else ""
        self.exe = target_exe(win)
        layout = QVBoxLayout(self)
        layout.setSpacing(S(8))
        intro = QLabel(
            "Captures the chosen monitor into this profile's note; the game's window is brought to the "
            "front. On the monitor being captured this window closes first; on another monitor it stays open."
            + (
                ""
                if name
                else "\nNo profile file is loaded: the screenshot is kept with the settings; Save as writes it to a profile."
            )
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(S(560), S(315))
        self.preview.setStyleSheet("QLabel { background:#111827; border:1px solid #334155; }")
        layout.addWidget(self.preview, 0, Qt.AlignHCenter)
        row = QHBoxLayout()
        row.addWidget(QLabel("Monitor:"))
        self.screen_combo = QComboBox()
        row.addWidget(self.screen_combo, 1)
        layout.addLayout(row)
        self.why = QLabel("")
        layout.addWidget(self.why)
        self.stay_label = QLabel("")  # v108.194: whether this window stays open for the capture
        layout.addWidget(self.stay_label)
        file_row = QHBoxLayout()
        file_row.addWidget(QLabel("Game settings file:"))
        self.file_edit = QLineEdit()
        self.file_edit.setReadOnly(True)
        self.file_edit.setPlaceholderText("none: Browse... example: *.txt and *.txt0; see browse button hint")
        file_row.addWidget(self.file_edit, 1)
        browse = QPushButton("Browse…")
        browse.setToolTip(
            "The game's settings file, such as\n"
            "%LOCALAPPDATA%\\Activision\\Call of Duty\\players\\s.1.0.cod26.txt (MW4) or\n"
            "Documents\\Call of Duty\\players\\s.1.0.cod24.txt0 (BO6).\n"
            "Kept in the profile, under any user name. Its last-saved time shows which copy the game writes."
        )
        browse.clicked.connect(self.browse)
        clear = QPushButton("Clear")
        clear.clicked.connect(self.clear_file)
        file_row.addWidget(browse)
        file_row.addWidget(clear)
        layout.addLayout(file_row)
        self.mode_label = QLabel("")
        self.mode_label.setWordWrap(True)
        layout.addWidget(self.mode_label)
        self.borderless_chk = QCheckBox("Switch to Borderless at next launch")
        self.borderless_chk.setToolTip(
            "Once the game has fully closed (it rewrites the file when it exits), the Mapper backs up its "
            "settings file and sets Display Mode to Fullscreen borderless window: the game starts in "
            "Borderless the next time. Only that value changes; a second copy (.txt0 / .txt1) is changed too."
        )
        layout.addWidget(self.borderless_chk)
        # v108.194: the game's settings folder, zipped into the profile.
        backup_row = QHBoxLayout()
        backup_row.addWidget(QLabel("Game settings backup:"))
        self.backup_label = QLabel("")
        self.backup_label.setWordWrap(True)
        backup_row.addWidget(self.backup_label, 1)
        self.backup_btn = QPushButton("Backup ▾")
        self.backup_btn.setToolTip(
            "The folder of the game's settings file (its players folder, subfolders included), as a ZIP "
            "kept in the profile and named after the profile and the day: back it up, compare it with the "
            "game's files now, put it back (on this PC, with the game closed), export it, or save a copy "
            "of the profile for sharing without it."
        )
        self.backup_menu = QMenu(self.backup_btn)
        self.backup_actions = {}
        for key, label, action in (
            ("backup", "Back up the game's settings into the profile", self.backup),
            ("compare", "Compare with the game's files now…", self.compare),
            ("restore", "Restore to the game…", self.restore),
            ("export", "Export ZIP…", self.export_zip),
            ("remove", "Remove the backup from the profile…", self.remove_backup),
            ("share", "Save a copy of the profile for sharing, without the game's files…", self.share_copy),
        ):
            if key == "share":
                self.backup_menu.addSeparator()
            act = self.backup_menu.addAction(label)
            act.triggered.connect(lambda _checked=False, run=action: run())
            self.backup_actions[key] = act
        self.backup_menu.aboutToShow.connect(self.refresh_backup)
        self.backup_btn.setMenu(self.backup_menu)
        backup_row.addWidget(self.backup_btn)
        layout.addLayout(backup_row)
        self.shrink_chk = QCheckBox(f"Keep it at most {SHRINK_WIDTH} pixels wide (about half the size)")
        from .note_pictures import shrink_wanted

        self.shrink_chk.setChecked(shrink_wanted())
        layout.addWidget(self.shrink_chk)
        from ..display_preferences import read_preferences

        self.series_chk = QCheckBox(
            "Several pages: then the puck's Button 1 takes each next page "
            "(scrolled down, or the next tab); Button 2 ends"
        )
        self.series_chk.setToolTip(
            "For the game's settings from the first page to the last tab. This capture is page 1; back "
            "in the game, scroll down or go to the next tab, then press the SpaceNavigator's Button 1 "
            f"for the next page (a beep each time); Button 2 ends (two beeps). Up to {MAX_PAGES} pages; "
            f"the series also ends after {SERIES_IDLE_S // 60} minutes without a press.\nMeanwhile "
            "Button 1 and Button 2 send no keys. The pages are kept together, in order, in the note: "
            "MW4 settings · page 7 of 23."
        )
        self.series_chk.setChecked(bool(read_preferences().get(SERIES_PREFERENCE, False)))
        layout.addWidget(self.series_chk)
        cap_row = QHBoxLayout()
        cap_row.addWidget(QLabel("Caption:"))
        self.caption_edit = QLineEdit()
        self.caption_edit.setPlaceholderText("optional, e.g. Movement tab")
        self.caption_edit.setMaxLength(80)
        cap_row.addWidget(self.caption_edit, 1)
        layout.addLayout(cap_row)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.capture_btn = QPushButton("Capture")
        self.capture_btn.clicked.connect(lambda: self.finish(0))
        self.later_btn = QPushButton(f"Capture in {DELAY_S} s")
        self.later_btn.setToolTip(
            f"Time to click back into the game first: the screenshot is taken {DELAY_S} seconds later "
            "(for a game in exclusive fullscreen)."
        )
        self.later_btn.clicked.connect(lambda: self.finish(DELAY_S))
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        for button in (self.capture_btn, self.later_btn, self.cancel_btn):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.status = QLabel("")  # v108.194: what the last capture or backup did
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.captures = 0
        self._closed = False
        self.finished.connect(lambda _result: setattr(self, "_closed", True))
        self._fill_screens()
        self.screen_combo.currentIndexChanged.connect(lambda _i: self._screen_changed())
        self.read_file()
        # v108.192: the font of the menu bar's drop-downs, as the Profile Note window.
        from .profile_note_dialog import note_font, use_dropdown_font

        use_dropdown_font(self, win)
        self.backup_menu.setFont(note_font(win))
        self.refresh_backup()

    # --- monitors ---
    def _fill_screens(self):
        """List the monitors and choose one (see choose_screen()), then show its preview."""
        self.choices = screen_choices(self.win, self.game_name)
        names = [c["name"] for c in self.choices]
        monitor = (self.info or {}).get("monitor", "")
        matches = [
            c["name"] for c in self.choices if monitor and c["friendly"].casefold() == monitor.casefold()
        ]
        self.suggested, self.suggested_why = gs.choose_screen(
            names, "", self.game_name, matches, mapper_screen_name(self.win)
        )
        chosen, why = gs.choose_screen(
            names, self.settings.get("screen", ""), self.game_name, matches, mapper_screen_name(self.win)
        )
        self.screen_combo.blockSignals(True)
        self.screen_combo.clear()
        for choice in self.choices:
            self.screen_combo.addItem(choice["label"], choice["name"])
        if chosen in names:
            self.screen_combo.setCurrentIndex(names.index(chosen))
        self.screen_combo.blockSignals(False)
        self.why.setText(f"Chosen because {why}." if why else "")
        self._show_preview()

    def chosen_screen(self):
        """The device name of the monitor chosen in the drop-down."""
        index = self.screen_combo.currentIndex()
        return self.choices[index]["name"] if 0 <= index < len(self.choices) else ""

    def _screen_changed(self):
        """Another monitor chosen in the drop-down: say so and show its preview."""
        self.why.setText("Chosen by hand: remembered for this profile.")
        self._show_preview()

    def dialog_screen_name(self):
        """The device name of the monitor this window is on ("" before it is shown)."""
        try:
            from .placement import window_screen

            screen = window_screen(self)
            return screen.name() if screen is not None else ""
        except Exception:  # not shown yet / not on Windows
            return ""

    def stays_open(self):
        """True when this window is on another monitor than the one captured: it stays open (v108.194)."""
        here = self.dialog_screen_name()
        return bool(here) and here != self.chosen_screen()

    def show_stay(self):
        """Say whether this window stays open for the capture of the chosen monitor."""
        if not self.dialog_screen_name():
            self.stay_label.setText("")
        elif self.stays_open():
            self.stay_label.setText("This window stays open: it is on another monitor than the one captured.")
        else:
            self.stay_label.setText("This window closes for the capture: it is on the monitor captured.")

    def showEvent(self, event):
        """Shown: now its monitor is known."""
        self.show_stay()
        super().showEvent(event)

    def say(self, text):
        """The line under the buttons: what the last capture or backup did."""
        self.status.setText(text)

    def _show_preview(self):
        """A small picture of the chosen monitor as it is now."""
        self.show_stay()
        screen = screen_named(self.chosen_screen())
        if screen is None:
            self.preview.setText("No monitor")
            return
        try:
            shot = screen.grabWindow(0)
        except (AttributeError, RuntimeError):
            shot = None
        if shot is None or shot.isNull():
            self.preview.setText("No preview")
            return
        self.preview.setPixmap(
            shot.scaled(
                self.preview.width(), self.preview.height(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        )

    # --- the game's settings file ---
    def browse(self):
        """Choose the game's settings file."""
        current = settings_file(self.win) or self.file_edit.text()
        start = os.path.dirname(current) if current else ""
        if not start or not os.path.isdir(start):
            for candidate in (
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Activision", "Call of Duty", "players"),
                documents_folder() or os.path.join(os.environ.get("USERPROFILE", ""), "Documents"),
            ):
                if candidate and os.path.isdir(candidate):
                    start = candidate
                    break
        path, _ = QFileDialog.getOpenFileName(self, "The game's settings file", start, FILE_FILTER)
        if not path:
            return ""
        self.settings["settings_file"] = gs.to_portable(os.path.normpath(path), user_folders())
        self.read_file()
        self._fill_screens()
        return path

    def clear_file(self):
        """No settings file for this profile."""
        self.settings.pop("settings_file", None)
        self.read_file()

    def real_file(self):
        """The chosen settings file's path on this PC ("" when none)."""
        portable = self.settings.get("settings_file", "")
        return gs.from_portable(portable, user_folders()) if portable else ""

    def read_file(self):
        """Read the settings file's display mode and show what it means."""
        path = self.real_file()
        self.file_edit.setText(path)
        self.file_edit.setToolTip(self.settings.get("settings_file", ""))
        self.info = gs.read_settings(path) if path else None
        text, warn = mode_lines(self.info, exclusive_fullscreen_now())
        self.mode_label.setText(text)
        self.mode_label.setStyleSheet("QLabel { color:#fbbf24; }" if warn else "")
        exclusive = bool(self.info and not self.info.get("error") and self.info["mode"] == gs.EXCLUSIVE)
        can = exclusive and bool(self.info.get("editable"))
        pending = bool(self.info) and gs.is_pending(_pending(), self.info.get("files") or [path])
        # Offered for an editable file in exclusive fullscreen, or while a switch waits (to untick it).
        self.borderless_offered = (can and bool(self.exe)) or pending
        self.borderless_chk.setVisible(can or pending)
        self.borderless_chk.setChecked(pending)
        self.borderless_chk.setEnabled(self.borderless_offered)
        if can and not self.exe:
            self.borderless_chk.setToolTip(
                "Pick the profile's target program first: the switch waits for that program to close."
            )
        default = (
            self.later_btn
            if exclusive or (self.info and self.info["mode"] == gs.FULLSCREEN)
            else self.capture_btn
        )
        for button in (self.capture_btn, self.later_btn):
            button.setDefault(button is default)
            button.setAutoDefault(button is default)

    def finish(self, delay):
        """Capture (now, or in `delay` seconds) with the choices made.

        On the monitor captured, this window closes first. On another monitor
        it stays open (v108.194): the capture starts from here, and Cancel
        becomes Close.
        """
        self.delay = int(delay)
        screen = self.chosen_screen()
        if screen and screen != self.suggested:
            self.settings["screen"] = screen
        else:
            self.settings.pop("screen", None)  # back to what the Mapper finds by itself
        if not self.stays_open():
            self.accept()
            return
        if begin_capture(self.win, self.choice(), self.game_hwnd):
            self.captures += 1
            self.cancel_btn.setText("Close")

    def choice(self):
        """What was chosen: {"screen", "delay", "caption", "shrink", "borderless", "files", "settings"}."""
        files = (self.info or {}).get("files") or []
        return {
            "screen": self.chosen_screen(),
            "delay": self.delay,
            "caption": self.caption_edit.text(),
            "shrink": self.shrink_chk.isChecked(),
            "series": self.series_chk.isChecked(),
            "borderless": bool(self.borderless_offered and self.borderless_chk.isChecked()),
            "offered": bool(self.borderless_offered),
            "files": files,
            "settings": gs.clean_capture(self.settings),
            "game": (self.info or {}).get("label", ""),
        }

    # --- the game's settings, zipped into the profile (v108.194) ---
    def ask(self, kind, title, text, info="", buttons=None, default=None):
        """A message in the drop-downs' font."""
        from .profile_note_dialog import message_box

        return message_box(self, self.win, kind, title, text, info, buttons, default)

    def profile_stem(self):
        """The loaded profile's name ("profile" without a profile file)."""
        name = os.path.basename(str(getattr(self.win, "profile_path", "") or ""))
        return os.path.splitext(name)[0] or "profile"

    def backup_entry(self):
        """The profile's backup of the game's settings, or None."""
        return getattr(self.win, "game_files", None)

    def settings_folder(self):
        """(real folder, portable folder) of the chosen settings file, or ("", "")."""
        path = self.real_file()
        portable = self.settings.get("settings_file", "")
        if not path:
            return "", ""
        return os.path.dirname(path), os.path.dirname(portable) if portable else os.path.dirname(path)

    def backup_folder(self):
        """The folder the profile's backup goes back to on this PC (the settings file's, when it has none)."""
        entry = self.backup_entry()
        if entry and entry.get("folder"):
            return gs.from_portable(entry["folder"], user_folders())
        return self.settings_folder()[0]

    def refresh_backup(self):
        """Show the profile's backup, and enable what can be done with it."""
        entry = self.backup_entry()
        self.backup_label.setText(gf.summary(entry) if entry else "none in this profile")
        has_file = bool(self.settings_folder()[0])
        acts = self.backup_actions
        acts["backup"].setEnabled(has_file)
        for key in ("compare", "restore", "export", "remove"):
            acts[key].setEnabled(bool(entry))
        acts["share"].setEnabled(bool(getattr(self.win, "profile_path", None)))

    def store_backup(self, entry):
        """Keep the backup (or None: none) with the profile, and write it into its file."""
        win = self.win
        win.game_files = entry
        path = getattr(win, "profile_path", None)
        if path and os.path.isfile(str(path)):
            from ..profile_note import update_profile_file

            def change(cfg):
                if entry:
                    cfg["game_files"] = dict(entry)
                else:
                    cfg.pop("game_files", None)

            update_profile_file(str(path), change, os.path.join(CONFIG_DIR, "backups"))
            return os.path.basename(str(path))
        win.note_profile_edit()
        return ""

    def backup(self):
        """Back up the folder of the game's settings file into the profile, as a ZIP."""
        folder, portable = self.settings_folder()
        if not folder:
            self.say("Choose the game's settings file first (Browse…): its folder is the one backed up.")
            return None
        old = self.backup_entry()
        if old:
            answer = self.ask(
                "question",
                "Back Up Game Settings",
                f"Replace the backup {old['name']} (saved {old.get('saved', '')}) with the game's files now?",
                default=QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                self.say("Backup cancelled.")
                return None
        try:
            entry, skipped = gf.new_backup(folder, portable, self.profile_stem())
            where = self.store_backup(entry)
        except (OSError, ValueError) as exc:
            self.say(f"✖ Not backed up: {exc}")
            return None
        line = f"✔ Backed up {entry['files']} file{'s' if entry['files'] != 1 else ''} as {entry['name']}"
        line += f" in {where}" if where else " (kept with the settings: Save as writes it to a profile)"
        if skipped:
            line += f"; {len(skipped)} left out (logs, crash dumps or large files)"
        self.refresh_backup()
        self.say(line)
        self.win._last_game_backup = {
            "entry": {k: v for k, v in entry.items() if k != "data"},
            "skipped": skipped,
        }
        return entry

    def compare(self):
        """Compare the backup with the game's files now, in a report window."""
        entry = self.backup_entry()
        if not entry:
            return ""
        folder = self.backup_folder()
        try:
            result = gf.compare(gf.backup_bytes(entry), folder)
        except ValueError as exc:
            self.say(f"✖ {exc}")
            return ""
        text = gf.compare_text(result, entry["name"], folder)
        self.win._last_game_compare = result
        show_report(self, self.win, f"Compare — {entry['name']}", text)
        changed = len(result["changed"]) + len(result["only_backup"]) + len(result["only_now"])
        self.say(
            "✔ No difference from the backup."
            if not changed
            else f"{changed} file(s) differ from the backup."
        )
        return text

    def restore(self):
        """Put the backup's files back: on this PC only, never while the game is open, after a confirm prompt."""
        entry = self.backup_entry()
        title = "Restore Game Settings"
        if not entry:
            return False
        if entry.get("pc") and entry["pc"] != gf.this_pc():
            self.ask(
                "warning",
                title,
                "This backup was made on another PC, so it is not put back here.",
                "Its files name that PC's monitor, graphics card and audio devices. Compare and Export ZIP "
                "still work.",
            )
            self.say("✖ Not restored: the backup was made on another PC.")
            return False
        exe = self.exe or target_exe(self.win)
        if not exe:
            self.ask(
                "warning",
                title,
                "Pick the profile's target program first (click the profile name).",
                "The Mapper must be able to tell that the game is closed before it puts its files back.",
            )
            self.say("✖ Not restored: the profile has no target program.")
            return False
        if program_running(exe):
            return self.refuse_open(title, exe)
        folder = self.backup_folder()
        before = gf.before_restore_name(self.profile_stem())
        kept_in = "\\".join(("configs", *BACKUP_FOLDER, before))
        answer = self.ask(
            "question",
            title,
            f"Restore the game's settings from {entry['name']} (saved {entry.get('saved', '')})?",
            f"{entry.get('files', 0)} files are put back into {folder}. Files there that are not in the "
            f"backup stay as they are. The files there now are kept first in {kept_in}.",
            default=QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            self.say("Restore cancelled.")
            return False
        if program_running(exe):  # started while the prompt was open
            return self.refuse_open(title, exe)
        try:
            result = gf.restore(
                gf.backup_bytes(entry), folder, os.path.join(CONFIG_DIR, *BACKUP_FOLDER), before
            )
        except OSError as exc:
            result = {"ok": False, "message": str(exc)}
        self.win._last_game_restore = result
        if result["ok"]:
            line = f"✔ Restored from {entry['name']}: {result['message']}."
            if result.get("before"):
                line += f" The files before are in {os.path.basename(result['before'])}."
        else:
            line = f"✖ Not restored: {result['message']}"
        self.say(line)
        self.read_file()
        return bool(result["ok"])

    def refuse_open(self, title, exe):
        """The game is open: restoring is not allowed."""
        game = (self.info or {}).get("label") or os.path.basename(exe)
        self.ask(
            "warning",
            title,
            "Not allowed to restore when open.",
            f"{game} is running. Close it and wait until it has fully exited (it rewrites its files when "
            "it exits), then Restore again.",
        )
        self.say("✖ Not allowed to restore when open.")
        return False

    def export_zip(self):
        """Export ZIP…: the backup as a .zip file, named after the profile and the day."""
        entry = self.backup_entry()
        if not entry:
            return ""
        start = os.path.join(documents_folder() or os.path.expanduser("~"), entry["name"])
        path, _ = QFileDialog.getSaveFileName(self, "Export ZIP", start, "ZIP files (*.zip)")
        if not path:
            return ""
        if not path.lower().endswith(".zip"):
            path += ".zip"
        try:
            with open(path, "wb") as stream:
                stream.write(gf.backup_bytes(entry))
        except OSError as exc:
            self.say(f"✖ Not exported: {exc}")
            return ""
        self.say(f"✔ Exported {os.path.basename(path)}")
        return path

    def remove_backup(self):
        """Remove the backup from the profile, after asking."""
        entry = self.backup_entry()
        if not entry:
            return False
        answer = self.ask(
            "question",
            "Remove Game Settings Backup",
            f"Remove the backup {entry['name']} from the profile?",
            "The game's own files are not touched. The profile's previous contents go to the backups folder.",
            default=QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return False
        try:
            self.store_backup(None)
        except (OSError, ValueError) as exc:
            self.say(f"✖ Not removed: {exc}")
            return False
        self.refresh_backup()
        self.say(f"✔ Removed {entry['name']} from the profile.")
        return True

    def share_copy(self):
        """Save a copy of the profile for sharing, without the game's files (its screenshots stay)."""
        path = str(getattr(self.win, "profile_path", "") or "")
        if not path or not os.path.isfile(path):
            self.say("Load or save a profile first: the copy is made from its file.")
            return ""
        from ..profile_note import read_profile_file

        start = os.path.join(
            documents_folder() or os.path.expanduser("~"), f"{self.profile_stem()} (for sharing).json"
        )
        target, _ = QFileDialog.getSaveFileName(self, "Save a Copy for Sharing", start, "Profiles (*.json)")
        if not target:
            return ""
        if not target.lower().endswith(".json"):
            target += ".json"
        if os.path.normcase(os.path.abspath(target)) == os.path.normcase(os.path.abspath(path)):
            self.say("✖ Choose another name: the copy would replace the profile itself.")
            return ""
        try:
            cfg = read_profile_file(path)
            cfg.pop("game_files", None)
            import json

            with open(target, "w", encoding="utf-8") as stream:
                json.dump(cfg, stream, indent=2, ensure_ascii=False)
        except (OSError, ValueError) as exc:
            self.say(f"✖ Not saved: {exc}")
            return ""
        self.say(f"✔ Saved {os.path.basename(target)}, without the game's files (its screenshots are in it).")
        return target


def show_report(parent, win, title, text):
    """A report to read (a comparison), in a fixed-width font at the drop-downs' size."""
    from PyQt5.QtGui import QFont

    from .profile_note_dialog import note_font, use_dropdown_font

    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    try:
        dialog.setWindowFlags(dialog.windowFlags() & ~Qt.WindowContextHelpButtonHint)
    except (AttributeError, TypeError):
        pass
    layout = QVBoxLayout(dialog)
    view = QPlainTextEdit()
    view.setReadOnly(True)
    view.setPlainText(text)
    view.setLineWrapMode(QPlainTextEdit.NoWrap)
    view.setMinimumSize(S(900), S(480))
    layout.addWidget(view, 1)
    row = QHBoxLayout()
    row.addStretch(1)
    copy = QPushButton("Copy")
    copy.clicked.connect(lambda: QApplication.clipboard().setText(text))
    close = QPushButton("Close")
    close.clicked.connect(dialog.accept)
    row.addWidget(copy)
    row.addWidget(close)
    layout.addLayout(row)
    use_dropdown_font(dialog, win)
    fixed = QFont("Consolas")
    fixed.setPointSizeF(note_font(win).pointSizeF())
    view.setFont(fixed)
    win._last_report = dialog
    dialog.exec_()
    return dialog


# --- The camera button's work -----------------------------------------------------


def open_capture(win):
    """The camera button: ask, then take the screenshot (now or after the countdown). True when it goes ahead."""
    if getattr(win, "_capture_timer", None) is not None and win._capture_timer.isActive():
        win.statusBar().showMessage("A screenshot is already counting down.", 3000)
        return False
    if series_running(win):
        end_series(win, "the camera button")  # the pages so far are kept
    dialog = win._capture_dialog = CaptureDialog(win)
    if dialog.exec_():  # Accepted (1): this window was on the monitor captured
        return begin_capture(win, dialog.choice(), dialog.game_hwnd)
    if not dialog.captures:  # closed without a capture from it
        win.statusBar().showMessage("Screenshot cancelled", 2000)
    return bool(dialog.captures)


def begin_capture(win, choice, hwnd=0):
    """Take a screenshot with the prompt's choices: kept, the game in front, then now or after the countdown.

    False when a countdown is already running.
    """
    timer = getattr(win, "_capture_timer", None)
    if timer is not None and timer.isActive():
        tell(win, "A screenshot is already counting down.", 3000)
        return False
    if series_running(win):
        end_series(win, "a new capture")  # the pages so far are kept
    win._capture_choice = choice
    from ..display_preferences import update_preference
    from .note_pictures import set_shrink_wanted

    set_shrink_wanted(choice["shrink"])
    try:
        update_preference(SERIES_PREFERENCE, bool(choice["series"]))
    except OSError:
        pass
    keep_capture_settings(win, choice["settings"])
    pending = gs.is_pending(_pending(), choice["files"]) if choice["files"] else False
    if choice["borderless"] and not pending:
        queue_borderless(win, choice["files"], target_exe(win), choice["game"])
    elif pending and not choice["borderless"] and choice["offered"]:
        cancel_borderless(win, choice["files"])
    if hwnd:
        bring_to_front(hwnd)
    if choice["delay"]:
        start_countdown(win, choice)
    else:
        QTimer.singleShot(SETTLE_MS, lambda: take_capture(win, choice))
    return True


def tell(win, message, timeout=6000):
    """A status line: in the status bar, and in the screenshot window while it is still open (v108.194)."""
    win.statusBar().showMessage(message, timeout)
    dialog = getattr(win, "_capture_dialog", None)
    if dialog is not None and not getattr(dialog, "_closed", True):
        try:
            dialog.say(message)
        except RuntimeError:  # the window is gone
            pass


def keep_capture_settings(win, settings):
    """The prompt's settings file and monitor for this profile: kept, and written into its file when changed."""
    settings = gs.clean_capture(settings)
    if settings == gs.clean_capture(getattr(win, "capture_settings", {})):
        return False
    win.capture_settings = settings
    path = getattr(win, "profile_path", None)
    if path and os.path.isfile(str(path)):
        from ..profile_note import update_profile_file

        def change(cfg):
            if settings:
                cfg["capture"] = settings
            else:
                cfg.pop("capture", None)

        try:
            update_profile_file(str(path), change, os.path.join(CONFIG_DIR, "backups"))
            return True
        except (OSError, ValueError):
            return False
    win.note_profile_edit()
    return False


def start_countdown(win, choice):
    """Capture in 5 s: count down in the status bar, then capture."""
    timer = getattr(win, "_capture_timer", None)
    if timer is None:
        timer = win._capture_timer = QTimer(win)
        timer.setInterval(1000)
        timer.timeout.connect(lambda: _countdown_tick(win))
    win._capture_left = DELAY_S if not choice.get("delay") else int(choice["delay"])
    win._capture_choice = choice
    _show_countdown(win)
    timer.start()


def _show_countdown(win):
    """The countdown in the status bar: which monitor, and the seconds left."""
    number = next(
        (c["number"] for c in screen_choices(win) if c["name"] == win._capture_choice["screen"]), ""
    )
    win.statusBar().showMessage(f"📷 Screenshot of Monitor {number} in {win._capture_left} s…", 1500)


def _countdown_tick(win):
    """Once a second while counting down: the next second, or the screenshot."""
    win._capture_left -= 1
    if win._capture_left > 0:
        _show_countdown(win)
        return
    win._capture_timer.stop()
    take_capture(win, win._capture_choice)


def looks_black(image, grid=9):
    """True when every sampled pixel is black: what exclusive fullscreen gives a screenshot."""
    try:
        w, h = image.width(), image.height()
        if w <= 0 or h <= 0:
            return True
        for i in range(grid):
            for j in range(grid):
                value = int(
                    image.pixel(
                        min(w - 1, (2 * i + 1) * w // (2 * grid)), min(h - 1, (2 * j + 1) * h // (2 * grid))
                    )
                )
                if ((value >> 16) & 255) > 8 or ((value >> 8) & 255) > 8 or (value & 255) > 8:
                    return False
        return True
    except (AttributeError, TypeError, ValueError):
        return False


def grab_page(win, choice):
    """(QImage, "") of the chosen monitor now, or (None, why not)."""
    screen = screen_named(choice["screen"])
    if screen is None:
        return None, "that monitor is no longer connected"
    shot = screen.grabWindow(0)
    image = shot.toImage() if shot is not None and not shot.isNull() else None
    if image is None or image.isNull():
        return None, "Windows gave no picture of that monitor"
    if looks_black(image):
        return None, "black"
    return image, ""


def beep(times=1):
    """The system's beep, `times` times (the game is in front: the status bar cannot be seen)."""
    for n in range(max(1, int(times))):
        try:
            if n:
                QTimer.singleShot(220 * n, QApplication.beep)
            else:
                QApplication.beep()
        except (AttributeError, RuntimeError):
            pass


BLACK_TEXT = (
    "The screenshot came out black, so it was not added to the note.\n\n"
    "The game is most likely in exclusive fullscreen. Set it to Borderless "
    f"(Graphics > Display > Display Mode), or use Capture in {DELAY_S} s and click back into the game."
)


def take_capture(win, choice):
    """Take the screenshot of the chosen monitor and add it to the note. True when taken.

    v108.191: with "series" in `choice`, it is page 1 of a series (several pages):
    the series starts, and the note gets its pages when it ends.
    """
    from .note_pictures import add_note_images, image_from_qimage

    image, why = grab_page(win, choice)
    if image is None:
        if why == "black":
            tell(win, "✖ The screenshot came out black: not added.", 8000)
            from .profile_note_dialog import message_box

            message_box(win, win, "warning", "Screenshot", BLACK_TEXT)
        else:
            tell(win, f"✖ Screenshot not taken: {why}.", 6000)
        return False
    series = bool(choice.get("series"))
    set_id = new_set_id() if series else ""
    record = image_from_qimage(image, choice.get("caption", ""), choice.get("shrink"))
    if record is None:
        win.statusBar().showMessage("✖ The screenshot could not be stored.", 6000)
        return False
    win._last_capture = {"screen": choice["screen"], "width": record["width"], "height": record["height"]}
    if series:
        record["set"], record["page"] = set_id, 1
        start_series(win, choice, record)
        beep()
        return True
    _report, message = add_note_images(win, [record])
    beep()
    tell(win, message, 6000)
    return True


# --- Several pages: the series (v108.191) ------------------------------


def series_running(win):
    """True while a series of pages is being taken."""
    return getattr(win, "_capture_series", None) is not None


def start_series(win, choice, first):
    """Page 1 is taken: Button 1 now takes the next pages, Button 2 ends."""
    timer = getattr(win, "_series_idle", None)
    if timer is None:
        timer = win._series_idle = QTimer(win)
        timer.setSingleShot(True)
        timer.setInterval(SERIES_IDLE_S * 1000)
        timer.timeout.connect(lambda: end_series(win, "no press for two minutes"))
    win._capture_series = {"choice": choice, "set": first["set"], "pages": [first]}
    timer.start()
    tell(
        win,
        "📷 Page 1 taken. Scroll down or go to the next tab, then Button 1 for the next page; Button 2 ends.",
        0,
    )


def series_button_pressed(win, idx, pressed):
    """True when the puck's button `idx` belongs to a series of pages just now.

    While a series runs, Button 1 takes the next page and Button 2 ends it
    (on the press), whatever keys they are bound to.
    """
    if idx not in (SERIES_NEXT, SERIES_END) or not series_running(win):
        return False
    if pressed:
        if idx == SERIES_NEXT:
            QTimer.singleShot(SERIES_SETTLE_MS, lambda: next_page(win))
        else:
            end_series(win)
    return True


def next_page(win):
    """Button 1 during a series: capture the next page (not when it is the same as the last)."""
    from .note_pictures import image_from_qimage

    series = getattr(win, "_capture_series", None)
    if series is None:
        return None
    win._series_idle.start()  # another two minutes
    choice, pages = series["choice"], series["pages"]
    image, why = grab_page(win, choice)
    if image is None:
        reason = "it came out black" if why == "black" else why
        win.statusBar().showMessage(f"✖ Page {len(pages) + 1} not taken: {reason}.", 0)
        return None
    record = image_from_qimage(image, choice.get("caption", ""), choice.get("shrink"))
    if record is None:
        return None
    if image_mark(record) == image_mark(pages[-1]):
        win.statusBar().showMessage(
            f"Page {len(pages) + 1} not kept: the same as page {len(pages)} (scroll or change tab first).", 0
        )
        return None
    record["set"], record["page"] = series["set"], len(pages) + 1
    pages.append(record)
    beep()
    if len(pages) >= MAX_PAGES:
        end_series(win, f"{MAX_PAGES} pages")
        return record
    win.statusBar().showMessage(
        f"📷 Page {len(pages)} taken. Scroll down or go to the next tab, then Button 1; Button 2 ends.", 0
    )
    return record


def end_series(win, why=""):
    """End the series: its pages go into the note together (and into the profile file). Returns the line."""
    from .note_pictures import add_note_images

    series = getattr(win, "_capture_series", None)
    if series is None:
        return ""
    win._capture_series = None
    timer = getattr(win, "_series_idle", None)
    if timer is not None:
        timer.stop()
    pages = series["pages"]
    caption = series["choice"].get("caption", "").strip() or "the screenshot"
    count = f"{len(pages)} page{'s' if len(pages) != 1 else ''}"
    _report, message = add_note_images(win, pages, f"{count} of {caption} added to the note")
    line = message + (f" (ended: {why})" if why else "")
    beep(2)
    tell(win, line, 8000)
    win._last_series = {"pages": len(pages), "why": why, "line": line}
    return line


# --- Switching to Borderless once the game has closed ----------------------------


def _pending():
    """The switches to Borderless waiting for their game to close."""
    from ..display_preferences import read_preferences

    return gs.clean_pending(read_preferences().get(gs.PENDING_PREFERENCE))


def _store_pending(entries):
    """Keep the waiting switches in ui_preferences.json."""
    from ..display_preferences import update_preference

    try:
        update_preference(gs.PENDING_PREFERENCE, entries)
        return True
    except OSError:
        return False


def queue_borderless(win, files, exe, game=""):
    """Wait for the game to close, then switch its settings file to Borderless (kept across restarts)."""
    _store_pending(gs.with_pending(_pending(), files, exe, game))
    start_pending_watch(win)
    win.statusBar().showMessage("Borderless will be set once the game has fully closed.", 5000)


def cancel_borderless(win, files):
    """Unticked again: the switch no longer waits."""
    _store_pending(gs.without_pending(_pending(), files))


def start_pending_watch(win):
    """Look every few seconds whether a waiting switch's game has closed."""
    timer = getattr(win, "_borderless_timer", None)
    if timer is None:
        timer = win._borderless_timer = QTimer(win)
        timer.setInterval(PENDING_CHECK_MS)
        timer.timeout.connect(lambda: check_pending(win))
        win._borderless_quiet = {}
    if not timer.isActive():
        timer.start()


def check_pending(win):
    """Apply each waiting switch whose game has not been running for QUIET_CHECKS checks in a row."""
    entries = _pending()
    if not entries:
        win._borderless_timer.stop()
        return []
    done = []
    for entry in entries:
        key = "|".join(entry["files"])
        if entry["exe"] and program_running(entry["exe"]):
            win._borderless_quiet[key] = 0
            continue
        win._borderless_quiet[key] = win._borderless_quiet.get(key, 0) + 1
        if win._borderless_quiet[key] < QUIET_CHECKS:
            continue
        result = gs.switch_to_borderless(entry["files"], os.path.join(CONFIG_DIR, *BACKUP_FOLDER))
        _store_pending(gs.without_pending(_pending(), entry["files"]))
        win._borderless_quiet.pop(key, None)
        game = entry["game"] or "the game"
        if result["ok"]:
            text = f"✔ {result['message']} ({game}): it starts in Borderless next time."
            if result["backups"]:
                text += " The previous file is in configs\\backups\\game_settings."
        else:
            text = f"✖ Borderless not set ({game}): {result['message']}"
        win.statusBar().showMessage(text, 10000)
        win._last_borderless = result
        done.append(result)
    if not _pending():
        win._borderless_timer.stop()
    return done


def install_capture(win):
    """At start-up: no prompt settings yet, and a switch to Borderless still waiting is watched again."""
    if not hasattr(win, "capture_settings"):
        win.capture_settings = {}
    if not hasattr(win, "game_files"):
        win.game_files = None  # v108.194: the ZIP of the game's settings folder
    win._capture_timer = None
    win._capture_series = None
    if _pending():
        start_pending_watch(win)
