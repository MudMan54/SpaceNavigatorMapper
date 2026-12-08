"""Save/Reload's prompt, with the file name editable (v108.148).

Keeping the name saves over the loaded profile and reloads it, as before.
A new name saves the settings as a new profile in the same folder and loads
that one; the file loaded before stays as it is.

v108.221: with a new name, Save a Copy writes the current settings to it and
keeps the loaded profile loaded (the copy is not listed in Auto-Profiles until
it is loaded), and New Profile writes an empty profile under it and loads that.
"""

import os
import re

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from .scaling import S

# config folder files that hold the Mapper's own settings, never a profile.
SETTINGS_STEMS = {"last_config", "auto_profiles", "ui_preferences", "window_state"}
_DEVICE_NAMES = {"con", "prn", "aux", "nul"} | {f"{port}{n}" for port in ("com", "lpt") for n in range(1, 10)}
_BAD_CHARACTERS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
# What the prompt was closed with (v108.221).
RELOAD, COPY, NEW = "reload", "copy", "new"


def profile_stem(text):
    """The typed name without the spaces around it or a ".json" ending."""
    name = (text or "").strip()
    if name.lower().endswith(".json"):
        name = name[:-5].rstrip()
    return name


def name_problem(stem):
    """Why `stem` cannot name a profile file, or "" when it can."""
    if not stem:
        return "Type a file name."
    if _BAD_CHARACTERS.search(stem):
        return 'A file name cannot contain \\ / : * ? " < > |'
    if stem.endswith((".", " ")):
        return "A file name cannot end with a dot or a space."
    if stem.lower() in _DEVICE_NAMES:
        return f"{stem} is a name Windows keeps for itself."
    if stem.lower() in SETTINGS_STEMS or stem.lower().startswith("window_"):
        return f"{stem}.json holds the Mapper's own settings; choose another name."
    return ""


class SaveReloadDialog(QDialog):
    """The file to save and reload: its name, editable, then Save/Reload, Save a Copy, New Profile or Cancel."""

    def __init__(self, parent, path):
        """Build the prompt for saving to `path` (the name can be changed)."""
        super().__init__(parent)
        self.setWindowTitle("Save/Reload")
        try:  # no "?" button in the title bar
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        except (AttributeError, TypeError):
            pass
        self.folder = os.path.dirname(path)
        self.current = os.path.splitext(os.path.basename(path))[0]
        self.current_exists = os.path.isfile(path)

        layout = QVBoxLayout(self)
        layout.setSpacing(S(10))
        heading = QLabel(
            "Save the current settings to this file, then reload it; "
            "or, with a new name, save a copy or start a new profile:"
        )
        heading.setWordWrap(True)
        layout.addWidget(heading)
        row = QHBoxLayout()
        row.addWidget(QLabel("File name:"))
        self.name_edit = QLineEdit(self.current)
        self.name_edit.setToolTip(
            "Keep the name to save over this profile, or type a new one:\n"
            "Save/Reload saves and loads it, Save a Copy only saves it,\n"
            "New Profile starts it empty."
        )
        self.name_edit.selectAll()
        row.addWidget(self.name_edit, 1)
        row.addWidget(QLabel(".json"))
        layout.addLayout(row)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.action = RELOAD  # what the button that closed the prompt asks for
        buttons = QHBoxLayout()
        self.new_btn = QPushButton("New Profile")
        self.new_btn.setToolTip(
            "Save an empty profile under this name and load it: no binds, no Button 1/2 keys\n"
            "or comments, no target and no note. The LED and Auto Load / Manual On / Off stay\n"
            "as they are. Needs a name no profile has yet."
        )
        self.new_btn.clicked.connect(lambda _checked=False: self._choose(NEW))
        self.copy_btn = QPushButton("Save a Copy")
        self.copy_btn.setToolTip(
            "Save the current settings under this name without loading the copy:\n"
            "the profile loaded now stays loaded, and Save/Reload keeps saving to it.\n"
            "Auto-Profiles lists the copy only once it is loaded."
        )
        self.copy_btn.clicked.connect(lambda _checked=False: self._choose(COPY))
        self.save_btn = QPushButton("Save/Reload")
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(lambda _checked=False: self._choose(RELOAD))
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(self.new_btn)
        buttons.addWidget(self.copy_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.save_btn)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)
        self.name_edit.textChanged.connect(self._update)
        self._update()
        self.setMinimumWidth(S(560))
        # v108.193: the font of the menu bar's drop-downs, as every window the Mapper shows.
        if parent is not None:
            from .profile_note_dialog import use_dropdown_font

            use_dropdown_font(self, parent)

    def _choose(self, action):
        """A button was pressed: remember which, and close the prompt."""
        self.action = action
        self.accept()

    def chosen_path(self):
        """The file named, or None while the name cannot be used."""
        stem = profile_stem(self.name_edit.text())
        if name_problem(stem):
            return None
        return os.path.join(self.folder, stem + ".json")

    def is_new_name(self):
        """True when the name differs from the loaded profile's."""
        return os.path.normcase(profile_stem(self.name_edit.text())) != os.path.normcase(self.current)

    def _update(self, *_args):
        """Say what each button will do with the name typed; disable those that cannot use it."""
        stem = profile_stem(self.name_edit.text())
        problem = name_problem(stem)
        exists = not problem and os.path.isfile(os.path.join(self.folder, stem + ".json"))
        own_file = not self.is_new_name() and self.current_exists
        self.save_btn.setEnabled(not problem)
        self.copy_btn.setEnabled(not problem and not own_file)
        self.new_btn.setEnabled(not problem and not exists)
        if problem:
            self.note.setText(problem)
            return
        loaded = f"{self.current}.json" if self.current_exists else ""
        if own_file:
            lines = [
                "Save/Reload: the file's previous contents are kept in the backups folder.",
                "Type a new name for Save a Copy or New Profile.",
            ]
        elif exists:
            lines = [
                f"Save/Reload: {stem}.json already exists: it is replaced and loaded, and its "
                "previous contents are kept in the backups folder.",
                f"Save a Copy: {stem}.json is replaced the same way; "
                + (f"{loaded} stays loaded." if loaded else "the settings shown stay as they are."),
                "New Profile needs a name no profile has yet.",
            ]
        else:
            reload_line = (
                f"Save/Reload: a new profile, {stem}.json, is saved and loaded."
                if self.is_new_name()
                else f"Save/Reload: a new profile, {stem}.json, is saved."
            )
            if loaded:
                reload_line += f" {loaded} stays as it is."
            lines = [
                reload_line,
                f"Save a Copy: {stem}.json is saved; "
                + (f"{loaded} stays loaded." if loaded else "the settings shown stay as they are."),
                f"New Profile: an empty {stem}.json is saved and loaded; "
                + (
                    f"changes not saved to {loaded} are dropped."
                    if loaded
                    else "settings not saved are dropped."
                ),
            ]
        self.note.setText("\n".join(lines))


def ask_save_reload(parent, path):
    """Show the prompt for `path`: (RELOAD, COPY or NEW, the file named), or None when cancelled."""
    dialog = SaveReloadDialog(parent, path)
    try:
        if not dialog.exec():
            return None
        chosen = dialog.chosen_path()
        return (dialog.action, chosen) if chosen else None
    finally:
        dialog.deleteLater()
