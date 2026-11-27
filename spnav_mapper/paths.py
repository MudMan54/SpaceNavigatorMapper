r"""Where the app lives and where it keeps its profiles and settings.

v108.203 (Don): everything the Mapper saves is in the user's Documents
folder (as Windows has it, also when it was moved to OneDrive):

    Documents\SpaceNavigator Mapper\config            the profiles and the Mapper's settings
    Documents\SpaceNavigator Mapper\config\backups    the profiles' backups (and game_settings)
    Documents\SpaceNavigator Mapper\shares            the copies saved for sharing
    Documents\SpaceNavigator Mapper\zips              the game settings backups exported as ZIPs
    Documents\SpaceNavigator Mapper\history           the Axis History exports

Before v108.203 the profiles were in configs/ beside the launcher (main.py,
the single-file edition's .py or the EXE): move_old_configs() copies that
folder over once, when the new one has no profile yet.
"""

import json
import os
import shutil
import sys
import time
from pathlib import Path


def entry_point():
    """The script that starts the app (main.py, or the single-file edition)."""
    single = globals().get("_single_file_entry")  # set by the single-file loader
    if single:
        return Path(single)
    return Path(__file__).resolve().parent.parent / "main.py"


def _restart_app_dir():
    """The folder of the copy that restarted this one (Display size change), or "".

    v108.164: a restarted copy uses the same folder, and so the same configs,
    whatever its own location says. The variable is removed so that it is not
    passed on.
    """
    folder = os.environ.pop("SPNAV_RESTART_APP_DIR", "")
    if folder and "--restart-ui-scale" in sys.argv and os.path.isdir(folder):
        return os.path.abspath(folder)
    return ""


def _app_base_dir():
    """The launcher's folder: the EXE's, or main.py's, or the single-file edition's (the old configs folder's place)."""
    restarted = _restart_app_dir()
    if restarted:
        return restarted
    # Nuitka onefile: __compiled__.containing_dir is the EXE's folder,
    # not Nuitka's temporary extraction directory.
    try:
        return os.path.abspath(__compiled__.containing_dir)  # noqa: F821
    except (NameError, AttributeError):
        pass
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return str(entry_point().resolve().parent)


APP_DIR = _app_base_dir()
try:
    os.chdir(APP_DIR)  # Relative profile paths in older configs resolve from here.
except OSError:
    pass
DOCUMENTS_ENV = "SPNAV_DOCUMENTS_DIR"  # the tests (or a portable setup) put "Documents" elsewhere
DATA_FOLDER_NAME = "SpaceNavigator Mapper"


def documents_dir():
    """The user's Documents folder: Windows' own (moved to OneDrive or elsewhere), else
    %USERPROFILE%\\Documents; SPNAV_DOCUMENTS_DIR when it is set."""
    folder = os.environ.get(DOCUMENTS_ENV, "").strip()
    if folder:
        return os.path.abspath(folder)
    if sys.platform == "win32":
        try:
            from .win32 import documents_folder

            found = documents_folder()
            if found:
                return found
        except Exception:  # noqa: BLE001 - the plain folder below is the answer then
            pass
    home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    return os.path.join(home, "Documents")


DATA_DIR = os.path.join(documents_dir(), DATA_FOLDER_NAME)
CONFIG_DIR = os.path.join(DATA_DIR, "config")  # profiles, last_config.json, auto_profiles.json, …
BACKUP_DIR = os.path.join(CONFIG_DIR, "backups")
SHARES_DIR = os.path.join(DATA_DIR, "shares")
ZIPS_DIR = os.path.join(DATA_DIR, "zips")
HISTORY_DIR = os.path.join(DATA_DIR, "history")
OLD_CONFIG_DIR = os.path.join(APP_DIR, "configs")  # before v108.203
MOVED_NOTE = "copied_from.txt"
LAST_CONFIG_FILE = os.path.join(CONFIG_DIR, "last_config.json")
LAST_PATH_FILE = os.path.join(CONFIG_DIR, "last_path.txt")
RESOURCE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources")


def shown_path(path):
    """A folder or file as the user knows it: Documents\\SpaceNavigator Mapper\\… (v108.203)."""
    path = os.path.normpath(str(path))
    root = os.path.normpath(documents_dir())
    if os.path.normcase(path).startswith(os.path.normcase(root) + os.sep):
        return "Documents" + path[len(root) :]
    return path


def ready(folder):
    """`folder`, made if it is not there yet (a file dialog then opens in it)."""
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        pass
    return folder


def _inside(path, folder):
    """The part of `path` after `folder` ("" for the folder itself), or None when outside it."""
    try:
        path = os.path.normpath(os.path.abspath(str(path)))
        folder = os.path.normpath(os.path.abspath(str(folder)))
    except (TypeError, ValueError):
        return None
    if os.path.normcase(path) == os.path.normcase(folder):
        return ""
    if os.path.normcase(path).startswith(os.path.normcase(folder) + os.sep):
        return path[len(folder) + 1 :]
    return None


def moved(path, old=None, new=None):
    """A path into the old configs folder beside the Mapper, as it is in the new config folder
    (v108.203); any other path as it is."""
    if not path:
        return path
    rest = _inside(path, old or OLD_CONFIG_DIR)
    if rest is None:
        return path
    return os.path.join(new or CONFIG_DIR, rest) if rest else (new or CONFIG_DIR)


def _repoint(value, old, new):
    """Every path in `value` (a JSON value) that points into `old`, pointed into `new`."""
    if isinstance(value, str):
        return moved(value, old, new) if _inside(value, old) is not None else value
    if isinstance(value, list):
        return [_repoint(v, old, new) for v in value]
    if isinstance(value, dict):
        return {k: _repoint(v, old, new) for k, v in value.items()}
    return value


def move_old_configs(old=None, new=None):
    """v108.203: copy the configs folder beside the Mapper (where the profiles and settings were
    kept before) into Documents\\SpaceNavigator Mapper\\config, once: only when the new folder has
    no profile yet. The old folder is left as it was. Paths in last_path.txt and the settings
    files that point into the old folder are pointed into the new one. Returns the number of
    files copied (0: nothing to copy)."""
    old, new = old or OLD_CONFIG_DIR, new or CONFIG_DIR
    try:
        if not os.path.isdir(old) or _inside(new, old) is not None or _inside(old, new) is not None:
            return 0
        if os.path.isdir(new) and any(n.lower().endswith(".json") for n in os.listdir(new)):
            return 0
        copied = 0
        for root, _dirs, files in os.walk(old):
            target = os.path.join(new, os.path.relpath(root, old))
            os.makedirs(target, exist_ok=True)
            for name in files:
                destination = os.path.join(target, name)
                if not os.path.exists(destination):
                    shutil.copy2(os.path.join(root, name), destination)
                    copied += 1
        last = os.path.join(new, "last_path.txt")
        if os.path.isfile(last):
            with open(last, encoding="utf-8") as stream:
                text = stream.read().strip()
            if _inside(text, old) is not None:
                with open(last, "w", encoding="utf-8") as stream:
                    stream.write(moved(text, old, new))
        for name in ("auto_profiles.json", "ui_preferences.json", "window_state.json"):
            settings = os.path.join(new, name)
            try:
                with open(settings, encoding="utf-8") as stream:
                    data = json.load(stream)
            except (OSError, ValueError):
                continue
            pointed = _repoint(data, old, new)
            if pointed != data:
                with open(settings, "w", encoding="utf-8") as stream:
                    json.dump(pointed, stream, indent=2, ensure_ascii=False)
        with open(os.path.join(new, MOVED_NOTE), "w", encoding="utf-8") as stream:
            stream.write(f"Copied from {old} on {time.strftime('%Y-%m-%d %H:%M')} ({copied} files).\n")
        return copied
    except OSError:
        return 0
