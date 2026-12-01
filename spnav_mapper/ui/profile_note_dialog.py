"""The profile's note in the Mapper window (v108.187): its dialog, and the profile name's flash.

Options > Profile Note… or a right-click on the profile name opens the note.
A note marked Important makes the profile name flash red and white when the
profile is loaded, until the note has been opened once (a click on the
flashing name opens it); after that the name stays red. That it has been
opened is remembered on this PC (v108.189): the name does not flash again at
the next load or the next start, until the note's text changes.

Save Note writes the note, and only the note, into the loaded profile's
file at once; the profile's other unsaved changes stay unsaved.

v108.190: the note's screenshots are shown under its text (note_pictures.py):
Ctrl+V pastes an image, a double-click opens one in the viewer. The window
is modal to the editor only, so the viewer it opens can be used beside it.

v108.195: the window shows the profile's name and when its note was saved.
v108.197: it also holds the capture settings and Image Capture…
(image_capture.py); the game's settings backup moved to the Image Capture
window.
"""

import os

from PyQt6.QtCore import QEvent, QSize, Qt, QTimer
from PyQt6.QtGui import QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..note_images import CLIP_MIME, image_mark, tidy_sets
from ..paths import BACKUP_DIR
from ..profile_note import (
    FLASH_MS,
    READ_PREFERENCE,
    UNREAD,
    clean_note,
    clean_read,
    flash_colour,
    name_state,
    name_tip,
    note_from_config,
    note_images_from_config,
    note_read,
    note_saved_from_config,
    note_saved_now,
    with_note_read,
    write_note_to_profile,
)
from .scaling import P, S

IMPORTANT_TIP = (
    "Ticked: the profile needs what the note says to work. Its name flashes red and white when the "
    "profile is loaded, until the note has been opened once; after that the name stays red.\n"
    "For a profile you share: it reminds its user that the game, or the Mapper, needs setting up too."
)
INTRO = (  # v108.195: Don's wording
    "Profile notes: Requirements for the SpaceNavigator Mapper to function with the game. "
    "Example: In-game configurations, such as binds and settings. "
    "The SpaceNavigator Mapper requires administrator privileges."
)
NOTE_LINES, NOTE_MIN_LINES = 5, 4  # v108.195: the note box's height in lines when it opens, and at least
MENU_TIP = (
    "A note kept with the loaded profile: what the game or the Mapper needs set for it to work. "
    "Marked Important, it makes the profile name flash until it has been opened. "
    "Also a right-click on the profile name."
)


def profile_name(win):
    """The loaded profile's file name, or "" when none is loaded."""
    path = getattr(win, "profile_path", None)
    return os.path.basename(str(path)) if path else ""


def where_lines(win, images=None):
    """The Profile Note window's three lines above Save Note (v108.198): the profile, when its note
    was saved (v108.195), and its images with when the last was taken."""
    name = profile_name(win)
    saved = getattr(win, "profile_note_saved", "") or ""
    if images is None:
        images = list(getattr(win, "profile_note_images", []) or [])
    has_note = bool(getattr(win, "profile_note", "") or getattr(win, "profile_note_images", []))
    if saved:
        when = f"Note saved: {saved}"
    elif has_note:
        when = "Note saved: date not recorded"
    else:
        when = "Note saved: not yet"
    profile = (
        f"Profile: {os.path.splitext(name)[0]}"
        if name
        else "Profile: none loaded (Save as writes the note to one)"
    )
    if images:
        from ..note_images import image_size, size_text

        count = len(images)
        pictures = (
            f"{count} image{'s' if count != 1 else ''} ({size_text(sum(image_size(i) for i in images))})"
        )
        taken = sorted(str(i.get("taken") or "") for i in images if i.get("taken"))
        if taken:
            pictures += f", last captured {taken[-1]}"
    else:
        pictures = "0 images"
    return [profile, when, pictures]


RED, RED_TEXT = "#dc2626", "#ffffff"  # v108.198: the Profile Note and Image Capture windows' title bars


def red_header(title):
    """The red header shown inside a window whose title bar Windows will not colour (Windows 10)."""
    header = QLabel(title)
    header.setObjectName("RedHeader")
    header.setStyleSheet(
        f"QLabel#RedHeader {{ background-color:{RED}; color:{RED_TEXT}; font-weight:600; padding:{S(6)}px {S(10)}px; }}"
    )
    header.setVisible(False)
    return header


def color_window(window, header=None):
    """A red title bar with white letters, and a red border (Windows 11, v108.198); elsewhere the red
    `header` inside the window shows instead. True when Windows coloured the title bar."""
    from ..win32 import color_title_bar

    try:
        done = color_title_bar(int(window.winId()), RED, RED_TEXT, RED)
    except (AttributeError, RuntimeError, TypeError, ValueError):
        done = False
    if header is not None:
        header.setVisible(not done)
    window._red_title = done
    return done


def shade_editor(win, on):
    """The editor ghosted (dimmed) behind the Profile Note window while it is open (v108.198)."""
    shade = getattr(win, "_note_shade", None)
    if not on:
        if shade is not None:
            try:
                win.removeEventFilter(shade)
                shade.hide()
                shade.deleteLater()
            except RuntimeError:
                pass
        win._note_shade = None
        return None
    if shade is None:
        shade = win._note_shade = EditorShade(win)
    shade.cover()
    return shade


class EditorShade(QWidget):
    """A dark see-through sheet over the editor: the Profile Note window is what is in use."""

    def __init__(self, win):
        """Over the whole of `win`, following its size."""
        super().__init__(win)
        self.win = win
        self.setObjectName("EditorShade")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#EditorShade { background-color: rgba(15, 23, 42, 170); }")
        win.installEventFilter(self)

    def cover(self):
        """Over all of the editor, in front."""
        self.setGeometry(self.win.rect())
        self.show()
        self.raise_()

    def eventFilter(self, obj, event):
        """The editor resized: still over all of it."""
        try:
            if obj is self.win and event.type() == QEvent.Type.Resize:
                self.setGeometry(self.win.rect())
        except (AttributeError, RuntimeError):
            pass
        return False


# --- v108.199: closing with changes not saved -------------------------------------------------

UNSAVED_TEXT = "Your changes to the note will not be saved."  # Don's warning


def note_state(text, important, images):
    """What a note is, to tell whether it changed: its text, Important, and its images (each by
    its contents, caption and page)."""
    text = clean_note(text)
    pictures = [
        (image_mark(i), str(i.get("caption") or ""), str(i.get("set") or ""), int(i.get("page") or 0))
        for i in images or []
    ]
    return text, bool(text and important), pictures


def unsaved_changes(win, text, important, images):
    """What the Profile Note window holds that the note as saved does not ([] when nothing).

    Images saved by Image Capture are in the note as saved already, and so
    are the capture settings and the game settings backup (written at once).
    """
    now = note_state(text, important, images)
    saved = note_state(win.profile_note, win.profile_note_important, getattr(win, "profile_note_images", []))
    changed = []
    if now[0] != saved[0]:
        changed.append("the note's text")
    if now[1] != saved[1]:
        changed.append("Important")
    if [p[0] for p in now[2]] != [p[0] for p in saved[2]]:
        changed.append("the images")
    else:
        if [p[1] for p in now[2]] != [p[1] for p in saved[2]]:
            changed.append("the captions")
        if [p[2:] for p in now[2]] != [p[2:] for p in saved[2]]:
            changed.append("the sets")  # v108.200: pages added, moved, taken out, joined
    return changed


def ask_unsaved(dialog, changed):
    """Don's warning before the Profile Note window closes with changes: "save", "close", or ""
    when neither was clicked (Esc and the box's × do nothing: there is no third choice)."""
    from PyQt6.QtWidgets import QMessageBox

    path = str(getattr(dialog.win, "profile_path", "") or "")
    where = (
        f"Save writes them into {os.path.basename(path)}, as Save Note does, and closes."
        if path and os.path.isfile(path)
        else "Save keeps them with the settings, as Save Note does (Save as writes them to a profile), and closes."
    )
    what = ", ".join(changed[:-1]) + (" and " if len(changed) > 1 else "") + changed[-1]
    box = QMessageBox(dialog)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle("Profile Note")
    box.setText(UNSAVED_TEXT)
    box.setInformativeText(f"Changed: {what}.\n{where}\nClose closes without them.")
    save = box.addButton("Save", QMessageBox.ButtonRole.AcceptRole)
    close = box.addButton("Close", QMessageBox.ButtonRole.DestructiveRole)
    box.setDefaultButton(save)
    use_dropdown_font(box, dialog.win)
    box.exec()
    clicked = box.clickedButton()
    dialog._unsaved_box = {
        "text": UNSAVED_TEXT,
        "info": box.informativeText(),
        "buttons": [save.text(), close.text()],
        "font": round(box.font().pointSizeF(), 2),
    }
    return "save" if clicked is save else "close" if clicked is close else ""


def BUTTON_GAP():
    """The gap between Save Note and Close, and between Browse… and Clear, so they line up (v108.198)."""
    from .scaling import P

    return P(8)


NOTE_POINTS = 2.0  # without the drop-downs' font: the app's text size and this, as theirs is


def note_font(win):
    """The Profile Note window's font (v108.188): the font of the menu bar's drop-downs
    (Auto-Profiles, Options, Display, Help), which is the app's text 2 points larger."""
    from .window_chrome import dropdown_font

    font = dropdown_font(win)
    if font is None:
        font = QFont(QApplication.font())
        if font.pointSizeF() > 0:
            font.setPointSizeF(font.pointSizeF() + NOTE_POINTS)
        elif font.pixelSize() > 0:
            font.setPixelSize(font.pixelSize() + 3)
    return font


def font_css_size(font):
    """A font's size for a style sheet: "12.0pt", or "16px" for a font sized in pixels."""
    return f"{font.pointSizeF():.1f}pt" if font.pointSizeF() > 0 else f"{font.pixelSize()}px"


def message_box(parent, win, kind, title, text, info="", buttons=None, default=None):
    """A message in the drop-downs' font (v108.194): QMessageBox's own are in the app's smaller text.

    `kind`: "warning", "question", "information" or "critical". Returns the
    button clicked (QMessageBox.StandardButton.Yes, .Ok, ...; .NoButton when none was).
    """
    from PyQt6.QtWidgets import QMessageBox

    icons = {
        "warning": QMessageBox.Icon.Warning,
        "question": QMessageBox.Icon.Question,
        "information": QMessageBox.Icon.Information,
        "critical": QMessageBox.Icon.Critical,
    }
    box = QMessageBox(parent)
    box.setIcon(icons.get(kind, QMessageBox.Icon.Information))
    box.setWindowTitle(title)
    box.setText(text)
    if info:
        box.setInformativeText(info)
    if buttons is None:
        buttons = (
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            if kind == "question"
            else QMessageBox.StandardButton.Ok
        )
    box.setStandardButtons(buttons)
    if default is not None:
        box.setDefaultButton(default)
    use_dropdown_font(box, win)
    box.exec()  # PyQt6: an int; the button itself says which it was
    clicked = box.clickedButton()
    return box.standardButton(clicked) if clicked is not None else QMessageBox.StandardButton.NoButton


def use_dropdown_font(window, win, sheet=""):
    """Give a window the font of the menu bar's drop-downs, as the Profile Note window has (v108.192).

    Every window and menu the Mapper adds uses it, so its text is the size of
    the Auto-Profiles, Options and Display drop-downs. Each control gets the
    font, and the window's style sheet carries the size too (a style sheet
    keeps a parent's font from reaching its children); `sheet` is the rest
    of the window's style sheet. Call it once the window's controls are
    built. Returns the font.
    """
    font = note_font(win)
    window.setFont(font)
    for child in window.findChildren(QWidget):
        child.setFont(font)
    window.setStyleSheet(f"QWidget{{font-size:{font_css_size(font)};}} " + sheet)
    return font


class NoteTextEdit(QPlainTextEdit):
    """The note's text box: a pasted (or dropped) image goes to the note's screenshots (v108.190)."""

    def __init__(self, dialog):
        """The note's text box in the note's window `dialog`."""
        super().__init__()
        self._dialog = dialog

    def lines_height(self, lines):
        """The box's height for `lines` lines of its font, with its padding, frame and margins (v108.195)."""
        from PyQt6.QtGui import QFontMetrics

        return lines * QFontMetrics(self.font()).lineSpacing() + 18  # 2 × (4 padding, 1 frame, 4 margin)

    def sizeHint(self):
        """v108.195: a short box when the window opens (five lines); it grows with the window."""
        try:
            width = max(super().sizeHint().width(), S(700))
        except AttributeError:
            width = S(700)
        return QSize(width, self.lines_height(NOTE_LINES))

    def canInsertFromMimeData(self, source):
        """Images can be pasted too."""
        try:
            if source.hasImage() or source.hasFormat(CLIP_MIME):
                return True
        except AttributeError:
            pass
        return super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        """Ctrl+V: an image is added to the screenshots, text goes into the note."""
        from .note_pictures import images_from_mime

        try:
            images = images_from_mime(source, QApplication.clipboard())
        except AttributeError:
            images = []
        if images:
            self._dialog.pictures.add(images, "Pasted")
            return
        super().insertFromMimeData(source)


class ProfileNoteDialog(QDialog):
    """The loaded profile's note: its text, Important, its screenshots, then Save Note or Close."""

    def __init__(self, win):
        """Build the dialog for the Mapper window `win`, showing the note it has now."""
        super().__init__(win)
        self.win = win
        name = profile_name(win)
        self.setWindowTitle(f"Profile Note — {os.path.splitext(name)[0]}" if name else "Profile Note")
        try:  # no "?" button in the title bar
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        except (AttributeError, TypeError):
            pass
        # v108.198: a red title bar (Windows 11; else a red header inside), a red frame round the
        # window, and every line the same distance from the next.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.header = red_header(self.windowTitle())
        outer.addWidget(self.header)
        self.body = QFrame()
        self.body.setObjectName("NoteFrame")
        self.body.setStyleSheet(f"QFrame#NoteFrame {{ border:{max(2, S(3))}px solid {RED}; }}")
        outer.addWidget(self.body, 1)
        from .note_pictures import ROW_GAP

        gap = ROW_GAP()
        layout = self.body_layout = QVBoxLayout(self.body)
        layout.setContentsMargins(P(14), P(12), P(14), P(12))
        layout.setSpacing(gap)
        self.intro = QLabel(INTRO)
        self.intro.setWordWrap(True)
        layout.addWidget(self.intro)
        # v108.197: Important under the text above, then the note box.
        self.important_chk = QCheckBox("Important: the profile needs this to work (its name flashes)")
        self.important_chk.setChecked(bool(win.profile_note_important))
        self.important_chk.setToolTip(IMPORTANT_TIP)
        layout.addWidget(self.important_chk)
        self.text_edit = NoteTextEdit(self)
        self.text_edit.setPlainText(win.profile_note)
        self.text_edit.setPlaceholderText("Type the note here.")
        self.text_edit.setTabChangesFocus(True)
        # v108.195: a shorter box (it still grows with the window), so the images have the room;
        # its height in lines of its font, once the font is set (below).
        self.text_edit.setMinimumWidth(S(700))
        layout.addWidget(self.text_edit, 1)
        # v108.190: the note's images, a copy changed here; Save Note writes them.
        from .image_capture import CaptureSettingsPanel
        from .note_pictures import NoteThumbStrip, copy_to_clipboard

        self.images = [dict(i) for i in getattr(win, "profile_note_images", [])]
        self.note_font = note_font(win)
        self.pictures = NoteThumbStrip(self, self.images)
        layout.addWidget(self.pictures)
        # Ctrl+V and Ctrl+C away from the text: the images (in the text box Ctrl+V
        # pastes an image too, and Ctrl+C copies text).
        self._paste_key = QShortcut(QKeySequence(QKeySequence.StandardKey.Paste), self)
        self._paste_key.activated.connect(self.pictures.paste)
        self._copy_key = QShortcut(QKeySequence(QKeySequence.StandardKey.Copy), self)
        self._copy_key.activated.connect(lambda: copy_to_clipboard(self.pictures.chosen()))
        # v108.198: the monitor, the game's settings file, its backup and the black-screen line.
        self.capture_panel = CaptureSettingsPanel(win, self, say=self.pictures.say)
        layout.addWidget(self.capture_panel)
        # The profile, when its note was saved, its images: a line each; then Save Note and Close.
        self.profile_line, self.saved_line, self.pictures_line = QLabel(""), QLabel(""), QLabel("")
        for line in (self.profile_line, self.saved_line, self.pictures_line):
            line.setWordWrap(True)
            layout.addWidget(line)
        bottom = QHBoxLayout()
        bottom.setSpacing(BUTTON_GAP())
        bottom.addStretch(1)
        self.save_btn = QPushButton("Save Note")
        self.save_btn.setObjectName("RedButton")  # v108.198: red, white letters
        self.save_btn.setDefault(True)
        self.save_btn.setToolTip(
            f"Write the note, with its images and captions, into {name} at once, and nothing else of the profile."
            if name
            else "No profile file is loaded: the note is kept with the settings. Save as writes it to a profile."
        )
        self.save_btn.clicked.connect(self.save)
        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.reject)
        bottom.addWidget(self.close_btn)  # v108.200: Close, then Save Note at the right
        bottom.addWidget(self.save_btn)
        layout.addLayout(bottom)
        self.refresh_where()
        # v108.188: the whole window, the note's text included, in the font of
        # the Auto-Profiles drop-down. A style sheet keeps a parent's font from
        # reaching its children, so each control gets it and the style sheets
        # carry the size too.
        size = font_css_size(self.note_font)
        self.setFont(self.note_font)
        for child in self.findChildren(QWidget):
            child.setFont(self.note_font)
        self.setStyleSheet(f"QWidget{{font-size:{size};}}")
        # A box like the comment fields', so it is seen on the dark window.
        self.text_edit.setStyleSheet(
            "QPlainTextEdit { background:#1f2937; color:#e5e7eb; border:1px solid #334155; "
            f"border-radius:4px; padding:4px; font-size:{size}; }}"
        )
        # v108.190: modal to the editor only, so the image viewer it opens can be used.
        try:
            self.setWindowModality(Qt.WindowModality.WindowModal)
        except (AttributeError, TypeError):
            pass
        self.text_edit.setMinimumHeight(self.text_edit.lines_height(NOTE_MIN_LINES))  # v108.195
        self.pictures.fit_height()  # v108.195: the tiles' height in this font
        self.align_buttons()
        self._fitted = False

    def align_buttons(self):
        """Browse… above Close, Clear above Save Note, Backup ▾ at the right: one width a column
        (v108.198; v108.200 Save Note after Close)."""
        panel = self.capture_panel
        left = [self.close_btn, panel.browse_btn]
        right = [self.save_btn, panel.clear_btn, panel.backup_btn]
        widths = []
        for column in (left, right):
            for button in column:
                button.ensurePolished()
            width = max(b.sizeHint().width() for b in column)
            for button in column:
                button.setFixedWidth(width)
            widths.append(width)
        return widths

    @property
    def where(self):
        """The line of the note's images (the last of the three; the name kept from v108.195)."""
        return self.pictures_line

    def refresh_where(self):
        """The three lines again (an image added or removed, a caption typed)."""
        lines = where_lines(self.win, self.images)
        for label, text in zip((self.profile_line, self.saved_line, self.pictures_line), lines):
            label.setText(text)
        return lines

    def fit_to_app(self):
        """As wide as the Mapper's window and lined up with it (v108.197)."""
        try:
            app = self.win.frameGeometry()
            width = max(self.minimumSizeHint().width(), self.win.width())
            self.resize(width, max(self.height(), self.sizeHint().height()))
            self.move(app.x(), self.frameGeometry().y())
        except (AttributeError, RuntimeError):
            pass
        self._fitted = True

    def showEvent(self, event):
        """Shown the first time: as wide as the Mapper's window, its title bar red, the editor ghosted."""
        super().showEvent(event)
        if not getattr(self, "_fitted", True):
            self.fit_to_app()
            color_window(self, self.header)
            shade_editor(self.win, True)

    def start_capture(self):
        """Image Capture… (v108.197): the prompt, and each Print Screen saved into the note."""
        from .image_capture import start_image_capture

        return start_image_capture(self)

    def done(self, result):
        """Closed (Save Note or Close): a capture still running ends (its images are saved), the
        images opened in Windows are no longer watched, and the editor is itself again."""
        from .image_capture import end_image_capture

        end_image_capture(self.win, "the Profile Note window was closed")
        timer = getattr(self, "_edit_timer", None)
        if timer is not None:
            timer.stop()
        try:
            self.pictures.clicked = None  # v108.202: the blink stops
        except (AttributeError, RuntimeError):
            pass
        shade_editor(self.win, False)
        super().done(result)

    def unsaved_changes(self):
        """What this window holds that the note as saved does not (v108.199; [] when nothing)."""
        return unsaved_changes(
            self.win, self.text_edit.toPlainText(), self.important_chk.isChecked(), self.images
        )

    def reject(self):
        """Close, Esc or the title bar's ×: with changes not saved, Don's warning first (v108.199):
        Save saves them and closes, Close closes without them."""
        changed = self.unsaved_changes()
        if changed:
            answer = ask_unsaved(self, changed)
            if answer == "save":
                return self.save()
            if answer != "close":
                return None  # neither clicked: the window stays open, nothing is lost
        return super().reject()

    def save(self):
        """Save Note: keep the text, Important and the screenshots, write them to the profile file, and close."""
        tidy_sets(self.images)  # v108.200: each set's pages together and numbered 1, 2, 3…
        save_note(self.win, self.text_edit.toPlainText(), self.important_chk.isChecked(), self.images)
        self.accept()


def write_loaded_note(win, what="Note saved", extra=None):
    """Write the loaded profile's note (text and screenshots) into its file; returns the status line.

    `extra` are other profile fields written in the same save (v108.190).
    With no profile file loaded, the note is kept with the settings.
    """
    path = getattr(win, "profile_path", None)
    text, important = win.profile_note, win.profile_note_important
    images = list(getattr(win, "profile_note_images", []))
    win.profile_note_saved = note_saved_now() if (text or images) else ""  # v108.195
    if path and os.path.isfile(str(path)):
        name = os.path.basename(str(path))
        try:
            write_note_to_profile(
                str(path),
                text,
                important,
                BACKUP_DIR,
                images=images,
                extra=extra,
                saved=win.profile_note_saved,
            )
            win._note_written = True
            if what == "Note saved" and not text and not images:
                message = f"✔ Note removed from {name}"
            else:
                message = f"✔ {what} in {name}"
        except (OSError, ValueError) as exc:
            win._note_written = False
            message = f"✖ The note could not be saved in {name}: {exc}"
    else:
        win._note_written = False
        win.note_profile_edit()
        message = f"{what}: kept with the settings. Save as writes it to a profile."
    refresh_note(win)
    win.statusBar().showMessage(message, 5000)
    return message


def save_note(win, text, important, images=None):
    """Give the loaded profile this note, and write it into the profile's file. True when written.

    Only the note is written: the file's other contents stay as they are, so
    changes made in the editor and not yet saved are not saved by this. With
    no profile file loaded the note is kept with the settings, like any
    other change. v108.190: `images`, the note's screenshots (None: as they are).
    """
    text = clean_note(text)
    win.profile_note, win.profile_note_important = text, bool(text and important)
    if images is not None:
        win.profile_note_images = [dict(i) for i in images]
    win._note_seen = True  # whoever writes it has read it
    remember_note_read(win)  # v108.189: at the next starts too
    write_loaded_note(win)
    return bool(win._note_written)


def note_read_here(win):
    """True when the loaded profile's note has been opened on this PC before (v108.189)."""
    from ..display_preferences import read_preferences

    known = clean_read(read_preferences().get(READ_PREFERENCE)) + list(getattr(win, "_notes_read", ()))
    return note_read(known, win.profile_note)


def remember_note_read(win):
    """Remember on this PC that the loaded profile's note has been opened (v108.189).

    Kept in ui_preferences.json by what the note says, so the profile name
    does not flash again at the next start; it does when the note's text has
    changed since. False when it could not be written: it is then remembered
    until the Mapper exits, and the name flashes once more at the next start.
    """
    from ..display_preferences import read_preferences, update_preference

    if not win.profile_note:
        return True  # no note: nothing to remember
    win._notes_read = with_note_read(getattr(win, "_notes_read", ()) or [], win.profile_note)
    stored = read_preferences().get(READ_PREFERENCE)
    if note_read(stored, win.profile_note):
        return True  # remembered already
    try:
        update_preference(READ_PREFERENCE, with_note_read(stored, win.profile_note))
    except OSError:
        return False
    return True


def open_profile_note(win):
    """Open the note's dialog; opening it counts as having read the note (the flash ends),
    here and at the next starts on this PC."""
    remember_note_read(win)
    if not win._note_seen:
        win._note_seen = True
        refresh_note(win)
    dialog = win._profile_note_dialog = ProfileNoteDialog(win)  # kept: the last one opened
    return dialog.exec()


def take_note_from_profile(win, cfg):
    """A profile is being put into the window: take its note (not yet shown; see note_loaded())."""
    win.profile_note, win.profile_note_important = note_from_config(cfg)
    win.profile_note_images = note_images_from_config(cfg)  # v108.190
    win.profile_note_saved = note_saved_from_config(cfg)  # v108.195


def note_loaded(win):
    """After a load: the note counts as read when it has been opened on this PC before (v108.189).

    Before, it was unread at every load, so the name flashed again at every
    start, though the note had been opened.
    """
    win._note_seen = note_read_here(win)
    refresh_note(win)


def refresh_note(win):
    """Show the note's state on the profile name: its flash or colour, its tip, and the tray's tip."""
    state = name_state(win.profile_note, win.profile_note_important, win._note_seen)
    timer = win._note_flash_timer
    if state == UNREAD:
        if not timer.isActive():
            win._note_flash_phase = True  # red first
            timer.start()
    else:
        timer.stop()
    win.profile_display.set_name_colour(flash_colour(state, win._note_flash_phase))
    win.profile_display.setToolTip(
        name_tip(win.profile_note, win.profile_note_important, win._note_seen, win.profile_note_images)
    )
    from .window_chrome import refresh_title

    refresh_title(win)


def _flash_tick(win):
    """Twice a second while an important note is unread: the profile name's other colour."""
    win._note_flash_phase = not win._note_flash_phase
    state = name_state(win.profile_note, win.profile_note_important, win._note_seen)
    win.profile_display.set_name_colour(flash_colour(state, win._note_flash_phase))


def _name_pressed(win, event=None):
    """A click on the profile name: the note while it flashes, else the target list (a right-click: neither)."""
    try:
        if event is not None and event.button() == Qt.MouseButton.RightButton:
            return  # the context-menu event that follows opens the note
    except AttributeError:
        pass
    if name_state(win.profile_note, win.profile_note_important, win._note_seen) == UNREAD:
        open_profile_note(win)
        return
    win._show_target_picker(event)


def _name_right_clicked(win, event=None):
    """A right-click on the profile name opens the note."""
    try:
        if event is not None:
            event.accept()
    except AttributeError:
        pass
    open_profile_note(win)


def install_profile_note(win):
    """Give the Mapper window its note: no note yet, the flash timer, and the profile name's clicks."""
    win.profile_note, win.profile_note_important = "", False
    win.profile_note_images = []  # v108.190: the note's screenshots
    win.profile_note_saved = ""  # v108.195: when the note was saved
    win._note_written = False
    win._note_seen = True
    win._notes_read = []  # opened since the start, should the preferences not take it
    win._note_flash_phase = True
    win._note_flash_timer = QTimer(win)
    win._note_flash_timer.setInterval(FLASH_MS)
    win._note_flash_timer.timeout.connect(lambda: _flash_tick(win))
    win.profile_display.mousePressEvent = lambda event=None: _name_pressed(win, event)
    win.profile_display.contextMenuEvent = lambda event=None: _name_right_clicked(win, event)
    win.profile_display.setToolTip(name_tip("", False, True))


def add_profile_note_option(win, menu):
    """Add Options > Profile Note…"""
    from PyQt6.QtGui import QAction

    action = QAction("Profile Note…", win)
    action.setToolTip(MENU_TIP)
    action.triggered.connect(lambda _checked=False: open_profile_note(win))
    menu.addAction(action)
    win._profile_note_action = action
    return action
