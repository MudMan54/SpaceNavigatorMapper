"""The app's source against PyQt6 (v108.204), and the start-up check for PyQt6.

The stand-in Qt (fakeqt.py) catches what the scripted sessions run; these read
every line, so a path no session takes cannot hold a PyQt5 name either.
"""

import ast
import pathlib
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import qt6_api as api  # noqa: E402

from spnav_mapper import bootstrap  # noqa: E402

PACKAGE = HERE.parent / "spnav_mapper"
SOURCES = sorted(PACKAGE.rglob("*.py"))


def parsed():
    for path in SOURCES:
        yield path.relative_to(PACKAGE.parent), ast.parse(path.read_text(encoding="utf-8"))


def qt_names(tree):
    """{local name: PyQt6 class} and the PyQt6 modules imported as modules, for one file."""
    classes, modules = {}, {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("PyQt6"):
            for alias in node.names:
                if node.module == "PyQt6":
                    modules[alias.asname or alias.name] = alias.name
                else:
                    classes[alias.asname or alias.name] = alias.name
    return classes, modules


def qt_class(node, classes, modules):
    """The PyQt6 class an expression names (QFrame, QtWidgets.QFrame), or None."""
    if isinstance(node, ast.Name):
        return classes.get(node.id)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in modules:
        return node.attr
    return None


def test_nothing_imports_pyqt5():
    found = []
    for path, tree in parsed():
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            found += [
                f"{path}:{node.lineno} {n}"
                for n in names
                if n.split(".")[0] in ("PyQt5", "PySide2", "PySide6")
            ]
    assert found == []


def test_every_qt_name_comes_from_its_pyqt6_module():
    wrong = []
    for path, tree in parsed():
        for node in ast.walk(tree):
            if not (isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("PyQt6")):
                continue
            for alias in node.names:
                if node.module == "PyQt6":
                    ok = alias.name in api.MODULES or alias.name == "sip"
                else:
                    ok = api.MODULE_OF.get(alias.name) == node.module.split(".")[1]
                if not ok:
                    home = api.MODULE_OF.get(alias.name, "nowhere in qt6_api")
                    wrong.append(f"{path}:{node.lineno} {alias.name} from {node.module} (it is in {home})")
    assert wrong == []


def test_every_enum_is_scoped_and_known():
    # PyQt6 has only the scoped names: Qt.AlignmentFlag.AlignLeft, never Qt.AlignLeft.
    wrong = []
    for path, tree in parsed():
        classes, modules = qt_names(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Attribute):
                continue
            owner = qt_class(node.value, classes, modules)
            if owner is not None and (node.attr[:1].isupper() or node.attr[:3] in ("AA_", "WA_")):
                if api.enum_of(owner, node.attr) is None:
                    hit = api.scoped(owner, node.attr)
                    hint = f" (PyQt6: {owner}.{hit[1]}.{node.attr})" if hit else ""
                    wrong.append(f"{path}:{node.lineno} {owner}.{node.attr}{hint}")
                continue
            inner = node.value
            if isinstance(inner, ast.Attribute):
                owner = qt_class(inner.value, classes, modules)
                found = api.enum_of(owner, inner.attr) if owner else None
                if found and node.attr not in dict(api.members(*found)) and not node.attr.startswith("_"):
                    wrong.append(f"{path}:{node.lineno} {owner}.{inner.attr}.{node.attr} is not in qt6_api")
    assert wrong == []


def test_no_pyqt5_only_calls():
    # exec_() is gone; QFontMetrics.width() is gone (horizontalAdvance); QDesktopWidget is gone.
    wrong = []
    for path, tree in parsed():
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "exec_":
                wrong.append(f"{path}:{node.lineno} exec_")
            if isinstance(node, ast.Name) and node.id in api.GONE:
                wrong.append(f"{path}:{node.lineno} {node.id}")
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "width"
                and not isinstance(node.func.value, ast.Call)  # a call's result: boundingRect(...).width()
            ):
                receiver = ast.unparse(node.func.value)
                if "metrics" in receiver.lower() or "QFontMetrics" in receiver or receiver.endswith("fm"):
                    wrong.append(f"{path}:{node.lineno} {receiver}.width()")
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "desktop"
            ):
                wrong.append(f"{path}:{node.lineno} desktop()")
    assert wrong == []


def enum_kind(node, classes, modules):
    """'Owner.Enum' when node is Owner.Enum.Member of PyQt6, else None."""
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute):
        owner = qt_class(node.value.value, classes, modules)
        found = api.enum_of(owner, node.value.attr) if owner else None
        if found:
            return found, api.ENUMS[found[0]][found[1]][0]
    return None


def outside_calls(node):
    """node and what it holds, but not what goes into a call (int(f(Qt.X.Y)) is int of f's answer)."""
    if isinstance(node, ast.Call):
        return
    yield node
    for child in ast.iter_child_nodes(node):
        yield from outside_calls(child)


def test_enums_are_not_used_as_ints():
    # PyQt6's enums are not ints (except the IntEnum / IntFlag ones): int() of one fails, and two
    # kinds of flags cannot be OR-ed (Qt.AlignmentFlag | Qt.TextFlag): qt_compat.flags_int() does that.
    wrong = []
    for path, tree in parsed():
        classes, modules = qt_names(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "int":
                for arg in node.args:
                    for inner in outside_calls(arg):
                        kind = enum_kind(inner, classes, modules)
                        if kind and kind[1] in ("Enum", "Flag"):
                            wrong.append(f"{path}:{node.lineno} int({ast.unparse(arg)})")
            if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.BitOr, ast.BitAnd)):
                kinds = set()
                for side in (node.left, node.right):
                    for inner in outside_calls(side):
                        kind = enum_kind(inner, classes, modules)
                        if kind:
                            kinds.add(kind[0])
                if len(kinds) > 1:
                    wrong.append(f"{path}:{node.lineno} {ast.unparse(node)}")
    assert wrong == []


def test_no_python_native_event_hooks():
    # v108.205: a Python nativeEvent() crashed PyQt6 when Qt made the window (access violation in
    # winId()); native messages are caught with a Win32 window subclass (ui/window_messages.py).
    hooks = []
    for path, tree in parsed():
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in (
                "nativeEvent",
                "nativeEventFilter",
                "winEvent",
            ):
                hooks.append(f"{path}:{node.lineno} {node.name}")
    assert hooks == []


def test_the_api_table_is_consistent():
    # Every enum's members are unique names; every class with enums has a PyQt6 module; every base is a class.
    for owner, enums in api.ENUMS.items():
        assert owner in api.MODULE_OF, owner
        for name, (kind, _text) in enums.items():
            assert kind in api.KINDS, (owner, name)
            names = [member for member, _value in api.members(owner, name)]
            assert len(names) == len(set(names)), (owner, name)
    for cls, base in api.BASES.items():
        assert cls in api.MODULE_OF and base in api.MODULE_OF, (cls, base)


# --- the start-up check for PyQt6 ------------------------------------------------------------------
class Asked:
    def __init__(self, answer):
        self.answer, self.asked, self.told, self.pip = answer, [], [], []

    def ask(self, title, text):
        self.asked.append(text)
        return self.answer

    def tell(self, title, text):
        self.told.append(text)

    def run_pip(self, ok):
        def run(command):
            self.pip.append(command)
            return ok

        return run


def test_pyqt6_there_starts_at_once():
    who = Asked(True)
    assert bootstrap.qt_ready(lambda *a: ("", ""), who.ask, who.run_pip(True), who.tell, built_exe=False)
    assert who.asked == who.told == who.pip == []


def test_pyqt6_missing_offers_to_install_it():
    who = Asked(True)
    answers = iter([("ModuleNotFoundError: No module named 'PyQt6'", "PyQt6"), ("", "")])
    assert bootstrap.qt_ready(lambda *a: next(answers), who.ask, who.run_pip(True), who.tell, built_exe=False)
    assert "runs on PyQt6" in who.asked[0] and "-m pip install PyQt6" in who.asked[0]
    assert who.pip == [bootstrap.pip_command()] and who.told == []


@pytest.mark.parametrize("answer, pip_ok", [(False, True), (True, False)])
def test_pyqt6_not_installed_says_how(answer, pip_ok):
    who = Asked(answer)
    missing = ("ModuleNotFoundError: No module named 'PyQt6'", "PyQt6")
    assert not bootstrap.qt_ready(lambda *a: missing, who.ask, who.run_pip(pip_ok), who.tell, built_exe=False)
    assert (
        len(who.told) == 1
        and "-m pip install PyQt6" in who.told[0]
        and "start the Mapper again" in who.told[0]
    )
    assert len(who.pip) == (1 if answer else 0)


def test_another_missing_module_is_not_blamed_on_pyqt6():
    # v108.204's EXE: "No module named 'email'" came from the check itself, and it offered to install PyQt6.
    who = Asked(True)
    why = ("ModuleNotFoundError: No module named 'email'", "email")
    assert not bootstrap.qt_ready(lambda *a: why, who.ask, who.run_pip(True), who.tell, built_exe=False)
    assert who.asked == [] and who.pip == []
    assert "PyQt6 is installed" in who.told[0] and "'email'" in who.told[0]


def test_the_exe_never_offers_pip():
    who = Asked(True)
    why = ("ModuleNotFoundError: No module named 'PyQt6'", "PyQt6")
    assert not bootstrap.qt_ready(lambda *a: why, who.ask, who.run_pip(True), who.tell, built_exe=True)
    assert who.asked == [] and who.pip == [] and "EXE could not load part of itself" in who.told[0]


def test_the_check_does_not_import_email():
    # importlib.invalidate_caches() imports importlib.metadata and email, which the EXE does not carry.
    import subprocess

    code = (
        "import sys; from spnav_mapper import bootstrap; bootstrap.note = lambda *a: None; "
        "bootstrap._import_qt(); print('email' in sys.modules, 'importlib.metadata' in sys.modules)"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=PACKAGE.parent)
    assert out.stdout.split() == ["False", "False"], out.stderr


def test_pip_runs_with_python_exe_not_pythonw(tmp_path, monkeypatch):
    (tmp_path / "python.exe").write_text("")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "pythonw.exe"))
    assert bootstrap.pip_command() == [str(tmp_path / "python.exe"), "-m", "pip", "install", "PyQt6"]
