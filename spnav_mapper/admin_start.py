"""Always start as administrator (v108.206).

Windows does not let a program that is not running as administrator send
keys to one that is, and some games and launchers run as administrator.
From v108.206 every start that is not administrator starts the Mapper again
as administrator (Windows asks first) and ends; before, Options > Restart as
Administrator did that on request, and the item is gone.

No Windows prompt for:

* a start that already runs as administrator, or one this step started
  (AS_ADMIN_ARG): never a second prompt, even where Windows starts it
  without the rights (UAC off on a standard account);
* the taskbar's Exit SpaceNavigator Mapper (--exit): it only asks the
  running copy to exit;
* a start that only shows the copy already running (the same version, or
  any version for the taskbar's Restore): Windows lets it, the running copy
  accepts those messages (v108.174);
* a restart (a Display size): the new copy has the old copy's rights;
* a Mapper that cannot tell whether it runs as administrator.

The prompt declined (or the new start failing), the Mapper starts without
administrator rights, says so in the status bar and the log, and warns, as
before, when its keys cannot reach a program running as administrator.
"""

from __future__ import annotations

import subprocess
import sys

AS_ADMIN_ARG = "--as-administrator"  # the start this step made
EXIT_ARG, RESTORE_ARG, RESTART_ARG = "--exit", "--restore", "--restart-ui-scale"
SHELL_EXECUTE_OK = 32  # ShellExecute's answers of 32 and below are errors
DECLINED = 5  # ERROR_ACCESS_DENIED: the Windows prompt declined
SW_SHOWNORMAL = 1

# What this start did, for the window: "" (nothing to say), "declined" or "failed".
STATE = {"outcome": ""}


def _note(message):
    """Write a line to the start-up log."""
    try:
        from .bootstrap import note

        note(message)
    except Exception:
        pass


def reason_not_to_ask(argv, elevated, copy_running):
    """Why this start does not ask Windows for administrator rights; "" when it should ask.

    `elevated`: True, False or None (cannot tell); `copy_running()`: True when
    the start only shows the copy already running.
    """
    if elevated is True:
        return "already running as administrator"
    if elevated is None:
        return "cannot tell whether it runs as administrator"
    if AS_ADMIN_ARG in argv:
        return "started as administrator, but Windows gave it no administrator rights"
    if EXIT_ARG in argv:
        return "an exit request"
    if RESTART_ARG in argv:
        return "a restart keeps the previous copy's rights"
    if copy_running():
        return "it only shows the copy already running"
    return ""


def administrator_command(argv, command_for=None):
    """The start as administrator: this start's arguments, and AS_ADMIN_ARG once."""
    if command_for is None:
        from .restart import launch_command as command_for
    arguments = [a for a in argv[1:] if a != AS_ADMIN_ARG] + [AS_ADMIN_ARG]
    return command_for(*arguments)


def shell_execute_runas(command, directory, shell_execute=None):
    """Start `command` as administrator (Windows asks first): ShellExecute's answer.

    Above 32 it started; 5 is the prompt declined.
    """
    if shell_execute is None:
        import ctypes

        shell_execute = ctypes.windll.shell32.ShellExecuteW
    answer = shell_execute(
        None, "runas", command[0], subprocess.list2cmdline(command[1:]), str(directory), SW_SHOWNORMAL
    )
    return int(answer or 0)


def copy_running(argv):
    """True when this start only shows the copy already running (no administrator start needed)."""
    from . import single_instance
    from .version import VERSION

    windows = single_instance.find_running_windows()
    if not windows:
        return False
    if RESTORE_ARG in argv:
        return True  # the taskbar's Restore shows whichever copy runs
    return single_instance.running_version(windows) == single_instance.version_number(VERSION)


def ensure_administrator(argv=None, elevated=None, running=None, start=None, directory=None):
    """Start the Mapper again as administrator when this start is not; True when this start should end.

    `elevated`, `running(argv)` and `start(command, directory)` replace asking
    Windows (tests).
    """
    argv = list(sys.argv if argv is None else argv)
    STATE["outcome"] = ""
    if elevated is None:
        from .win32 import mapper_elevated

        elevated = mapper_elevated()
    running = copy_running if running is None else running
    try:
        why = reason_not_to_ask(argv, elevated, lambda: running(argv))
    except Exception as exc:  # the running copy could not be looked for: ask anyway
        _note("Looking for a running copy failed: " + repr(exc))
        why = reason_not_to_ask(argv, elevated, lambda: False)
    if why:
        _note(f"No administrator start: {why}.")
        return False
    if directory is None:
        from .paths import APP_DIR

        directory = APP_DIR
    start = shell_execute_runas if start is None else start
    try:
        command = administrator_command(argv)
        _note("Starting as administrator (Windows asks first): " + subprocess.list2cmdline(command))
        answer = start(command, directory)
    except Exception as exc:
        STATE["outcome"] = "failed"
        _note("Starting as administrator failed: " + repr(exc) + "; starting without administrator rights.")
        return False
    if answer > SHELL_EXECUTE_OK:
        _note("Started as administrator; this start ends.")
        return True
    STATE["outcome"] = "declined" if answer == DECLINED else "failed"
    _note(
        "Not started as administrator: "
        + ("the Windows prompt was declined" if answer == DECLINED else f"ShellExecute answered {answer}")
        + "; starting without administrator rights."
    )
    return False


def status_text():
    """The status bar's word on this start's rights ("" when there is nothing to say)."""
    if STATE["outcome"] == "declined":
        return (
            "⚠ Not running as administrator: the Windows prompt was declined. "
            "Keys cannot reach a program that runs as administrator."
        )
    if STATE["outcome"] == "failed":
        return (
            "⚠ Not running as administrator: Windows did not start it as administrator. "
            "Keys cannot reach a program that runs as administrator."
        )
    return ""
