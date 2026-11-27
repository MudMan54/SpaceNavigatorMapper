"""Image Capture (v108.197): the game's settings captured into the profile's note, from the Profile Note window.

The Profile Note window holds the capture settings (CaptureSettingsPanel):
the monitor, with a small preview, and the game's own settings file
(Browse… / Clear, kept in the profile), with a warning that a game in
fullscreen may give a black screenshot. Its Image Capture… button opens a
small window (CapturePrompt):

    Press ALT+TAB to bring the game to the foreground. Each time Print
    Screen is pressed, the app will capture the next Print Screen and save
    it. Pressing ALT+TAB again will allow you to select and return to the
    editor.

with a count of the pictures saved, "Save the image at half size", the game
settings backup (Backup ▾) and End Capture. Until End Capture:

* each picture Windows puts on the clipboard (Print Screen, Alt+Print
  Screen, the Snipping Tool) is saved into the note and the profile file at
  once; the clipboard is watched, no key is taken from Windows (the hotkeys
  of v108.196 are gone);
* a picture of the whole desktop (Print Screen: every monitor) is cut to the
  chosen monitor; a smaller one (the game's window, a region) is kept as it is;
* the pictures of one capture are one set, page 1, 2, 3… (one picture alone
  stays a picture of its own);
* a double beep for each picture saved, a single low tone for one that is
  not (black, or the same as the one before);
* there is no time limit.

The Mapper's own copies (Copy in the note window) and text are not saved.

Which monitor, in order: the one chosen by hand for this profile, the one
the game's window is on, the one the settings file names (its "Monitor"
line, matched to the names Windows gives the monitors), the one the Mapper
is not on.
"""

import os
import threading
import time

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QGuiApplication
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
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from .. import game_settings as gs
from ..note_images import MAX_PAGES, desktop_part, image_mark, new_set_id, next_page, set_pages, tidy_sets
from ..paths import CONFIG_DIR
from ..win32 import (
    documents_folder,
    monitor_friendly_names,
    program_windows,
    window_exists,
    window_monitor_name,
)
from .scaling import P, S

PROMPT_TEXT = (  # Don's wording
    "Press ALT+TAB to bring the game to the foreground. Each time Print Screen is pressed, the app will "
    "capture the next Print Screen and save it. Pressing ALT+TAB again will allow you to select and "
    "return to the editor."
)
WARNING_TEXT = (  # Don's wording
    "Some game screenshots may result in a black screen if the game is set to full screen."
)
FILE_PLACEHOLDER = "none: Browse... example: *.txt and *.txt0; see browse button hint"  # Don's (v108.194)
FILE_FILTER = "Game settings (*.txt *.txt0 *.txt1 *.cst *.ini *.cfg PROFSAVE_profile);;All files (*)"
PREVIEW_W, PREVIEW_H = 240, 180  # the monitor's preview: Don's size, in P() pixels (v108.198)
SETTLE_MS = 150  # after the clipboard changes, before it is read (a program may set it twice)
# The same picture again this soon after it was saved: the same Print Screen told twice, not saved
# again and with no tone. v108.201: 10 s (1.5 before): Windows 11's Snipping Tool puts each
# screenshot on the clipboard twice, the second copy a few seconds later (Don heard a double beep and
# a low tone for each of 10 pictures).
ECHO_S = 10.0
SAVED_TONE = ((1175, 70), (0, 60), (1175, 70))  # (Hz, ms): a double beep, high
NOT_SAVED_TONE = ((330, 320),)  # a single low tone
# v108.200: how the pictures of a capture are saved (Don: "in the set or separate").
IN_OWN_SET, IN_SELECTED_SET, SEPARATE = "own set", "selected set", "separate"
PLACE_TEXT = "Save each picture:"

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


def file_tip(info):
    """What the settings file says, for its box's tip ("" when none is chosen)."""
    if not info:
        return ""
    if info.get("error"):
        return f"{os.path.basename(info.get('path', ''))}: {info['error']}"
    saved = time.strftime("%Y-%m-%d %H:%M", time.localtime(info["saved"])) if info.get("saved") else ""
    tip = f"{info['label']}: Display Mode {gs.MODE_TEXT.get(info['mode'], info['mode'])}"
    if len(info.get("files", ())) > 1:
        tip += f" (read from {os.path.basename(info['files'][0])}, the copy saved last)"
    if saved:
        tip += f", saved {saved}"
    if info.get("monitor"):
        tip += f"; monitor {info['monitor']}"
    return tip


def warning_line(info):
    """(text, amber) of the line under the settings file: Don's warning, amber when the file says fullscreen.

    A file that cannot be read says so instead.
    """
    if info and info.get("error"):
        return f"✖ {os.path.basename(info.get('path', ''))}: {info['error']}", True
    fullscreen = bool(info) and info.get("mode") in (gs.EXCLUSIVE, gs.FULLSCREEN)
    return WARNING_TEXT, fullscreen


def keep_capture_settings(win, settings):
    """The settings file and monitor for this profile: kept, and written into its file when changed."""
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


# --- The picture -----------------------------------------------------------------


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


def cut_to_monitor(image, screen_name):
    """(image, cut): a picture of the whole desktop cut to the chosen monitor; any other as it is."""
    screens = QGuiApplication.screens()
    rects, chosen, ratios = [], None, {1.0}
    for screen in screens:
        g = screen.geometry()
        rect = (g.x(), g.y(), g.width(), g.height())
        rects.append(rect)
        if screen.name() == screen_name:
            chosen = rect
        try:
            ratios.add(float(screen.devicePixelRatio()))
        except (AttributeError, TypeError, ValueError):
            pass
    part = desktop_part(image.width(), image.height(), rects, chosen, sorted(ratios))
    if part is None:
        return image, False
    return image.copy(*part), True


def tone(win, kind):
    """A double beep ("saved"), or a single low tone ("not saved"): the game is in front, the Mapper hidden.

    Played in its own thread, so the Mapper does not wait for it. Outside
    Windows, the system's beep (twice for saved).
    """
    tones = getattr(win, "_tones", None)
    if tones is not None:
        tones.append(kind)
    notes = SAVED_TONE if kind == "saved" else NOT_SAVED_TONE
    try:
        import winsound
    except ImportError:
        winsound = None
    if winsound is not None:

        def play():
            for hz, ms in notes:
                try:
                    if hz:
                        winsound.Beep(hz, ms)
                    else:
                        time.sleep(ms / 1000)
                except RuntimeError:  # no sound device
                    return

        threading.Thread(target=play, daemon=True).start()
        return kind
    try:
        QApplication.beep()
        if kind == "saved":
            QTimer.singleShot(150, QApplication.beep)
    except (AttributeError, RuntimeError):
        pass
    return kind


# --- In the Profile Note window: the monitor and the game's settings file ----------------


def line_up_labels(labels):
    """The rows' labels as wide as the widest (v108.198), so the boxes after them start in one line."""
    from PyQt5.QtGui import QFontMetrics

    widths = []
    for label in labels:
        metrics = QFontMetrics(label.font())
        try:
            widths.append(metrics.horizontalAdvance(label.text()))
        except AttributeError:  # Qt before 5.11
            widths.append(metrics.width(label.text()))
    width = max(widths or [0]) + S(6)
    for label in labels:
        label.setMinimumWidth(width)
    return width


class CaptureSettingsPanel(QWidget):
    """The monitor captured (with a preview) and the game's settings file, for the Profile Note window."""

    def __init__(self, win, parent=None, say=None):
        """The panel for the Mapper window `win` and its loaded profile; `say(text)` shows a result."""
        super().__init__(parent)
        self.win = win
        self.say = say or (lambda text: win.statusBar().showMessage(text, 6000))
        self.settings = dict(getattr(win, "capture_settings", {}) or {})
        self.info = None
        self.choices = []
        self.suggested = ""
        self.game_hwnd = game_window(win)
        self.game_name = window_monitor_name(self.game_hwnd) if self.game_hwnd else ""
        from .note_pictures import ROW_GAP
        from .profile_note_dialog import BUTTON_GAP

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(ROW_GAP())  # v108.198: the Profile Note window's even spacing
        row = QHBoxLayout()
        row.setSpacing(BUTTON_GAP())
        monitor_label = QLabel("Monitor Selected:")  # v108.200: Don's wording
        row.addWidget(monitor_label)
        self.screen_combo = QComboBox()
        row.addWidget(self.screen_combo, 1)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(P(PREVIEW_W), P(PREVIEW_H))
        self.preview.setStyleSheet("QLabel { background:#111827; border:1px solid #334155; }")
        row.addWidget(self.preview)
        layout.addLayout(row)
        file_row = QHBoxLayout()
        file_row.setSpacing(BUTTON_GAP())  # as between Save Note and Close, so the buttons line up
        file_label = QLabel("Game settings file:")
        file_row.addWidget(file_label)
        self.file_edit = QLineEdit()
        self.file_edit.setReadOnly(True)
        self.file_edit.setPlaceholderText(FILE_PLACEHOLDER)
        file_row.addWidget(self.file_edit, 1)
        self.browse_btn = QPushButton("Browse…")
        self.browse_btn.setToolTip(
            "The game's settings file, such as\n"
            "%LOCALAPPDATA%\\Activision\\Call of Duty\\players\\s.1.0.cod26.txt (MW4) or\n"
            "Documents\\Call of Duty\\players\\s.1.0.cod24.txt0 (BO6).\n"
            "Kept in the profile, under any user name: the Mapper reads its display mode and monitor, "
            "and Backup ▾ backs up its folder."
        )
        self.browse_btn.clicked.connect(self.browse)
        self.clear_btn = QPushButton("Clear")
        self.clear_btn.clicked.connect(self.clear_file)
        file_row.addWidget(self.browse_btn)
        file_row.addWidget(self.clear_btn)
        layout.addLayout(file_row)
        # v108.198: the game settings backup (from the Image Capture window), Backup ▾ green, at the right.
        from .game_backup import GameBackup

        self.game_backup = GameBackup(
            win,
            parent if parent is not None else self,
            settings=lambda: self.settings,
            say=lambda text: self.say(text),
            exe=lambda: target_exe(win),
            game_label=self.game_label,
            on_restored=self.read_file,
        )
        self.backup_btn = self.game_backup.button
        self.backup_btn.setObjectName("GreenButton")
        backup_row = self.game_backup.row()
        backup_row.setSpacing(BUTTON_GAP())
        layout.addLayout(backup_row)
        self.row_labels = (monitor_label, file_label, self.game_backup.row_label)
        line_up_labels(self.row_labels)
        self.warning = QLabel("")
        self.warning.setWordWrap(True)
        layout.addWidget(self.warning)
        self.read_file()
        self._fill_screens()
        self.screen_combo.currentIndexChanged.connect(lambda _index: self._screen_changed())
        self.game_backup.refresh_backup()

    # --- monitors ---
    def _fill_screens(self):
        """List the monitors and choose one (see choose_screen()), then show its preview."""
        self.choices = screen_choices(self.win, self.game_name)
        names = [c["name"] for c in self.choices]
        monitor = (self.info or {}).get("monitor", "")
        matches = [
            c["name"] for c in self.choices if monitor and c["friendly"].casefold() == monitor.casefold()
        ]
        self.suggested, _why = gs.choose_screen(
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
        self.screen_combo.setToolTip(
            "The monitor a Print Screen of the whole desktop is cut to"
            + (f" (chosen because {why})." if why else ".")
        )
        self._show_preview()

    def chosen_screen(self):
        """The device name of the monitor chosen in the drop-down."""
        index = self.screen_combo.currentIndex()
        return self.choices[index]["name"] if 0 <= index < len(self.choices) else ""

    def _screen_changed(self):
        """Another monitor chosen: remembered for this profile (the one found again: forgotten)."""
        screen = self.chosen_screen()
        if screen and screen != self.suggested:
            self.settings["screen"] = screen
        else:
            self.settings.pop("screen", None)
        self.screen_combo.setToolTip("Chosen by hand: remembered for this profile.")
        self.keep()
        self._show_preview()

    def _show_preview(self):
        """A small picture of the chosen monitor as it is now."""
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
        current = self.real_file()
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
        self.keep()
        return path

    def clear_file(self):
        """No settings file for this profile."""
        self.settings.pop("settings_file", None)
        self.read_file()
        self.keep()

    def real_file(self):
        """The chosen settings file's path on this PC ("" when none)."""
        portable = self.settings.get("settings_file", "")
        return gs.from_portable(portable, user_folders()) if portable else ""

    def read_file(self):
        """Read the settings file's display mode: the warning line, and the file box's tip."""
        path = self.real_file()
        self.file_edit.setText(path)
        self.info = gs.read_settings(path) if path else None
        self.file_edit.setToolTip(file_tip(self.info) or self.settings.get("settings_file", ""))
        text, amber = warning_line(self.info)
        self.warning.setText(text)
        self.warning.setStyleSheet("QLabel { color:#fbbf24; }" if amber else "")

    def keep(self):
        """The monitor and the file, kept for the profile (and written into its file when changed)."""
        kept = keep_capture_settings(self.win, self.settings)
        try:
            self.game_backup.refresh_backup()
        except (AttributeError, RuntimeError):
            pass
        return kept

    def game_label(self):
        """The game's name, from its settings file ("" when none)."""
        return (self.info or {}).get("label", "")


# --- The Image Capture window ---------------------------------------------------------------


def selected_set(note_dialog):
    """What Image Capture can add its pictures to (v108.200): (set id, pages) for a selected set,
    ("", [picture]) for one selected picture on its own, or None."""
    try:
        strip = note_dialog.pictures
        chosen = strip.selected()
    except (AttributeError, RuntimeError):
        return None
    if not chosen:
        return None
    images = [strip.images[n] for n in chosen]
    sets = {i.get("set") or "" for i in images}
    if len(sets) == 1 and "" not in sets:
        return images[0]["set"], set_pages(strip.images, images[0])
    if len(images) == 1:
        return "", images
    return None


class CapturePrompt(QDialog):
    """Don's instructions, the count of pictures saved, how they are saved, half size, and End Capture (red)."""

    def __init__(self, note_dialog):
        """The window for the Profile Note window `note_dialog` (not modal: the game is used meanwhile)."""
        super().__init__(note_dialog)
        self.note_dialog, self.win = note_dialog, note_dialog.win
        self.target = selected_set(note_dialog)  # v108.200: what "in the selected set" adds to
        self.setWindowTitle("Image Capture")
        try:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
            self.setWindowModality(Qt.NonModal)
        except (AttributeError, TypeError):
            pass
        from .profile_note_dialog import red_header

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.header = red_header(
            "Image Capture"
        )  # v108.198: shown when Windows will not colour the title bar
        outer.addWidget(self.header)
        layout = QVBoxLayout()
        layout.setContentsMargins(P(14), P(12), P(14), P(12))
        layout.setSpacing(P(10))
        outer.addLayout(layout)
        self.text = QLabel(PROMPT_TEXT)
        self.text.setWordWrap(True)
        layout.addWidget(self.text)
        self.count = QLabel("No pictures saved yet.")
        self.count.setWordWrap(True)
        layout.addWidget(self.count)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        # v108.200: in this capture's set, in the set selected in the note window, or separate.
        place = QHBoxLayout()
        place.setSpacing(P(12))
        place.addWidget(QLabel(PLACE_TEXT))
        self.own_set = QRadioButton("in this capture's set")
        self.own_set.setToolTip(
            "The pictures of this capture are pages of one set (one picture alone stays a picture on its own)."
        )
        target = self.target
        if target and target[0]:
            self.selected_set = QRadioButton(f"in the selected set ({len(target[1])} pages)")
        else:
            self.selected_set = QRadioButton("in a set with the selected picture")
        self.selected_set.setToolTip(
            "Each picture is added to the set selected in the Profile Note window, as its next page."
        )
        self.selected_set.setVisible(target is not None)
        self.separate = QRadioButton("separate")
        self.separate.setToolTip("Each picture is a picture on its own, in no set.")
        self.place_buttons = (self.own_set, self.selected_set, self.separate)
        for button in self.place_buttons:
            button.toggled.connect(lambda on, b=button: on and self._placed(b))
            place.addWidget(button)
        place.addStretch(1)
        self.own_set.setChecked(True)
        layout.addLayout(place)
        from .note_pictures import HALF_TEXT, HALF_TIP, half_wanted, set_half_wanted

        self.half_chk = QCheckBox(HALF_TEXT)
        self.half_chk.setToolTip(HALF_TIP)
        self.half_chk.setChecked(half_wanted())
        self.half_chk.toggled.connect(set_half_wanted)
        layout.addWidget(self.half_chk)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.end_btn = QPushButton("End Capture")
        self.end_btn.setObjectName("RedButton")  # v108.198: red, white letters
        self.end_btn.setDefault(True)
        self.end_btn.clicked.connect(lambda: end_image_capture(self.win, "End Capture"))
        buttons.addWidget(self.end_btn)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.setMinimumWidth(S(520))
        from .profile_note_dialog import use_dropdown_font

        use_dropdown_font(self, self.win)
        self._coloured = False

    def showEvent(self, event):
        """Shown: a red title bar with white letters (v108.198)."""
        super().showEvent(event)
        if not self._coloured:
            from .profile_note_dialog import color_window

            color_window(self, self.header)
            self._coloured = True

    def _placed(self, chosen):
        """One way of saving chosen: the others unticked (one choice of three)."""
        for button in self.place_buttons:
            if button is not chosen and button.isChecked():
                button.blockSignals(True)
                button.setChecked(False)
                button.blockSignals(False)

    def place(self):
        """How the next picture is saved: IN_OWN_SET, IN_SELECTED_SET or SEPARATE (v108.200)."""
        if self.separate.isChecked():
            return SEPARATE
        if self.selected_set.isChecked() and self.target is not None:
            return IN_SELECTED_SET
        return IN_OWN_SET

    def say(self, text):
        """What the last picture (or backup) did."""
        self.status.setText(text)

    def show_count(self, saved, places=()):
        """'3 pictures saved (pages 1 to 3 of one set).'; `places`: how each was saved (v108.200)."""
        if not saved:
            self.count.setText("No pictures saved yet.")
        elif saved == 1:
            self.count.setText("1 picture saved.")
        elif places and set(places) != {IN_OWN_SET}:
            self.count.setText(f"{saved} pictures saved.")
        else:
            self.count.setText(f"{saved} pictures saved (pages 1 to {saved} of one set).")

    def reject(self):
        """Esc or the window's close button: End Capture."""
        end_image_capture(self.win, "the window was closed")

    def closeEvent(self, event):
        """Closed: End Capture (once)."""
        if getattr(self.win, "_image_capture", None) is not None:
            end_image_capture(self.win, "the window was closed")
        super().closeEvent(event)


# --- The capture ---------------------------------------------------------------------------


def capture_on(win):
    """True while Image Capture watches the clipboard."""
    return getattr(win, "_image_capture", None) is not None


def start_image_capture(note_dialog):
    """Image Capture…: the prompt opens, and each picture put on the clipboard is saved. The session."""
    win = note_dialog.win
    if capture_on(win):
        prompt = win._image_capture["prompt"]
        prompt.raise_()
        prompt.activateWindow()
        return win._image_capture
    panel = note_dialog.capture_panel
    panel.keep()
    clipboard = QApplication.clipboard()
    session = {
        "dialog": note_dialog,
        "screen": panel.chosen_screen(),
        "profile": str(getattr(win, "profile_path", "") or ""),
        "last": None,
        "saved": 0,
        "not saved": [],
        "clipboard": clipboard,
        "slot": lambda: _clipboard_told(win),
        "waiting": False,
        "saved at": 0.0,
        "set last": None,  # v108.200: the last picture saved in this capture's own set
        "places": [],  # how each picture saved was saved
    }
    session["prompt"] = CapturePrompt(note_dialog)
    win._image_capture = session
    clipboard.dataChanged.connect(session["slot"])
    session["prompt"].show()
    note_dialog.pictures.say("Image Capture: press ALT+TAB to go to the game; Print Screen saves a picture.")
    return session


def _not_saved(win, session, why, detail=""):
    """A picture not saved: the low tone, and why in the prompt (`why` short, kept for the line at the end)."""
    session["not saved"].append(why)
    tone(win, "not saved")
    session["prompt"].say(f"✖ Not saved: {why}{detail}.")
    return None


def _clipboard_told(win):
    """The clipboard changed: read it a moment later, once (a program may set it twice in a row)."""
    session = getattr(win, "_image_capture", None)
    if session is None or session["waiting"]:
        return
    session["waiting"] = True

    def read():
        if getattr(win, "_image_capture", None) is session:
            session["waiting"] = False
            clipboard_changed(win)

    QTimer.singleShot(SETTLE_MS, read)


def clipboard_changed(win):
    """The clipboard changed: a picture from Print Screen is saved into the note (a page of the capture's set)."""
    session = getattr(win, "_image_capture", None)
    if session is None:
        return None
    from .note_pictures import CLIP_MIME, add_note_images, half_wanted, image_from_qimage

    clipboard = session["clipboard"]
    mime = clipboard.mimeData()
    if mime is None or not mime.hasImage() or mime.hasFormat(CLIP_MIME):
        return None  # text, files, or the Mapper's own copy of a note's pictures
    image = clipboard.image()
    if image is None or image.isNull():
        return None
    if str(getattr(win, "profile_path", "") or "") != session["profile"]:
        end_image_capture(win, "another profile was loaded")
        return None
    image, _cut = cut_to_monitor(image, session["screen"])
    if looks_black(image):
        return _not_saved(win, session, "black", f". {WARNING_TEXT[:-1]}")
    record = image_from_qimage(image, "", half_wanted())
    if record is None:
        return _not_saved(win, session, "the picture could not be stored")
    last = session["last"]
    if last is not None and image_mark(record) == image_mark(last):
        if time.monotonic() - session["saved at"] < ECHO_S:
            return None  # the same Print Screen, told twice
        return _not_saved(win, session, "the same as the picture before", " (scroll, or go to the next tab)")
    place = session["prompt"].place()  # v108.200: in this capture's set, the selected set, or separate
    if place == IN_SELECTED_SET:
        place = _into_selected_set(win, session, record)
    elif place == IN_OWN_SET:
        _into_own_set(win, session, record)
    what = f"Page {record['page']} saved" if record.get("page") else "Picture saved"
    report, message = add_note_images(win, [record], what, group=True)
    if not (report["added"] or report["replaced"]):
        return _not_saved(win, session, message.split(": ", 1)[-1])
    session["last"], session["saved"] = record, session["saved"] + 1
    if place == IN_OWN_SET:
        session["set last"] = record
    session["places"].append(place)
    session["saved at"] = time.monotonic()
    tone(win, "saved")
    session["prompt"].show_count(session["saved"], session["places"])
    session["prompt"].say(message)
    _show_in_window(session["dialog"], record)
    return record


def _into_own_set(win, session, record):
    """This capture's set: the next page after the last picture saved in it (the first picture
    alone stays on its own until a second comes)."""
    last = session["set last"]
    if last is None:
        return
    if last.get("set") and int(last.get("page") or 0) < MAX_PAGES:
        record["set"], record["page"] = last["set"], int(last["page"]) + 1
    elif not last.get("set"):
        set_id = new_set_id()  # the picture before is page 1 of the capture's set
        _tag_page(win, session, last, set_id, 1)
        record["set"], record["page"] = set_id, 2
    else:
        record["set"], record["page"] = new_set_id(), 1


def _into_selected_set(win, session, record):
    """The set selected in the Profile Note window when Image Capture… was pressed: the next page
    (v108.200). A picture on its own selected: it becomes page 1 of a set. A full set: separate."""
    prompt = session["prompt"]
    set_id, pages = prompt.target
    if not set_id:
        set_id = new_set_id()
        _tag_page(win, session, pages[0], set_id, 1)
        prompt.target = (set_id, pages)
    lists = list(getattr(win, "profile_note_images", [])) + list(session["dialog"].images)
    page = next_page(lists, set_id)
    count = len({image_mark(i) for i in lists if i.get("set") == set_id})
    if count >= MAX_PAGES:
        return SEPARATE  # the set is full: saved on its own
    record["set"], record["page"] = set_id, page
    return IN_SELECTED_SET


def _tag_page(win, session, record, set_id, page):
    """Make the picture saved before page `page` of a set, in the note and in the window's copy."""
    mark = image_mark(record)
    record["set"], record["page"] = set_id, page
    for images in (getattr(win, "profile_note_images", []), session["dialog"].images):
        for image in images:
            if image_mark(image) == mark:
                image["set"], image["page"] = set_id, page


def _show_in_window(note_dialog, record):
    """The picture saved, in the Profile Note window's thumbnails too."""
    try:
        strip = note_dialog.pictures
        mark = image_mark(record)
        if not any(image_mark(i) == mark for i in strip.images):
            strip.images.append(dict(record))
        tidy_sets(strip.images, renumber=False)  # v108.200: a page added to a set goes with its set
        strip.refresh()
        strip.scroll_to_mark(mark)  # v108.201: the row shows the picture just saved
    except (AttributeError, RuntimeError):  # the window is gone
        pass


def end_image_capture(win, why=""):
    """End Capture: the clipboard is no longer watched, the prompt closes. The line saying what was saved."""
    session = getattr(win, "_image_capture", None)
    if session is None:
        return ""
    win._image_capture = None
    try:
        session["clipboard"].dataChanged.disconnect(session["slot"])
    except (TypeError, RuntimeError):
        pass
    count = session["saved"]
    line = f"Image Capture ended: {count} picture{'s' if count != 1 else ''} saved"
    places = set(session.get("places") or ())
    if count > 1 and places == {IN_OWN_SET}:
        line += " (one set)"
    elif count and places == {IN_SELECTED_SET}:
        line += " (added to the selected set)"
    elif count > 1 and places == {SEPARATE}:
        line += " (separate)"
    if session["not saved"]:
        reasons = "; ".join(dict.fromkeys(session["not saved"]))  # each once, in order
        line += f", {len(session['not saved'])} not saved ({reasons})"
    line += "."
    win._last_image_capture = {
        "line": line,
        "why": why,
        "saved": count,
        "not saved": list(session["not saved"]),
    }
    prompt = session["prompt"]
    try:
        prompt.hide()
        prompt.deleteLater()
    except RuntimeError:
        pass
    try:
        session["dialog"].pictures.say(line)
        session["dialog"].refresh_where()
    except (AttributeError, RuntimeError):
        pass
    win.statusBar().showMessage(line, 8000)
    return line


def install_capture(win):
    """At start-up: no capture settings yet, no backup yet, no capture running."""
    if not hasattr(win, "capture_settings"):
        win.capture_settings = {}
    if not hasattr(win, "game_files"):
        win.game_files = None  # v108.194: the ZIP of the game's settings folder
    win._image_capture = None
