"""v108.206: the Mapper always starts as administrator (Windows asks first)."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import fakeqt  # noqa: E402,F401  (stands in for PyQt6 and Windows)

from spnav_mapper import admin_start  # noqa: E402


def run(argv, elevated=False, running=False, answer=42):
    """ensure_administrator with Windows' answers given: (ends, starts made, outcome)."""
    starts = []

    def start(command, directory):
        starts.append(command)
        if isinstance(answer, Exception):
            raise answer
        return answer

    ends = admin_start.ensure_administrator(
        argv=argv,
        elevated=elevated,
        running=lambda _argv: running,
        start=start,
        directory="C:\\Mapper",
    )
    return ends, starts, admin_start.STATE["outcome"]


def command_for(*arguments):
    return ["pythonw.exe", "SpaceNavigatorMapper.pyw", *arguments]


@pytest.fixture(autouse=True)
def plain_command(monkeypatch):
    import spnav_mapper.restart as restart

    monkeypatch.setattr(restart, "launch_command", command_for)
    yield
    admin_start.STATE["outcome"] = ""


def test_a_start_that_is_not_administrator_starts_one_that_is_and_ends():
    ends, starts, outcome = run(["main.py", "--start-in-tray"])
    assert ends is True and outcome == ""
    assert starts == [["pythonw.exe", "SpaceNavigatorMapper.pyw", "--start-in-tray", "--as-administrator"]]


def test_the_prompt_declined_starts_without_the_rights_and_says_so():
    ends, starts, outcome = run(["main.py"], answer=admin_start.DECLINED)
    assert ends is False and len(starts) == 1 and outcome == "declined"
    assert admin_start.status_text().startswith(
        "⚠ Not running as administrator: the Windows prompt was declined"
    )


@pytest.mark.parametrize("answer", [2, OSError("no shell")])
def test_a_failed_start_starts_without_the_rights(answer):
    ends, _starts, outcome = run(["main.py"], answer=answer)
    assert ends is False and outcome == "failed"
    assert "did not start it as administrator" in admin_start.status_text()


@pytest.mark.parametrize(
    "argv, elevated, running, why",
    [
        (["main.py"], True, False, "already running as administrator"),
        (["main.py"], None, False, "cannot tell"),
        (["main.py", "--as-administrator"], False, False, "Windows gave it no administrator rights"),
        (["main.py", "--exit"], False, False, "an exit request"),
        (["main.py", "--restart-ui-scale"], False, True, "a restart keeps"),
        (["main.py"], False, True, "only shows the copy already running"),
    ],
)
def test_no_prompt_where_none_is_needed(argv, elevated, running, why):
    assert why in admin_start.reason_not_to_ask(argv, elevated, lambda: running)
    ends, starts, outcome = run(argv, elevated=elevated, running=running)
    assert ends is False and starts == [] and outcome == ""
    assert admin_start.status_text() == ""


def test_the_marker_is_added_once():
    command = admin_start.administrator_command(["main.py", "--as-administrator", "--restore"], command_for)
    assert command == ["pythonw.exe", "SpaceNavigatorMapper.pyw", "--restore", "--as-administrator"]


def test_runas_passes_the_arguments_and_folder():
    calls = []

    def shell(*args):
        calls.append(args)
        return 42

    answer = admin_start.shell_execute_runas(
        ["C:\\Py\\pythonw.exe", "C:\\My Mapper\\main.pyw", "--as-administrator"], "C:\\My Mapper", shell
    )
    assert answer == 42
    assert calls == [
        (
            None,
            "runas",
            "C:\\Py\\pythonw.exe",
            '"C:\\My Mapper\\main.pyw" --as-administrator',
            "C:\\My Mapper",
            1,
        )
    ]


def test_the_taskbar_restore_needs_no_prompt_while_any_copy_runs(monkeypatch):
    from spnav_mapper import single_instance

    monkeypatch.setattr(single_instance, "find_running_windows", lambda: [101])
    monkeypatch.setattr(single_instance, "running_version", lambda windows: 108150)
    assert admin_start.copy_running(["main.py", "--restore"]) is True
    assert admin_start.copy_running(["main.py"]) is False  # another version: this start replaces it
    monkeypatch.setattr(single_instance, "find_running_windows", lambda: [])
    assert admin_start.copy_running(["main.py", "--restore"]) is False


def test_the_options_menu_has_no_administrator_item():
    source = (pathlib.Path(__file__).resolve().parents[1] / "spnav_mapper" / "ui" / "elevation.py").read_text(
        encoding="utf-8"
    )
    assert "Restart as Administrator\"" not in source and "QAction" not in source


def test_launch_ends_once_the_administrator_copy_is_started(monkeypatch):
    from spnav_mapper import bootstrap, single_instance

    taken = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(bootstrap, "_install_exception_handlers", lambda: None)
    monkeypatch.setattr(admin_start, "ensure_administrator", lambda: True)
    monkeypatch.setattr(single_instance, "acquire_single_instance", lambda **k: taken.append(k) or True)
    monkeypatch.setattr(bootstrap, "_start_ui", lambda: "started")
    assert bootstrap.launch() == 0 and taken == []  # ended before the one-copy lock
    monkeypatch.setattr(admin_start, "ensure_administrator", lambda: False)
    assert bootstrap.launch() == "started" and len(taken) == 1


class _Kernel32:
    """CreateMutexW as Windows answers a start that is not administrator while the
    copy holding the lock is: no handle, ERROR_ACCESS_DENIED."""

    def __init__(self, error):
        import ctypes

        self.error, self.ctypes = error, ctypes

        class _Call:
            def __init__(inner, result):
                inner.result, inner.argtypes, inner.restype = result, None, None

            def __call__(inner, *args):
                self.last = self.error
                return inner.result

        self.CreateMutexW = _Call(0 if error == 5 else 77)
        self.CloseHandle = _Call(1)


@pytest.mark.parametrize("request_kind, message", [("exit", "exit"), ("restore", "restore")])
def test_a_lock_held_by_an_administrator_copy_is_taken_not_an_error(monkeypatch, request_kind, message):
    # v108.209: the taskbar's Exit (and Restore, and a second start) did nothing
    # while the Mapper ran as administrator: Windows refused to open its lock, and
    # the start stopped with "Unable to create the instance lock".
    import ctypes

    from spnav_mapper import single_instance

    kernel = _Kernel32(5)
    posted = []
    monkeypatch.setattr(ctypes, "WinDLL", lambda name, **k: kernel, raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: kernel.last, raising=False)
    monkeypatch.setattr(single_instance, "exit_message_id", lambda: "exit")
    monkeypatch.setattr(single_instance, "restore_message_id", lambda: "restore")
    monkeypatch.setattr(single_instance, "_restore_existing_window", lambda m: posted.append(m) or True)
    assert single_instance.acquire_single_instance(request=request_kind) is False
    assert posted == [message] and single_instance.restored_existing is True
    # Asked only to look (a restart's handshake): taken, nothing posted.
    posted.clear()
    assert single_instance.acquire_single_instance(restore_existing=False) is False
    assert posted == [] and single_instance.restored_existing is False
    # Any other refusal is still an error.
    kernel.error = 6
    kernel.CreateMutexW.result = 0
    with pytest.raises(OSError):
        single_instance.acquire_single_instance()
