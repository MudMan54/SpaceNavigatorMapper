"""The camera button beside Load, and its prompt: a screenshot of the game into the note (v108.190).

The camera button asks first. Its prompt shows a preview of the monitor it
is about to capture and lets another be chosen, reads the display mode from
the game's own settings file (chosen with Browse… and kept in the profile),
and warns when the game runs in exclusive fullscreen: a screenshot then
comes out black. For the
formats whose file lists its own choices, "Switch to Borderless at next
launch" changes the file's Display Mode once the game has fully closed (it
rewrites the file when it exits), after a backup.

v108.196: Start Capture brings the game's window to the front and turns
capture mode on (capture_mode.py): in the game, Print Screen saves the chosen
monitor into the loaded profile's note (and its file) at once; Shift+Alt+A,
then Print Screen, saves the next page of the same settings, kept with it as
one set; Shift+Alt+Z, or 10 seconds without a key, brings the Mapper back.
It replaces Capture, Capture in 5 s and the puck's Button 1 and Button 2
pages (v108.190 to v108.195).

Which monitor, in order: the one chosen by hand for this profile, the one
the game's window is on, the one the settings file names (its "Monitor"
line, matched to the names Windows gives the monitors), the one the Mapper
is not on.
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
    QPushButton,
    QVBoxLayout,
)

from .. import game_settings as gs
from ..paths import CONFIG_DIR
from ..win32 import (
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
    "Screenshots for the profile's note: Start Capture brings the game to the front; there, Print "
    "Screen saves the screen into this profile's note, Shift+Alt+A then Print Screen the next page, "
    "Shift+Alt+Z brings the Mapper back.\nThe note (right-click on the profile name) shows the "
    "screenshots; a double-click opens one."
)
PENDING_CHECK_MS = 3000  # how often a waiting switch to Borderless looks whether the game has closed
QUIET_CHECKS = 2  # the game not running at this many checks in a row: it has finished writing its file
BACKUP_FOLDER = ("backups", "game_settings")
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
            f"⚠ {head}.\nIn exclusive fullscreen a screenshot comes out black. {how}",
            True,
        )
    if mode == gs.FULLSCREEN:
        return (
            f"⚠ {head}.\nIf the screenshot comes out black, the game is in exclusive fullscreen: "
            "set it to Borderless in the game.",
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
        self.started = 0  # v108.196: how many times capture mode was started from here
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
            "Start Capture brings the game to the front. There, Print Screen saves the chosen monitor into "
            "this profile's note; Shift+Alt+A, then Print Screen, saves the next page of the same settings; "
            "Shift+Alt+Z brings the Mapper back."
            + (
                ""
                if name
                else "\nNo profile file is loaded: the screenshots are kept with the settings; Save as writes them to a profile."
            )
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        # v108.196: the profile, its pictures and when the last was taken.
        self.info_label = QLabel("")
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)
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
        # v108.194: the game's settings folder, zipped into the profile (v108.195: shared
        # with the Profile Note window).
        from .game_backup import GameBackup

        self.game_backup = GameBackup(
            win,
            self,
            settings=lambda: self.settings,
            say=lambda text: self.say(text),
            exe=lambda: self.exe or target_exe(win),
            game_label=lambda: (self.info or {}).get("label", ""),
            on_restored=lambda: self.read_file(),
        )
        layout.addLayout(self.game_backup.row())
        self.backup_label, self.backup_btn = self.game_backup.label, self.game_backup.button
        self.backup_menu, self.backup_actions = self.game_backup.menu, self.game_backup.actions
        for name in (
            "backup",
            "compare",
            "restore",
            "export_zip",
            "remove_backup",
            "share_copy",
            "refresh_backup",
        ):
            setattr(self, name, getattr(self.game_backup, name))
        # v108.196: the screen's own resolution, or half (it replaces "Keep it at most 2560 pixels wide").
        from .note_pictures import HALF_TEXT, HALF_TIP, half_wanted

        self.half_chk = QCheckBox(HALF_TEXT)
        self.half_chk.setToolTip(HALF_TIP)
        self.half_chk.setChecked(half_wanted())
        layout.addWidget(self.half_chk)
        cap_row = QHBoxLayout()
        cap_row.addWidget(QLabel("Caption:"))
        self.caption_edit = QLineEdit()
        self.caption_edit.setPlaceholderText("optional, e.g. Movement tab")
        self.caption_edit.setMaxLength(80)
        cap_row.addWidget(self.caption_edit, 1)
        layout.addLayout(cap_row)
        from .capture_mode import KEYS_TEXT

        self.keys_label = QLabel(KEYS_TEXT + ".")  # v108.196
        self.keys_label.setWordWrap(True)
        layout.addWidget(self.keys_label)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.start_btn = QPushButton("Start Capture")
        self.start_btn.setToolTip(
            "Brings the game to the front and turns capture mode on: Print Screen saves a screenshot, "
            "Shift+Alt+A then Print Screen the next page, Shift+Alt+Z (or 10 s without a key) brings the "
            "Mapper back. The keys are Windows' again once it ends."
        )
        self.start_btn.setDefault(True)
        self.start_btn.setAutoDefault(True)
        self.start_btn.clicked.connect(self.start)
        self.cancel_btn = self.close_btn = QPushButton("Close")
        self.cancel_btn.clicked.connect(self.reject)
        for button in (self.start_btn, self.close_btn):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.status = QLabel("")  # v108.194: what the last capture or backup did
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.captures = 0  # the kept name (v108.194) of self.started
        self._closed = False
        self.finished.connect(lambda _result: setattr(self, "_closed", True))
        self._fill_screens()
        self.screen_combo.currentIndexChanged.connect(lambda _i: self._screen_changed())
        self.read_file()
        # v108.192: the font of the menu bar's drop-downs, as the Profile Note window.
        from .profile_note_dialog import use_dropdown_font

        use_dropdown_font(self, win)
        self.refresh_backup()
        self.refresh_info()

    def refresh_info(self):
        """The line of the profile's name, its pictures and when the last was taken (v108.196)."""
        name = os.path.basename(str(getattr(self.win, "profile_path", "") or ""))
        images = list(getattr(self.win, "profile_note_images", []) or [])
        taken = sorted(str(i.get("taken") or "") for i in images if i.get("taken"))
        parts = [f"Profile: {os.path.splitext(name)[0]}" if name else "Profile: none loaded"]
        if images:
            parts.append(f"{len(images)} picture{'s' if len(images) != 1 else ''} in the note")
            if taken:
                parts.append(f"last captured {taken[-1]}")
        else:
            parts.append("no pictures in the note yet")
        self.info_label.setText("   ·   ".join(parts))
        return self.info_label.text()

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
            self.stay_label.setText(
                "This window stays in view: it is on another monitor than the one captured."
            )
        else:
            self.stay_label.setText(
                "The game comes in front of this window while capturing: it is on the monitor captured."
            )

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

    def start(self):
        """Start Capture (v108.196): the choices are kept, then capture mode starts and the game comes forward.

        This window stays open (behind the game on the monitor captured, in
        view on another); Shift+Alt+Z brings it back with the Mapper.
        """
        screen = self.chosen_screen()
        if screen and screen != self.suggested:
            self.settings["screen"] = screen
        else:
            self.settings.pop("screen", None)  # back to what the Mapper finds by itself
        from .capture_mode import start_capture_mode

        self.game_hwnd = game_window(self.win) or self.game_hwnd
        if start_capture_mode(self.win, self.choice(), self.game_hwnd):
            self.started += 1
            self.captures = self.started
            return True
        return False

    def choice(self):
        """What was chosen: {"screen", "number", "caption", "half", "borderless", "files", "settings", ...}."""
        files = (self.info or {}).get("files") or []
        screen = self.chosen_screen()
        return {
            "screen": screen,
            "number": next((c["number"] for c in self.choices if c["name"] == screen), ""),
            "caption": self.caption_edit.text(),
            "half": self.half_chk.isChecked(),
            "borderless": bool(self.borderless_offered and self.borderless_chk.isChecked()),
            "offered": bool(self.borderless_offered),
            "files": files,
            "settings": gs.clean_capture(self.settings),
            "game": (self.info or {}).get("label", ""),
        }


def open_capture(win):
    """The camera button: the screenshot window (Start Capture turns capture mode on). True when it was started."""
    from .capture_mode import end_capture_mode

    end_capture_mode(win, "the camera button", front=False)  # when on; its pictures are saved
    dialog = win._capture_dialog = CaptureDialog(win)
    dialog.exec_()
    if not dialog.started:  # closed without Start Capture
        win.statusBar().showMessage("Screenshot cancelled", 2000)
    return bool(dialog.started)


def keep_choice(win, choice):
    """The screenshot window's choices, kept: half size, the profile's monitor and file, Borderless."""
    from .note_pictures import set_half_wanted

    win._capture_choice = choice
    set_half_wanted(choice["half"])
    keep_capture_settings(win, choice["settings"])
    pending = gs.is_pending(_pending(), choice["files"]) if choice["files"] else False
    if choice["borderless"] and not pending:
        queue_borderless(win, choice["files"], target_exe(win), choice["game"])
    elif pending and not choice["borderless"] and choice["offered"]:
        cancel_borderless(win, choice["files"])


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
    "A screenshot came out black, so it was not saved in the note.\n\n"
    "The game is most likely in exclusive fullscreen. Set it to Borderless "
    "(Graphics > Display > Display Mode), or tick Switch to Borderless at next launch."
)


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
    win._capture_mode = None  # v108.196: capture mode (capture_mode.py)
    if _pending():
        start_pending_watch(win)
