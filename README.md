# SpaceNavigator Mapper

Turn a 3Dconnexion SpaceNavigator into a game controller on Windows: each
axis direction and both buttons send the keys you choose to the game you
choose. Logic by Don Muddiman; code by Don Muddiman, ChatGPT and Claude.

*** Warning: when downloading the SpaceNavigator Mapper.exe **** 
Windows Defender may flag the file as a virus; this is a false positive.
Run  BUILD_EXE_WINDOWS.bat to build a single EXE yourself if you want.
You'll find SpaceNavigator Mapper.exe in the build folder.

*** Note: the PyQt6 build ***
From v108.204 the Mapper runs on PyQt6 instead of PyQt5; v108.203 is the last
PyQt5 version. To run the `.py` files, install PyQt6 once with
`py -m pip install PyQt6`, or let the Mapper offer to install it when it starts
without it. PyQt5 is no longer used. An EXE needs neither: PyQt6 is built into
it, and `BUILD_EXE_WINDOWS.bat` installs PyQt6 for the build.

<p align="center">
  <img src="docs/images/desk.jpg" alt="Don's desk with his custom SpaceNavigator build" width="760"><br>
  <sub>Don's desk: his custom SpaceNavigator build, left of the keyboard (more in <a href="#photos">Photos</a>).</sub>
</p>

## What it does

- **Six axes, six binds each.** Every bind has a direction (+, − or both), a
  Min%/Max% band, its own dead zone, a key combination and a mode:
  - *Hold*: the key stays down while the axis is in the band.
  - *Press/Release*: one tap on entering the band.
  - *Press/Repeat*: taps at a set interval while in the band.
  - *Release-only*: sends only the key-up.
  - *Tick*: one tap when the axis crosses Tick% moving outward.
  - *Macro*: plays the bind's steps (Tap, Down, Up, Delay). *Play: Once*
    plays them each time the axis enters the band; *Repeat* plays them again
    every *Repeat every* ms while it stays there, never two runs at once.
    Double-click the Bind button (or *Edit macro…*) to edit the steps. Turning
    the Target off, loading a profile or exiting stops a macro and releases
    the keys it holds.
- **NoBack + / NoBack −, per bind.** Right-click a Bind button to turn NoBack
  on for that bind, on the + side, the − side or both. Once a higher band on
  that side is reached, the bind stays quiet on the way back; binds without
  NoBack fire as usual. Centring the axis, dropping below every band or
  crossing to the other side rearms it. Every bind, Ticks too, counts as a
  band. A side the bind's Bind Dir does not include can be chosen too; it
  takes effect once the Bind Dir includes it. A bind with NoBack has a white
  line along its bottom that sweeps from the middle: left for NoBack −, right
  for NoBack +, both ways for both. The same menu has *Reset* for the axis.
- **Rebound (the rebound settle guard), per bind.** Let go of the puck from a
  high band and its spring bounces it back out for a moment; without the
  guard that rebound can send a lower bind's key (prone, then a crouch nobody
  asked for). Once a higher band was reached, a Tick bind or a bind with
  NoBack stays quiet until the axis has rested below it for its Rebound time.
  Rebound is off until you choose a time: right-click the Bind button >
  *Rebound* (50 to 500 ms, or Off; ghosted for a bind with no use for it).
  With the pointer on *Rebound: Off* a tip recommends the starting point,
  150 ms. The way out is never delayed, and a bind with nothing above it is
  never held. Raise it if the rebound still gets through; lower it if a quick
  deliberate return feels held back. A bind with Rebound on has an amber dot
  at the end of its button (the right end for POS, the left for NEG, both
  for FULL) that falls from the top and bounces on the bottom like a ball
  let go, each bounce lower. Its button keeps blank space at both sides of
  the label, so the dot is clear of the text.
- **Min Hold, per bind.** A Hold bind holds its key while the axis is in its
  band, and a quick flick can be in a band for an instant: the key goes down
  and up within 16 ms, and some games do not act on that. In Hold mode the
  Tap Dwell line of Quick Bind is the bind's *Min Hold* (0 to 500 ms): the
  key still goes down at once, and stays down at least that long. Saved with
  the profile.
- **A note with each profile.** *Options > Profile Note…* or a right-click on
  the profile name: what the game or the Mapper needs set for the profile to
  work. Marked *Important*, it makes the profile name flash red and white
  when the profile is loaded, until the note has been opened once on this
  PC; then the name stays red, at the next starts too. For profiles you
  share.
- **Screenshots in the note.** In the Profile Note window, *Image
  Capture…* opens a small window: Alt+Tab to the game, and each Print
  Screen is saved into the profile's note (the whole desktop cut to the
  chosen monitor), the images of one capture as one set of pages, with a
  double beep; End Capture when done. The note window also chooses the
  monitor (with a preview) and the game's own settings file, whose display
  mode it reads; its title bar is red, Save Note red, Backup ▾ green, and the
  editor behind it is dimmed while it is open. The note shows 240 × 180
  thumbnails with check marks and scrolling captions
  (40 characters, typed in the viewer or a small window), Select All, Ctrl+V
  to paste a screenshot, a viewer with zoom and a side-by-side compare, and
  *Copy to Profiles…* for profiles of the same game. An image edited in
  Windows' viewer comes back into the note. Closing the window with changes
  not saved warns first, with Save and Close. Sets of pages can be edited
  (pages added, moved, taken out, removed; images joined into a set), and
  Image Capture can save into the selected set or as separate images.
  **Profile Edit**, after Target, opens the note. The images are kept in the
  profile file, at the screen's own resolution.
- **Game settings backup.** In the Profile Note window, the game's
  players folder can be zipped into the profile (named after the profile
  and the day), compared with the files now, restored on the same PC with
  the game closed, exported as a ZIP, taken back from a ZIP (Browse), or left
  out of a copy for sharing.
- **Axis History beside the editor.** *Options > Axis History* moves the
  editor to the top left of its monitor and opens a window over the rest of
  it (closing it puts the editor back): the last 5 of 10 seconds of any axes as
  graphs (a scroll bar goes back), with the keys listed in rows that stand
  still, each with how long it was held. Change a bind and try it while you
  watch. The puck's Button 1 freezes the graphs from inside the game.
  *Export CSV/HTML* saves a CSV and a chart report (HTML) with every setting
  of the binds that fired.
- **Switch a bind off without losing it.** Right-click a Bind button >
  *Bind Enabled*: unticked, the bind keeps all its settings and its comment
  but sends nothing, and the other binds work as if it were not there (it is
  no band for their NoBack or Rebound). Its button is ghosted. Tick it to
  have it back as it was.
- **Copy and Paste a bind.** Right-click a Bind button > *Copy* takes all of
  the bind's settings (keys, Bind Dir, Mode, Min%, Max%, DZone, Tap Dwell,
  Min Hold, NoBack, Rebound, macro) and its comment; *Paste* on any other bind, of the
  same axis or another, replaces that bind with them. The copy is kept while
  the Mapper runs, so it can be pasted into another profile after loading
  it. A bind that is pasted into lets go of its key first. *Undo Paste*, on
  any Bind button's menu, takes the last paste back: the bind it went into
  is as it was, comment included.
- **Drop-downs stay open while you set things.** A click on a setting (an
  item with a check mark: NoBack, a Rebound time, Device LED, Close to System
  Tray...) changes it and leaves the drop-down open; it closes once the mouse
  has left it, a Bind button's menu too. An item that opens a window or a
  dialog, loads a profile, or moves or restarts the editor closes it as
  before.
- **Axis borders show what moves.** An axis panel's border blinks while the
  axis moves and no keys are being sent (the Target off, or the Mapper itself
  in front, in Manual On too): green for the axis moved the most, blue for
  the others.
- **Hover tips** are white on black, in the drop-downs' font, wrapped at the
  width of an axis's comment box. A tip stands at the right or left edge of
  the button or text it explains (or below or above it), never under the
  mouse pointer, and inside the Mapper's window while there is room.
- **Bind Dir at a glance.** A thin green line along the top of each Bind
  button sweeps from the middle: left for NEG, right for POS, both ways for
  FULL; no line for None.
- **Axis panels.** Each panel's border shows the axis and its value
  ("X: 0.00"), like the Quick Bind border.
- **Title.** Click "SpaceNavigator Mapper" in the menu bar to minimize the
  window to the taskbar.
- **Help** (menu bar, after Display; the title's right-click drop-down until
  v108.216): *Open README (PDF)* opens the README, a PDF reference manual
  (`spnav_mapper/resources/SpaceNavigator_Mapper_README.pdf`), in your PDF
  viewer; *Open README in a window* shows the same text in the Mapper, with
  a Text size choice from 100% to 250% (remembered). With no PDF viewer, the
  PDF choice opens the window. *https://github.com/MudMan54/SpaceNavigatorMapper*
  opens this repository's page in your browser.
- **Delete Linked Program.** Click the Profile name: above [None] in the
  target list, it removes the program linked to the loaded profile, then
  saves and reloads the profile, after a confirm prompt. The profile is kept
  (its previous contents go to the backups folder) and is taken out of the
  Auto-Profiles groups for that program.
- **Manual On** never types into the Mapper itself: no keys are sent while
  its own window, a dialog or a menu is in front.
- **Buttons 1 and 2** on the device send their own key combinations.
- **Targets.** Output goes only to the chosen program while it is in front
  (*Auto Load*), always (*Manual On*), or never (*Off*).
- **Auto-Profiles.** Load a profile automatically for the program in front,
  using rules in `config\auto_profiles.json` (menu: Auto-Profiles).
- **One window, saved position.** In *Display > Positions Saved*, check a
  monitor: the editor's position on it is saved and it always opens there, at
  start-up too (the primary monitor if it is not connected). With no saved
  position it opens in the middle of the screen. Each monitor is sized for its
  own resolution and Windows scale setting; on a monitor with less than
  1700 x 900 Qt pixels of room (1920 x 1080 at 125% or 150%) the editor and its
  fonts are drawn smaller, to the share of the screen it takes on 3840 x 2160
  at 225% (`scaling.fit_factor`). The title bar has no maximize button.
  After the Windows scale changes without signing out, Qt 5.15 started with a
  default font of the wrong size (QTBUG-101951), and Qt 6 starts with another
  font altogether; `ui/system_font.py` gives Qt the font PyQt5 had, at the size
  Windows meant, so v108.204 on PyQt6 looks as before.
- **Tray and start-up.** Close to the system tray, minimize to the taskbar,
  and start hidden in the tray when Windows starts. Right-click the tray icon >
  *Profiles* to make another profile active without opening the window. The
  tray menu's text is 2 points larger than the app's.
  Launching the Mapper again while it runs brings the running copy to the
  front, even from the tray.
- **Save/Reload** asks first, showing the file name. Keep it to save over the
  profile, or type a new name: the settings are saved as a new profile, which
  is then loaded; the old file stays as it is.
- **Axis History** (Options): records the last 10 seconds of every axis, the
  keys its binds send (with how long each was held) and where NoBack or
  Rebound held one back, and shows them as a graph with each bind's start
  line. Right-click an axis panel's border to see that axis; Pause, Clear,
  Export and Attach to editor are in the window.
- **Device LED** on the original SpaceNavigator, **profile backups** on every
  save, and interface sizes from 85% to 110% (menu: Display); one set of
  sizing rules for every size (`tests/test_display_sizes.py`).

Supported USB devices: SpaceNavigator (046D:C626), SpaceNavigator for
Notebooks (C628), SpaceTraveler (C623), SpacePilot (C625), SpaceExplorer
(C627) and SpacePilot Pro (C629); from v108.212 the SpaceMouse Compact
(256F:C635) and the SpaceMouse Wireless (cable C62E, its receiver C62F,
Bluetooth Edition C63A, Universal Receiver C652). Only the original
SpaceNavigator has been tested with real hardware. No 3Dconnexion driver is
needed.

## Photos

Don's custom build using a SpaceNavigator: a ball placed over the original
puck, and the button wiring extended to the added buttons on the grip. It sits
on a RAM ball mount at the corner of an aluminum base plate with a gel wrist
rest. These photos are also in the README PDF; the prototype, teardown and
earlier photos further down are on this page only.

<table>
<tr>
<td align="center" valign="top"><img src="docs/images/desk_earlier.jpg" alt="An earlier desk with the build on its base plate" width="380"><br><sub>An earlier desk: the build on its aluminum base plate beside the keyboard.</sub></td>
<td align="center" valign="top"><img src="docs/images/grip_base.jpg" alt="The build on its base plate with a wrist rest" width="380"><br><sub>The build on a RAM ball mount at the corner of the aluminum base plate, with a gel wrist rest.</sub></td>
</tr>
<tr>
<td align="center" valign="top"><img src="docs/images/grip_base_top.jpg" alt="The build and base plate from above" width="285"><br><sub>From above.</sub></td>
<td align="center" valign="top"><img src="docs/images/grip_wrist_rest.jpg" alt="A hand on the grip, the wrist on the rest" width="380"><br><sub>The wrist on the rest, the hand around the grip, the thumb on the ball.</sub></td>
</tr>
<tr>
<td align="center" valign="top"><img src="docs/images/grip_hand.jpg" alt="A hand holding the ball" width="380"><br><sub>The ball over the original puck, in the hand.</sub></td>
<td align="center" valign="top"><img src="docs/images/grip_thumb.jpg" alt="The build from the side, the thumb on the ball" width="380"><br><sub>From the side, the thumb on the ball.</sub></td>
</tr>
<tr>
<td align="center" valign="top"><img src="docs/images/grip_build_vise.jpg" alt="The housing with the two added buttons, held in a vise during the build" width="380"><br><sub>During the build: the housing in the vise, with the two added buttons.</sub></td>
<td align="center" valign="top"><img src="docs/images/grip_ram_mount_side.jpg" alt="The ball grip on its RAM mount, the housing opened at the side to show the wiring" width="300"><br><sub>The grip on its RAM mount, the side of the housing opened to show the wiring.</sub></td>
</tr>
<tr>
<td align="center" valign="top"><img src="docs/images/grip_ball_in_hand.jpg" alt="A hand around the ball, the sensor board visible under it" width="380"><br><sub>The ball in the hand, the SpaceNavigator's sensor board under it.</sub></td>
<td align="center" valign="top"><img src="docs/images/grip_button_board.jpg" alt="Inside the housing: a small board for the added buttons, with its wires" width="380"><br><sub>Inside the housing: the small board for the added buttons and its wires.</sub></td>
</tr>
<tr>
<td align="center" valign="top"><img src="docs/images/grip_housing_ruler.jpg" alt="The cut housing with its two gray buttons beside a steel ruler" width="380"><br><sub>The cut housing with its two buttons, beside a ruler for scale.</sub></td>
<td></td>
</tr>
</table>

### HONS prototype (2007)

An earlier prototype by Don: **HONS**, *Hands On Navigator And Stick*, dated
9-22-2007. A SpaceNavigator's sensor and puck mounted on a hand-held housing,
fixed by a bracket beside a joystick grip.

<table>
<tr>
<td align="center" valign="top"><img src="docs/images/hons_2007_prototype.jpg" alt="The HONS prototype: a joystick grip and a SpaceNavigator puck on a housing, labeled with its name and date" width="380"><br><sub>HONS, prototype design by Don Muddiman, 9-22-2007.</sub></td>
<td align="center" valign="top"><img src="docs/images/hons_2007_in_hand.jpg" alt="A hand on the HONS navigator, the joystick beside it" width="380"><br><sub>The navigator in the left hand, the stick beside it.</sub></td>
</tr>
</table>

### Inside the SpaceNavigator

The stock SpaceNavigator, and the teardown that the builds started from.

<table>
<tr>
<td align="center" valign="top"><img src="docs/images/spacenavigator_box.jpg" alt="The 3Dconnexion SpaceNavigator 3D Mouse in its box" width="300"><br><sub>The SpaceNavigator 3D Mouse in its box.</sub></td>
<td align="center" valign="top"><img src="docs/images/spacenavigator_stock.jpg" alt="A stock SpaceNavigator" width="285"><br><sub>A stock SpaceNavigator.</sub></td>
</tr>
<tr>
<td align="center" valign="top"><img src="docs/images/teardown_puck_open.jpg" alt="The SpaceNavigator opened: the sensor board lifted from the steel base" width="285"><br><sub>Opened: the sensor assembly lifted off the steel base.</sub></td>
<td align="center" valign="top"><img src="docs/images/teardown_sensor_board.jpg" alt="Close-up of the sensor board, marked JunoS10c 3DX-200257" width="380"><br><sub>The sensor board (JunoS10c, 3DX-200257).</sub></td>
</tr>
<tr>
<td align="center" valign="top"><img src="docs/images/teardown_cap_board.jpg" alt="The board inside the puck cap, with its red connector" width="380"><br><sub>The board inside the puck, with its red connector.</sub></td>
<td align="center" valign="top"><img src="docs/images/teardown_main_board.jpg" alt="The main board with the microcontroller and USB cable, on the steel base" width="380"><br><sub>The main board and USB cable on the steel base.</sub></td>
</tr>
</table>

### Before the Mapper

<p align="center">
  <img src="docs/images/rbc9_mw2019.jpg" alt="The RBC9 SpaceNavigator binding tool with a Modern Warfare 2019 layout, over the game" width="760"><br>
  <sub>Before the Mapper: the RBC9 binding tool with a Modern Warfare 2019 layout, open over the game.</sub>
</p>

## Run it

Without Python: from the repository's Releases page, download
`SpaceNavigatorMapper_<version>_Windows.zip` (from v108.208), unzip it
anywhere and run `SpaceNavigatorMapper.exe` in its `SpaceNavigatorMapper`
folder. Or download `SpaceNavigatorMapper_<version>.exe` (from v108.217), the
same program as one file; Windows Defender may flag the single EXE when it is
downloaded (a false positive; the zip is flagged far less often).

Windows 10 or 11 with Python 3.10 or newer:

```bat
py -m pip install -r requirements.txt
py main.py
```

The Mapper runs on PyQt6 (from v108.204; before, PyQt5). Started without
PyQt6, it offers to install it with `python -m pip install PyQt6`.

`SpaceNavigatorMapper.pyw` starts it without a console window.
`RUN_DEBUG_WINDOWS.bat` keeps a console open, so you can see startup errors
(from v108.206 it asks Windows for administrator rights for that console first).

From v108.206 the Mapper always runs as administrator, so its keys reach games
and launchers that run as administrator: a start that is not starts it again
as administrator (Windows asks first, every start) and ends. Declining the
prompt starts it without administrator rights; the status bar says so. Options
> Restart as Administrator is gone.
The startup log is `%LOCALAPPDATA%\SpaceNavigatorMapper\startup.log`; an
error in a button or menu after start-up is written there too, and the Mapper
keeps running.

### Single-file edition

```bat
py tools\build_single_file.py
```

This writes `dist\SpaceNavigator_Mapper_<version>_Complete.py`: one file with
every module and the icon inside. It runs with `py <file>`; like every
edition, it keeps its profiles and settings in `Documents\SpaceNavigator Mapper`
(see *Your settings*).

### EXE

Double-click `BUILD_EXE_WINDOWS.bat`. It installs [Nuitka](https://nuitka.net/)
and the app's packages, compiles the Python code to C and then to one
`SpaceNavigatorMapper.exe` (with the app's icon and its version in the file's
properties), and puts the EXE beside `main.py`; both use the same folder in
Documents. You need Python 3.10 or newer and a C compiler: Visual
Studio Build Tools ("Desktop development with C++"), or answer Yes when Nuitka
offers to download MinGW64. The first build takes several minutes; the
generated C code stays in `build\main.build`.

The EXE runs without Python installed. Restart and auto-start use the EXE
itself. Some antivirus tools
are suspicious of new single-file EXEs; if yours quarantines it, allow it for
this folder, or use the release's zip (a folder, not one file; see
*Development*), which is flagged far less often. Microsoft Defender's false
alarms can be reported at https://www.microsoft.com/wdsi/filesubmission
("Software developer").

## Your settings

From v108.203 everything is in your Documents folder (Windows' own, also when
it is in OneDrive), in `SpaceNavigator Mapper`, outside the repository:

| Folder or file | Holds |
|---|---|
| `config\*.json` | Your profiles |
| `config\last_path.txt`, `config\last_config.json` | The profile to open at start, and the state at the last exit |
| `config\auto_profiles.json` | Auto-Profiles rules |
| `config\window_state.json` | Each view's saved position on each monitor |
| `config\ui_preferences.json` | Interface size, close-to-tray, LED |
| `config\backups\` | The profiles' backups: a copy of the previous file on every save (never pruned) |
| `shares\` | Copies of profiles saved for sharing |
| `zips\` | Game settings backups exported as ZIPs |
| `history\` | Axis History exports |

Before v108.203 these were in `configs\` beside `main.py` (or the EXE): the
first start copies that folder into `config` once, when `config` has no
profile yet, and leaves the old one as it was. `SPNAV_DOCUMENTS_DIR` puts the
Documents folder elsewhere (the tests use it).

Environment variables for troubleshooting:

| Variable | Effect |
|---|---|
| `SPNAV_UI_SCALE=0.7` | Fixed layout scale instead of the automatic one (not fitted to small screens) |
| `SPNAV_UI_SCALE_MIN`, `SPNAV_UI_SCALE_MAX` | Limits for the automatic scale (default 0.45–1.15) |
| `SPNAV_PER_MONITOR_SCALE=0` | Same layout size on every monitor |

## Project layout

```
main.py                     start the app (also: py -m spnav_mapper)
spnav_mapper/
  bootstrap.py              logged startup, single-instance lock, error dialog
  app.py                    DPI setup, QApplication, main window, deferred scans
  version.py                VERSION and REVISION_DATE (the only place to change them)
  settings.py, paths.py     constants; the folders in Documents\SpaceNavigator Mapper, the launcher
  devices.py                HID reading and decoding, LED
  keyboard_io.py            scan codes and SendInput
  macros.py                 macro steps and their non-blocking player
  bind_copy.py              Copy and Paste of a bind: its settings and comment (no Qt)
  settle.py                 the rebound settle guard ("Rebound"): the spring's bounce is not a new push (no Qt)
  tip_place.py              where a hover tip goes: beside what it explains, off the pointer (no Qt)
  axis_history.py           axis history recording, summary, CSV, graph shapes, key rows, window view (no Qt)
  axis_history_report.py    the Axis History export's chart report: one HTML page with SVG graphs (no Qt)
  profile_note.py           a profile's note: its place in the file, the name's flash states (no Qt)
  note_images.py            the note's screenshots: kept as base64, merged, copied (no Qt)
  game_settings.py          a game's settings file: display mode and monitor, read only; portable paths (no Qt)
  game_files.py             the game's settings folder as a ZIP: back up, compare, restore (no Qt)
  image_zoom.py             the viewer's zoom and pan (no Qt)
  win32.py                  windows, processes, program names, target filter
  auto_profiles.py          Auto-Profiles rules (no Qt)
  backups.py                save with backup, restore
  display_preferences.py    interface size, Windows auto-start
  restart.py                restart after a Display change
  single_instance.py        one copy at a time; a second launch shows the running copy
  ui/
    main_window.py          MainWindow: the editor, input loop, buttons, activation
    axis_panel.py           one axis: six binds, Quick Bind, NoBack per bind, Tick
    targets.py              target list and picker
    profiles.py             load / save / save-as / backups
    save_reload_dialog.py   Save/Reload's prompt, with the file name editable
    axis_history_window.py  the Axis History window (several axes), its graphs and Options switch;
                            attached to the editor; Export
    profile_note_dialog.py  the profile's note: its dialog, the profile name's flash, Options > Profile Note…
    note_pictures.py        the note's thumbnails, clipboard, Add Image…, Copy to Profiles…
    image_viewer.py         the screenshot viewer and Compare
    image_capture.py        Image Capture: the capture settings, its window, each Print Screen saved
    ticker.py               captions that scroll when they are longer than their box
    game_backup.py          the game settings backup's Backup ▾ menu, in the Profile Note window
    auto_profiles_menu.py   Auto-Profiles menu, timer, status label
    window_chrome.py        icon, title, tray, close-to-tray, Options, Display and Help menus, closing
    placement.py            Display > Positions Saved; the editor's position per monitor
    editor_fit.py           sizing to content, re-fit after a monitor change
    monitor_scale.py        per-monitor scale factors (before QApplication)
    scaling.py              S()/Sf() sizes and readable control heights
    system_font.py          Qt's default font size after a Windows scale change (until sign-out)
    title_effect.py         hover shimmer on the title; the Bind buttons' lines (Bind Dir, NoBack, Rebound)
    tips.py                 the Mapper's own hover-tip window
    menu_autoclose.py       drop-downs close once the mouse has left, not when a setting is clicked
    macro_editor.py         the macro step editor
    readme_viewer.py        the title's README drop-down: the PDF, or a window
    keyboard_popup.py, widgets.py, profile_marquee.py, ...
  resources/                the icon and the README (Markdown and PDF)
docs/images/                the photos in this README and the README PDF
tests/                      pytest suite (see below)
tools/build_single_file.py  builds the single-file edition
tools/build_readme_pdf.py   updates the README's version and function list, prints the PDF (photos put in it)
```

### The README

`spnav_mapper/resources/SpaceNavigator_Mapper_README.md` is the user's
README; edit it there. Then run:

```bat
py tools\build_readme_pdf.py
```

It rewrites the README's **Version:** line and its section 8 (every
function and method with the first line of its docstring), then prints
`SpaceNavigator_Mapper_README.pdf` beside it with [pandoc](https://pandoc.org)
and Chrome or Edge (`--md-only` skips the PDF). The tests fail when the
README no longer matches the source, or when a function has no docstring.

`MainWindow` is put together from mixins (`TargetsMixin`, `ProfilesMixin`,
`AutoProfilesMixin`, `WindowChromeMixin`). Its `__init__`
runs their setup steps in a fixed order; read it first.

## Development

```bat
py -m pip install -r requirements-dev.txt
py -m pytest
py -m ruff check .
py -m ruff format .
```

The tests need neither Windows, a display nor a device. `tests/fakeqt.py` is a
small stand-in for PyQt6, Win32, the registry and a HID SpaceNavigator, with
virtual time; it is as strict as PyQt6 itself about modules and enums
(`tests/qt6_api.py`), and `tests/test_qt6.py` checks every source file against it. `tests/session.py` starts the whole app on it, moves the axes,
clicks through the menus, and records what a user would see and every key sent.
`tests/test_session.py` checks those sessions, and `tests/test_noback.py`
checks NoBack and Tick against the real axis code, and `tests/test_placement.py`
checks placement on two monitors with different scale factors. GitHub Actions
runs all of this on every push, and pushing a version tag (for example
`v108.208`) additionally builds the Mapper with Nuitka on a Windows runner and
publishes `SpaceNavigatorMapper_<version>_Windows.zip` on the repository's
Releases page: a `SpaceNavigatorMapper` folder with `SpaceNavigatorMapper.exe`
and the files it needs. Unzip it anywhere and run the EXE inside; keep the
folder's files together. From v108.217 the release also has
`SpaceNavigatorMapper_<version>.exe`, the same program as one self-unpacking
EXE (as `BUILD_EXE_WINDOWS.bat` makes it). (Up to v108.207 the release was that
EXE alone, which Microsoft Defender took for a Trojan when downloaded: a false
alarm common to such EXEs, much rarer for a plain folder.)

These tests don't replace trying a change on Windows with the device.
Real Qt layout, fonts, multiple monitors, the tray and HID timing are only
modelled roughly.

Conventions:

- Catch specific exceptions. A broad `except Exception` belongs only at a real
  boundary (a Win32 call, the HID device, a file, a Qt callback that must
  never crash the app), and should log or show something.
- Change the version only in `spnav_mapper/version.py`, and add a line to
  `CHANGELOG.md`.
- Keep names free of version numbers. History goes in the changelog.

## License

MIT — see `LICENSE`. Use it, change it, share it; keep the copyright
notice, and it comes with no warranty.
