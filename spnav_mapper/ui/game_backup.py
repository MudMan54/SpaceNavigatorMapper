"""The backup of the game's settings folder (v108.194; in the Profile Note window, v108.195 and again from v108.198).

A "Backup ▾" button with its menu, and a line showing the profile's backup:
back up the folder of the profile's game settings file into the profile as a
ZIP (game_files.py), compare it with the game's files now, list only the
settings that changed since (game_changes.py, v108.219), restore it (on
this PC, never while the game is open), export it, remove it, or save a copy
of the profile for sharing without it. It is in the Profile Note window,
under the game's settings file (Browse…), which is kept in the profile.
"""

import os

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from .. import game_files as gf
from .. import game_settings as gs
from ..paths import BACKUP_DIR, SHARES_DIR, ZIPS_DIR, ready, shown_path
from ..tip_place import menu_left
from ..win32 import documents_folder, program_running
from .scaling import S

BACKUP_FOLDER = ("game_settings",)  # in the backups folder (config\\backups\\game_settings)
MENU = (
    ("backup", "Back up the game's settings into the profile"),
    ("compare", "Compare with the game's files now…"),
    ("changes", "View Game Changes since backup…"),  # v108.219: only the settings that changed
    ("restore", "Restore to the game…"),
    ("export", "Export ZIP…"),
    ("remove", "Remove the backup from the profile…"),
    ("browse", "Browse for a backup ZIP to put in the profile…"),  # v108.203
    ("share", "Save a copy of the profile for sharing, without the game's files…"),
)
TIP = (
    "The folder of the game's settings file (its players folder, subfolders included), as a ZIP kept in "
    "the profile and named after the profile and the day: back it up, compare it with the game's files "
    "now, list the game's settings that changed since, put it back (on this PC, with the game closed), "
    "export it, or save a copy of the profile for sharing without it. The settings file is chosen in the "
    "Profile Note window (Browse…)."
)


def user_folders():
    """The placeholders' folders on this PC (Documents as Windows has it)."""
    return gs.user_folders(documents_folder())


class GameBackup:
    """The Backup ▾ button, its menu and its line, for one window."""

    def __init__(
        self,
        win,
        parent,
        settings=None,
        say=None,
        exe=None,
        game_label=None,
        on_restored=None,
        choose_hint="Browse…",
    ):
        """For the Mapper window `win`, in the window `parent`.

        `settings()`: the capture settings (with "settings_file"); `say(text)`:
        show a result line; `exe()`: the profile's target program;
        `game_label()`: the game's name; `on_restored()`: after a restore;
        `choose_hint`: where the settings file is chosen.
        """
        self.win, self.parent = win, parent
        self.choose_hint = choose_hint
        self.settings = settings or (lambda: getattr(win, "capture_settings", {}) or {})
        self.say = say or (lambda text: win.statusBar().showMessage(text, 6000))
        self.exe = exe or (lambda: _target_exe(win))
        self.game_label = game_label or (lambda: "")
        self.on_restored = on_restored or (lambda: None)
        self.label = QLabel("")
        self.label.setWordWrap(True)
        self.button = QPushButton("Backup ▾")
        self.button.setToolTip(TIP)
        self.menu = QMenu(self.button)
        self.actions = {}
        runs = {
            "backup": self.backup,
            "compare": self.compare,
            "changes": self.view_changes,
            "restore": self.restore,
            "export": self.export_zip,
            "remove": self.remove_backup,
            "browse": self.browse_zip,
            "share": self.share_copy,
        }
        for key, text in MENU:
            if key == "browse":
                self.menu.addSeparator()
            act = self.menu.addAction(text)
            act.triggered.connect(lambda _checked=False, run=runs[key]: run())
            self.actions[key] = act
        self.menu.aboutToShow.connect(self.refresh_backup)
        # v108.220: the menu opens inside the Mapper's window (not past its right edge, where the
        # button is), so it is shown by the button's click rather than as the button's own menu.
        self.button.clicked.connect(lambda _checked=False: self.show_menu())
        from .profile_note_dialog import note_font

        self.menu.setFont(note_font(win))  # the drop-downs' font

    def show_menu(self):
        """Open the menu under the button, kept inside the Mapper's window (v108.220)."""
        from PyQt6.QtCore import QPoint

        button = self.button
        below = button.mapToGlobal(QPoint(0, button.height()))
        right = button.mapToGlobal(QPoint(button.width(), 0)).x()
        try:
            app = self.win.frameGeometry()
            left_edge, right_edge = app.x(), app.x() + app.width()
        except (AttributeError, RuntimeError):
            left_edge, right_edge = below.x(), right
        x = menu_left(below.x(), right, self.menu.sizeHint().width(), left_edge, right_edge)
        self._menu_at = (x, below.y())
        self.menu.popup(QPoint(x, below.y()))
        return self._menu_at

    def row(self):
        """'Game settings backup: <its line> [Backup ▾]' as a row to put in a window."""
        row = QHBoxLayout()
        self.row_label = QLabel("Game settings backup:")
        row.addWidget(self.row_label)
        row.addWidget(self.label, 1)
        row.addWidget(self.button)
        return row

    def real_file(self):
        """The chosen settings file's path on this PC ("" when none)."""
        portable = self.settings().get("settings_file", "")
        return gs.from_portable(portable, user_folders()) if portable else ""

    def ask(self, kind, title, text, info="", buttons=None, default=None):
        """A message in the drop-downs' font."""
        from .profile_note_dialog import message_box

        return message_box(self.parent, self.win, kind, title, text, info, buttons, default)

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
        portable = self.settings().get("settings_file", "")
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
        has_file = bool(self.settings_folder()[0])
        if entry:
            self.label.setText(gf.summary(entry))
        elif has_file or self.choose_hint == "Browse…":
            self.label.setText("none in this profile")
        else:  # v108.195: in the Profile Note window, where the settings file is chosen
            self.label.setText(f"none in this profile; choose the game's settings file in {self.choose_hint}")
        acts = self.actions
        acts["backup"].setEnabled(has_file)
        acts["browse"].setEnabled(has_file)  # v108.203: it goes back into the settings file's folder
        for key in ("compare", "changes", "restore", "export", "remove"):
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

            update_profile_file(str(path), change, BACKUP_DIR)
            return os.path.basename(str(path))
        win.note_profile_edit()
        return ""

    def backup(self):
        """Back up the folder of the game's settings file into the profile, as a ZIP."""
        folder, portable = self.settings_folder()
        if not folder:
            self.say(
                f"Choose the game's settings file first ({self.choose_hint}): its folder is the one backed up."
            )
            return None
        old = self.backup_entry()
        if old:
            answer = self.ask(
                "question",
                "Back Up Game Settings",
                f"Replace the backup {old['name']} (saved {old.get('saved', '')}) with the game's files now?",
                default=QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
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
        show_report(self.parent, self.win, f"Compare — {entry['name']}", text)
        changed = len(result["changed"]) + len(result["only_backup"]) + len(result["only_now"])
        self.say(
            "✔ No difference from the backup."
            if not changed
            else f"{changed} file(s) differ from the backup."
        )
        return text

    def view_changes(self):
        """Only the settings that changed since the backup, in a report window (v108.219; no files,
        "No Changes" when none, v108.220)."""
        from .. import game_changes as gc

        entry = self.backup_entry()
        if not entry:
            return ""
        folder = self.backup_folder()
        try:
            result = gc.setting_changes(gf.backup_bytes(entry), folder)
        except ValueError as exc:
            self.say(f"✖ {exc}")
            return ""
        text = gc.changes_text(result, entry.get("saved", ""))  # v108.220: settings only, no files
        self.win._last_game_changes = result
        show_report(self.parent, self.win, "Game Changes since backup", text)
        changed, new, gone = gc.counts(result)
        if not (changed or new or gone):
            self.say("✔ No Changes since the backup.")
        else:
            self.say(
                f"{changed} setting{'s' if changed != 1 else ''} changed since the backup"
                + (f", {new} new" if new else "")
                + (f", {gone} gone" if gone else "")
                + "."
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
        exe = self.exe()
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
        kept_in = shown_path(os.path.join(BACKUP_DIR, *BACKUP_FOLDER, before))
        answer = self.ask(
            "question",
            title,
            f"Restore the game's settings from {entry['name']} (saved {entry.get('saved', '')})?",
            f"{entry.get('files', 0)} files are put back into {folder}. Files there that are not in the "
            f"backup stay as they are. The files there now are kept first in {kept_in}.",
            default=QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.say("Restore cancelled.")
            return False
        if program_running(exe):  # started while the prompt was open
            return self.refuse_open(title, exe)
        try:
            result = gf.restore(
                gf.backup_bytes(entry), folder, os.path.join(BACKUP_DIR, *BACKUP_FOLDER), before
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
        self.on_restored()
        return bool(result["ok"])

    def refuse_open(self, title, exe):
        """The game is open: restoring is not allowed."""
        game = self.game_label() or os.path.basename(exe)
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
        start = os.path.join(
            ready(ZIPS_DIR), entry["name"]
        )  # v108.203: Documents\\SpaceNavigator Mapper\\zips
        path, _ = QFileDialog.getSaveFileName(self.parent, "Export ZIP", start, "ZIP files (*.zip)")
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

    def browse_zip(self):
        """Browse for a backup ZIP (v108.203): a ZIP exported before, or any ZIP of the game's
        settings folder, chosen in the zips folder or anywhere, becomes the profile's backup; it goes
        back into the folder of the settings file chosen. The entry, or None."""
        folder, portable = self.settings_folder()
        if not folder:
            self.say(
                f"Choose the game's settings file first ({self.choose_hint}): the ZIP goes back into its folder."
            )
            return None
        path, _ = QFileDialog.getOpenFileName(
            self.parent, "Browse for a Backup ZIP", ready(ZIPS_DIR), "ZIP files (*.zip)"
        )
        if not path:
            return None
        old = self.backup_entry()
        if old:
            answer = self.ask(
                "question",
                "Browse for a Backup ZIP",
                f"Replace the backup {old['name']} (saved {old.get('saved', '')}) with {os.path.basename(path)}?",
                default=QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.say("Nothing changed.")
                return None
        try:
            with open(path, "rb") as stream:
                data = stream.read()
            entry = gf.backup_from_zip(data, os.path.basename(path), portable)
            where = self.store_backup(entry)
        except (OSError, ValueError) as exc:
            self.say(f"✖ Not put in the profile: {exc}")
            return None
        line = (
            f"✔ {entry['name']} ({entry['files']} file{'s' if entry['files'] != 1 else ''}) is the backup now"
        )
        line += f", in {where}" if where else " (kept with the settings: Save as writes it to a profile)"
        self.refresh_backup()
        self.say(line)
        self.win._last_game_backup = {
            "entry": {k: v for k, v in entry.items() if k != "data"},
            "browsed": path,
        }
        return entry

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
            default=QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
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

        # v108.203: Documents\\SpaceNavigator Mapper\\shares
        start = os.path.join(ready(SHARES_DIR), f"{self.profile_stem()} (for sharing).json")
        target, _ = QFileDialog.getSaveFileName(
            self.parent, "Save a Copy for Sharing", start, "Profiles (*.json)"
        )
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


def _target_exe(win):
    """The profile's target program, or ""."""
    try:
        return win._target_program_path() or win.target_exe_path or ""
    except (AttributeError, OSError):
        return getattr(win, "target_exe_path", "") or ""


def show_report(parent, win, title, text):
    """A report to read (a comparison), in a fixed-width font at the drop-downs' size, as wide as the
    Mapper's window (v108.220)."""
    from PyQt6.QtGui import QFont

    from .profile_note_dialog import note_font, use_dropdown_font

    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    try:
        dialog.setWindowFlags(dialog.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
    except (AttributeError, TypeError):
        pass
    layout = QVBoxLayout(dialog)
    view = QPlainTextEdit()
    view.setReadOnly(True)
    view.setPlainText(text)
    view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    view.setMinimumSize(S(420), S(300))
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
    fit_report_to_app(dialog, win)
    win._last_report = dialog
    dialog.exec()
    return dialog


REPORT_HEIGHT = 600  # S() pixels, at most the app's height


def fit_report_to_app(dialog, win):
    """The report window as wide as the Mapper's window, lined up with it, in the middle of
    its height (v108.220)."""
    try:
        app = win.geometry()
        height = min(app.height(), max(S(REPORT_HEIGHT), dialog.minimumSizeHint().height()))
        top = app.y() + max(0, (app.height() - height) // 2)
        dialog.setGeometry(app.x(), top, app.width(), height)
        dialog._fitted_to = (app.x(), top, app.width(), height)
    except (AttributeError, RuntimeError):
        pass
