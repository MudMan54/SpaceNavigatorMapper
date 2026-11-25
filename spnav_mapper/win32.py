"""Win32 window, process and program-name helpers (no Qt).

One implementation of each lookup the Mapper needs: visible top-level
windows, the process and EXE behind a window, the foreground window, and a
friendly program name from an EXE's version resource. The target filter that
hides consoles, system programs and the Mapper itself also lives here.
"""

import ctypes
import os
import unicodedata
from ctypes import wintypes
from fnmatch import fnmatchcase

try:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
except AttributeError:  # not Windows: pure helpers stay importable for tests
    user32 = kernel32 = None

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
EnumWindowsProc = (
    ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    if hasattr(ctypes, "WINFUNCTYPE")
    else None
)

if user32 is not None:
    user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL


# --------------------------------------------------------------------------
# Target filter. Edit these lists to hide more programs from the target list.
# Wildcards '*' and '?' are supported (fnmatch rules), case-insensitive.
# --------------------------------------------------------------------------
OMIT_EXE_PATTERNS = [
    'cmd.exe',
    'conhost.exe',
    'powershell.exe',
    'pwsh.exe',
    'nahimic3.exe',
    'dopus.exe',
    'brave.exe',
    'windowsterminal.exe',
    'systemsettings.exe',
    'systemsettingsbroker.exe',
    'taskmgr.exe',
]

OMIT_TITLE_PATTERNS = [
    'command prompt*',
    'windows powershell*',
    'powershell*',
    'windows terminal*',
    'settings*',
]

OMIT_CLASS_PATTERNS = [
    'ConsoleWindowClass',
]

# Programs whose full path starts with one of these (case-insensitive) are
# hidden. By default that is everything under %WINDIR% (e.g. C:\Windows\).
OMIT_PATH_PREFIXES = [(os.environ.get('WINDIR') or r'C:\Windows').lower()]


def matches_any(name, patterns):
    """True when text matches any wildcard pattern (case-insensitive)."""
    text = (name or '').lower()
    return any(fnmatchcase(text, str(p).lower()) for p in (patterns or []))


def is_omitted_target(title, exe_path, class_name):
    """True when a window must not be offered as a mapping target."""
    low = (exe_path or '').lower()
    if any(low.startswith(prefix) for prefix in OMIT_PATH_PREFIXES):
        return True
    if matches_any(class_name, OMIT_CLASS_PATTERNS):
        return True
    if matches_any(os.path.basename(exe_path or '').lower(), OMIT_EXE_PATTERNS):
        return True
    if matches_any(title or '', OMIT_TITLE_PATTERNS):
        return True
    lowered = (title or '').lower()
    return 'spnav' in lowered and 'mapper' in lowered  # the Mapper's own window


# --------------------------------------------------------------------------
# Windows and processes
# --------------------------------------------------------------------------
def window_title(hwnd):
    """A window's title text."""
    try:
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value or ""
    except (OSError, AttributeError, ctypes.ArgumentError):
        return ""


def window_class(hwnd):
    """A window's class name."""
    try:
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        return buf.value
    except (OSError, AttributeError, ctypes.ArgumentError):
        return ''


def window_pid(hwnd):
    """The process id that owns a window."""
    try:
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)
    except (OSError, AttributeError, ctypes.ArgumentError):
        return 0


def process_image_path(pid):
    """Full EXE path of a process, or "" when it cannot be opened."""
    if not pid:
        return ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
        try:
            psapi = ctypes.WinDLL('psapi')
            if psapi.GetModuleFileNameExW(handle, None, buf, len(buf)):
                return buf.value
        except OSError:
            pass
        return ""
    finally:
        kernel32.CloseHandle(handle)


# --- Programs running as administrator (v108.174) -----------------------------
# Windows does not let a program that is not running as administrator send
# keys to one that is (User Interface Privilege Isolation): SendInput reports
# nothing, the keys just do not arrive.
TOKEN_QUERY = 0x0008
TOKEN_ELEVATION_CLASS = 20  # TokenElevation
ERROR_ACCESS_DENIED = 5


def _token_elevation(process_handle):
    """(True / False, 0) for a process's token, or (None, the Windows error) when it cannot be read."""
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetTokenInformation.restype = wintypes.BOOL
    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(process_handle, TOKEN_QUERY, ctypes.byref(token)):
        return None, int(ctypes.get_last_error() or 0)
    try:
        elevated, size = wintypes.DWORD(0), wintypes.DWORD(0)
        ok = advapi32.GetTokenInformation(
            token, TOKEN_ELEVATION_CLASS, ctypes.byref(elevated), ctypes.sizeof(elevated), ctypes.byref(size)
        )
        return (bool(elevated.value) if ok else None), 0
    finally:
        kernel.CloseHandle(token)


def mapper_elevated():
    """True when the Mapper itself runs as administrator (None: it cannot tell)."""
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        elevated, _error = _token_elevation(kernel.GetCurrentProcess())
        return elevated
    except (OSError, AttributeError, ValueError, ctypes.ArgumentError):
        return None


def process_elevated(pid):
    """True when process `pid` runs as administrator, False when not, None when it cannot tell.

    A process whose token this copy may not read is a program running as
    administrator (or a part of Windows): either way it gets no keys from a
    copy that is not.
    """
    if not pid:
        return None
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        handle = kernel.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return True if int(ctypes.get_last_error() or 0) == ERROR_ACCESS_DENIED else None
        try:
            elevated, error = _token_elevation(handle)
        finally:
            kernel.CloseHandle(handle)
        if elevated is None and error == ERROR_ACCESS_DENIED:
            return True
        return elevated
    except (OSError, AttributeError, ValueError, ctypes.ArgumentError):
        return None


def window_elevated(hwnd):
    """process_elevated() for the program that owns window `hwnd`."""
    return process_elevated(window_pid(hwnd))


def window_exe_path(hwnd):
    """The executable path of the process that owns a window."""
    try:
        return process_image_path(window_pid(hwnd))
    except (OSError, AttributeError, ctypes.ArgumentError):
        return ''


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


MONITOR_DEFAULTTONEAREST = 2
if user32 is not None:
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFOEXW)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user32.ClientToScreen.restype = wintypes.BOOL


def _window_monitor(hwnd):
    """(device name, work-area left, work-area top) of the window's monitor, or None.

    Physical pixels. For a minimized window Windows answers with the monitor
    it will be restored to.
    """
    if user32 is None or not hwnd:
        return None
    try:
        hmon = user32.MonitorFromWindow(int(hwnd), MONITOR_DEFAULTTONEAREST)
        if not hmon:
            return None
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(info)) or not info.szDevice:
            return None
        return str(info.szDevice), int(info.rcWork.left), int(info.rcWork.top)
    except (OSError, ValueError, TypeError, ctypes.ArgumentError):
        return None


def _private_user32():
    """A separate user32 instance: argtypes set here do not affect other callers."""
    return ctypes.WinDLL("user32")


def allow_foreground(pid):
    """Let process `pid` bring its window to the front (we must be in front now)."""
    try:
        user = _private_user32()
        user.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]
        user.AllowSetForegroundWindow.restype = wintypes.BOOL
        return bool(user.AllowSetForegroundWindow(int(pid)))
    except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
        return False


HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0010


def bring_to_front(hwnd):
    """Put the window in front of all other windows and give it the focus.

    Briefly topmost, then not: that raises it above every other window even
    if Windows refuses the focus. The window is neither moved nor resized.
    True when it became the foreground window.
    """
    if not hwnd:
        return False
    try:
        user = _private_user32()
        user.SetWindowPos.argtypes = [
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        user.SetWindowPos.restype = wintypes.BOOL
        user.BringWindowToTop.argtypes = [wintypes.HWND]
        user.SetForegroundWindow.argtypes = [wintypes.HWND]
        user.SetForegroundWindow.restype = wintypes.BOOL
        flags = SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
        user.SetWindowPos(int(hwnd), HWND_TOPMOST, 0, 0, 0, 0, flags)
        user.SetWindowPos(int(hwnd), HWND_NOTOPMOST, 0, 0, 0, 0, flags)
        user.BringWindowToTop(int(hwnd))
        return bool(user.SetForegroundWindow(int(hwnd)))
    except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
        return False


# --- v108.196: capture mode's keys -------------------------------------------------
WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x0001, 0x0002, 0x0004, 0x4000
VK_SNAPSHOT = 0x2C  # Print Screen
WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
LLKHF_INJECTED = 0x10


def register_hotkey(hwnd, ident, modifiers, vk):
    """Take a key (with `modifiers`) for window `hwnd` across Windows: WM_HOTKEY `ident` is posted
    to it when the key is pressed, in any program. True when Windows gave it (False when another
    program, or Windows itself, has it)."""
    try:
        user = _private_user32()
        user.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user.RegisterHotKey.restype = wintypes.BOOL
        return bool(user.RegisterHotKey(int(hwnd), int(ident), int(modifiers) | MOD_NOREPEAT, int(vk)))
    except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
        return False


def unregister_hotkey(hwnd, ident):
    """Give back a key taken by register_hotkey()."""
    try:
        user = _private_user32()
        user.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user.UnregisterHotKey.restype = wintypes.BOOL
        return bool(user.UnregisterHotKey(int(hwnd), int(ident)))
    except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
        return False


class KBDLLHOOKSTRUCT(ctypes.Structure):
    """What a low-level keyboard hook is told about a key."""

    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KeyHook:
    """A keyboard hook that takes one key from every program while it is installed (v108.196).

    For Print Screen when Windows keeps it for itself (Windows 11's "Use the
    Print screen key to open screen capture"), so RegisterHotKey cannot have
    it: the key does not reach Windows or the game; each press posts
    WM_HOTKEY `ident` to window `hwnd`, as a hotkey would. Installed only
    while capture mode is on. The hook does nothing else, so it is quick:
    Windows drops a hook that keeps the keyboard waiting.
    """

    def __init__(self, vk, hwnd, ident):
        """A hook for key `vk`, telling window `hwnd` with WM_HOTKEY `ident`."""
        self.vk, self.hwnd, self.ident = int(vk), int(hwnd), int(ident)
        self.handle = None
        self._down = False
        self._proc = None
        self._user = None

    def install(self):
        """Install the hook (on this thread, which runs the window's messages). True when installed."""
        if self.handle:
            return True
        try:
            user = self._user = _private_user32()
            lresult = ctypes.c_ssize_t
            proc_type = ctypes.WINFUNCTYPE(lresult, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
            self._proc = proc_type(self._hook)  # kept: Windows calls it while installed
            user.SetWindowsHookExW.argtypes = [ctypes.c_int, proc_type, wintypes.HINSTANCE, wintypes.DWORD]
            user.SetWindowsHookExW.restype = ctypes.c_void_p
            user.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
            user.CallNextHookEx.restype = lresult
            user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            user.PostMessageW.restype = wintypes.BOOL
            kernel = ctypes.WinDLL("kernel32")
            kernel.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
            kernel.GetModuleHandleW.restype = wintypes.HMODULE
            self.handle = user.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, kernel.GetModuleHandleW(None), 0)
        except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
            self.handle = None
        return bool(self.handle)

    def remove(self):
        """Remove the hook: the key is Windows' again."""
        handle, self.handle = self.handle, None
        if not handle:
            return
        try:
            user = self._user or _private_user32()
            user.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
            user.UnhookWindowsHookEx.restype = wintypes.BOOL
            user.UnhookWindowsHookEx(handle)
        except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
            pass

    def _hook(self, code, wparam, lparam):
        """Each key in Windows: ours is kept from everyone, and its press is posted."""
        try:
            if code == 0 and lparam:
                info = KBDLLHOOKSTRUCT.from_address(int(lparam))
                if info.vkCode == self.vk and not info.flags & LLKHF_INJECTED:
                    if int(wparam) in (WM_KEYDOWN, WM_SYSKEYDOWN):
                        if not self._down:  # not the key's repeats while held
                            self._down = True
                            self._user.PostMessageW(self.hwnd, WM_HOTKEY, self.ident, 0)
                    else:
                        self._down = False
                    return 1
            return self._user.CallNextHookEx(self.handle, code, wparam, lparam)
        except Exception:  # never let an exception escape into Windows' keyboard
            return 0


def window_monitor_name(hwnd):
    """Device name (such as DISPLAY2) of the monitor Windows says the window is on.

    Qt's own answer can be wrong when monitors use different scale factors,
    so window placement asks Windows.
    """
    found = _window_monitor(hwnd)
    return found[0] if found else ""


def client_offset_on_monitor(hwnd):
    """(device name, dx, dy): the window's client area relative to its monitor's work area.

    Physical pixels, straight from Windows, or None. Unlike Qt's logical
    coordinates this cannot point into the gap Qt leaves between monitors
    that use different scale factors.
    """
    found = _window_monitor(hwnd)
    if found is None:
        return None
    point = wintypes.POINT(0, 0)
    try:
        if not user32.ClientToScreen(int(hwnd), ctypes.byref(point)):
            return None
    except (OSError, ValueError, TypeError, ctypes.ArgumentError):
        return None
    name, left, top = found
    return name, int(point.x) - left, int(point.y) - top


def normalized_path(p):
    """A real, normalized path for comparison (case and separators)."""
    return os.path.normcase(os.path.normpath(os.path.realpath(p or "")))


def list_windows():
    """[(hwnd, title)] for visible top-level windows that have a title."""
    if user32 is None:
        return []
    found = []

    @EnumWindowsProc
    def visit(hwnd, _lparam):
        try:
            if user32.IsWindowVisible(hwnd):
                title = window_title(hwnd)
                if title:
                    found.append((hwnd, title))
        except (OSError, ctypes.ArgumentError):
            pass
        return True

    user32.EnumWindows(visit, 0)
    return found


def visible_windows():
    """[hwnd] for every visible top-level window, titled or not."""
    found = []

    @EnumWindowsProc
    def visit(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(visit, 0)
    return found


def foreground_window():
    """The window in front."""
    try:
        return user32.GetForegroundWindow()
    except (OSError, AttributeError):
        return None


def current_process_id():
    """This process's id."""
    try:
        return kernel32.GetCurrentProcessId()
    except (OSError, AttributeError):
        return 0


def is_own_window(hwnd):
    """True when `hwnd` belongs to this process: the Mapper's own window, a dialog or a menu."""
    if user32 is None or not hwnd:
        return False
    mine = current_process_id()
    return bool(mine) and window_pid(hwnd) == mine


def same_process(hwnd1, hwnd2):
    """True when two windows belong to the same process."""
    if user32 is None or not hwnd1 or not hwnd2:
        return False
    pid1, pid2 = window_pid(hwnd1), window_pid(hwnd2)
    return pid1 == pid2 and pid1 != 0


def format_target_item(hwnd, title):
    """'<title> — <exe> — <fullpath>', at most 65 characters."""
    title_clean = (title or "").strip().replace("\n", " ")
    path = window_exe_path(hwnd) or ""
    exe = os.path.basename(path) if path else "App"
    parts = [p for p in (title_clean, exe, path) if p]
    label = " — ".join(parts) if parts else exe
    max_chars = 65
    return (label[: max_chars - 3] + "...") if len(label) > max_chars else label


def target_menu_labels(entries):
    """The Profile pop-up's names (v108.193): [label] for [(program name, window title)].

    Each window is listed by its program's name ("Call of Duty",
    "Notepad++"); when the list has more than one window of a program, its
    window title follows, so they can be told apart. A window whose program
    has no name: its title.
    """
    names = [" ".join(clean_text(program).split()) for program, _title in entries]
    counts = {}
    for name in names:
        if name:
            counts[name.casefold()] = counts.get(name.casefold(), 0) + 1
    labels = []
    for name, (_program, title) in zip(names, entries):
        title = " ".join(clean_text(title).split())
        if not name:
            labels.append(title or "App")
        elif counts[name.casefold()] > 1 and title and title.casefold() != name.casefold():
            labels.append(f"{name} — {title}")
        else:
            labels.append(name)
    return labels


# --------------------------------------------------------------------------
# Friendly program names from the EXE version resource
# --------------------------------------------------------------------------
def clean_text(s):
    """Text with invisible format characters removed, trimmed."""
    if not s:
        return ""
    return "".join(ch for ch in str(s) if unicodedata.category(ch) != "Cf").strip()


def version_info_strings(exe_path, keys=("FileDescription", "ProductName", "InternalName")):
    """Version-resource strings (product, description) of an executable."""
    out = {k: [] for k in keys}
    try:
        if not exe_path:
            return out
        from ctypes import (
            POINTER,
            byref,
            c_ushort,
            c_wchar_p,
            cast,
            create_string_buffer,
            windll,
            wintypes,
        )

        GetFileVersionInfoSizeW = windll.version.GetFileVersionInfoSizeW
        GetFileVersionInfoW = windll.version.GetFileVersionInfoW
        VerQueryValueW = windll.version.VerQueryValueW
        dummy = wintypes.DWORD(0)
        size = GetFileVersionInfoSizeW(wintypes.LPCWSTR(exe_path), byref(dummy))
        if not size:
            return out
        res = create_string_buffer(size)
        if not GetFileVersionInfoW(wintypes.LPCWSTR(exe_path), 0, size, res):
            return out
        tried = set()
        langs = []
        lptr = wintypes.LPVOID()
        ulen = wintypes.UINT(0)
        if (
            VerQueryValueW(res, wintypes.LPCWSTR(r"\VarFileInfo\Translation"), byref(lptr), byref(ulen))
            and ulen.value >= 4
        ):
            arr = cast(lptr.value, POINTER(c_ushort))
            n = int(ulen.value // 4)
            for i in range(n):
                langs.append((arr[2 * i], arr[2 * i + 1]))
        langs = langs + [(0x0409, cp) for cp in (0x04E4, 0x04B0, 0x0000, 0x04E3)]
        seen = set()
        langs = [x for x in langs if (x not in seen and not seen.add(x))]
        cps_try = (0x04E4, 0x04B0, 0x0000, 0x04E3)
        for lang, _cp in langs:
            for cp2 in cps_try:
                tag = f"{lang:04x}{cp2:04x}"
                if tag in tried:
                    continue
                tried.add(tag)
                for key in keys:
                    block = f"\\StringFileInfo\\{tag}\\{key}"
                    wbuf = c_wchar_p()
                    ulen2 = wintypes.UINT(0)
                    if VerQueryValueW(res, wintypes.LPCWSTR(block), byref(wbuf), byref(ulen2)) and wbuf.value:
                        out[key].append(clean_text(wbuf.value))
        return out
    except Exception:
        return out


# Per-exe overrides if a vendor ships generic descriptions
NAME_OVERRIDES = {
    # Example: prefer ProductName for COD
    # 'sp24-cod.exe': 'Call of Duty®: Black Ops 6',
}


def best_program_name(exe_path):
    """A readable program name from version info or the file name."""
    try:
        base = os.path.basename(exe_path or "").lower()
        if base in NAME_OVERRIDES:
            return NAME_OVERRIDES[base]
        vs = version_info_strings(exe_path, keys=("FileDescription", "ProductName", "InternalName"))
        fds = [s for s in vs.get("FileDescription", []) if s]
        pns = [s for s in vs.get("ProductName", []) if s]
        ins = [s for s in vs.get("InternalName", []) if s]

        def detailed(s):
            s2 = (s or "").lower()
            return (
                (":" in s2)
                or any(ch.isdigit() for ch in s2)
                or any(
                    w in s2
                    for w in ("edition", "ultimate", "deluxe", "black ops", "beta", "alpha", "remastered")
                )
            )

        # Prefer a detailed FileDescription
        for s in fds:
            if detailed(s):
                return s
        # Otherwise, longest among FileDescription and ProductName
        cand = fds + pns
        if cand:
            return max(cand, key=len)
        if ins:
            return ins[0]
        return clean_text(base)
    except Exception:
        return clean_text(os.path.basename(exe_path or ""))


# --------------------------------------------------------------------------
# For screenshots of the game (v108.190)
# --------------------------------------------------------------------------


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class _PATH_SOURCE_INFO(ctypes.Structure):
    _fields_ = [
        ("adapterId", _LUID),
        ("id", ctypes.c_uint32),
        ("modeInfoIdx", ctypes.c_uint32),
        ("statusFlags", ctypes.c_uint32),
    ]


class _RATIONAL(ctypes.Structure):
    _fields_ = [("Numerator", ctypes.c_uint32), ("Denominator", ctypes.c_uint32)]


class _PATH_TARGET_INFO(ctypes.Structure):
    _fields_ = [
        ("adapterId", _LUID),
        ("id", ctypes.c_uint32),
        ("modeInfoIdx", ctypes.c_uint32),
        ("outputTechnology", ctypes.c_uint32),
        ("rotation", ctypes.c_uint32),
        ("scaling", ctypes.c_uint32),
        ("refreshRate", _RATIONAL),
        ("scanLineOrdering", ctypes.c_uint32),
        ("targetAvailable", wintypes.BOOL),
        ("statusFlags", ctypes.c_uint32),
    ]


class _PATH_INFO(ctypes.Structure):
    _fields_ = [
        ("sourceInfo", _PATH_SOURCE_INFO),
        ("targetInfo", _PATH_TARGET_INFO),
        ("flags", ctypes.c_uint32),
    ]


class _DEVICE_INFO_HEADER(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_uint32),
        ("size", ctypes.c_uint32),
        ("adapterId", _LUID),
        ("id", ctypes.c_uint32),
    ]


class _SOURCE_DEVICE_NAME(ctypes.Structure):
    _fields_ = [("header", _DEVICE_INFO_HEADER), ("viewGdiDeviceName", wintypes.WCHAR * 32)]


class _TARGET_DEVICE_NAME(ctypes.Structure):
    _fields_ = [
        ("header", _DEVICE_INFO_HEADER),
        ("flags", ctypes.c_uint32),
        ("outputTechnology", ctypes.c_uint32),
        ("edidManufactureId", ctypes.c_uint16),
        ("edidProductCodeId", ctypes.c_uint16),
        ("connectorInstance", ctypes.c_uint32),
        ("monitorFriendlyDeviceName", wintypes.WCHAR * 64),
        ("monitorDevicePath", wintypes.WCHAR * 128),
    ]


QDC_ONLY_ACTIVE_PATHS = 0x2
DISPLAYCONFIG_MODE_INFO_SIZE = 64
GET_SOURCE_NAME, GET_TARGET_NAME = 1, 2


def monitor_friendly_names():
    """{device name: monitor name}, e.g. {"\\\\.\\DISPLAY2": "ASUS VG32VQR"}, from Windows' display paths.

    The monitor name is the one the monitor reports (EDID), as Windows
    Settings > Display shows it, and as Call of Duty writes in its
    "Monitor" line. {} when Windows does not answer.
    """
    if user32 is None:
        return {}
    try:
        user = _private_user32()
        paths_n, modes_n = ctypes.c_uint32(0), ctypes.c_uint32(0)
        if user.GetDisplayConfigBufferSizes(
            QDC_ONLY_ACTIVE_PATHS, ctypes.byref(paths_n), ctypes.byref(modes_n)
        ):
            return {}
        if not paths_n.value or paths_n.value > 64 or modes_n.value > 256:
            return {}
        paths = (_PATH_INFO * paths_n.value)()
        modes = (ctypes.c_byte * (DISPLAYCONFIG_MODE_INFO_SIZE * max(1, modes_n.value)))()
        if user.QueryDisplayConfig(
            QDC_ONLY_ACTIVE_PATHS, ctypes.byref(paths_n), paths, ctypes.byref(modes_n), modes, None
        ):
            return {}
        names = {}
        for path in paths[: paths_n.value]:
            source = _SOURCE_DEVICE_NAME()
            source.header.type, source.header.size = GET_SOURCE_NAME, ctypes.sizeof(source)
            source.header.adapterId, source.header.id = path.sourceInfo.adapterId, path.sourceInfo.id
            target = _TARGET_DEVICE_NAME()
            target.header.type, target.header.size = GET_TARGET_NAME, ctypes.sizeof(target)
            target.header.adapterId, target.header.id = path.targetInfo.adapterId, path.targetInfo.id
            if user.DisplayConfigGetDeviceInfo(ctypes.byref(source)) or user.DisplayConfigGetDeviceInfo(
                ctypes.byref(target)
            ):
                continue
            device, friendly = str(source.viewGdiDeviceName), clean_text(target.monitorFriendlyDeviceName)
            if device and friendly:
                names.setdefault(device, friendly)
        return names
    except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
        return {}


def _all_windows():
    """[hwnd] for every top-level window, shown or not."""
    if user32 is None:
        return []
    found = []

    @EnumWindowsProc
    def visit(hwnd, _lparam):
        found.append(hwnd)
        return True

    try:
        user32.EnumWindows(visit, 0)
    except (OSError, ctypes.ArgumentError):
        return []
    return found


def _same_program(path, exe):
    """True when process image `path` is the program `exe` (its full path, else its file name)."""
    if not path or not exe:
        return False
    if os.path.normcase(os.path.normpath(path)) == os.path.normcase(os.path.normpath(exe)):
        return True
    import ntpath

    return ntpath.basename(path).lower() == ntpath.basename(exe).lower()


def _process_ids():
    """The ids of all running processes, or None when Windows does not list them."""
    if kernel32 is None:
        return None
    try:
        size = 4096
        while size <= 1 << 20:
            pids = (wintypes.DWORD * size)()
            needed = wintypes.DWORD(0)
            if not kernel32.K32EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(needed)):
                return None
            count = needed.value // ctypes.sizeof(wintypes.DWORD)
            if count < size:
                return [int(p) for p in pids[:count] if p]
            size *= 2
    except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
        return None
    return None


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


TH32CS_SNAPPROCESS = 0x2


def _process_names():
    """The file names of all running processes, or None when Windows does not list them.

    A Toolhelp snapshot: no process is opened, so a game whose anti-cheat
    refuses to be opened is listed too.
    """
    try:
        kernel = ctypes.WinDLL("kernel32")
        kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
        kernel.Process32FirstW.restype = wintypes.BOOL
        kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
        kernel.Process32NextW.restype = wintypes.BOOL
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        snapshot = kernel.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snapshot or snapshot == ctypes.c_void_p(-1).value:
            return None
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            names = []
            found = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
            while found:
                names.append(str(entry.szExeFile))
                found = kernel.Process32NextW(snapshot, ctypes.byref(entry))
            return names or None
        finally:
            kernel.CloseHandle(snapshot)
    except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
        return None


def program_running(exe):
    """True while a process of the program `exe` runs (it may have no window left while it exits).

    Goes by the program's file name (cod.exe): a Toolhelp snapshot of the
    processes, else the processes Windows lists (opened one by one), else
    the windows (any, shown or not) whose process is that program.
    """
    if not exe:
        return False
    import ntpath

    names = _process_names()
    if names:
        wanted = ntpath.basename(exe).lower()
        return any(name.lower() == wanted for name in names)
    pids = _process_ids()
    if pids:
        return any(_same_program(process_image_path(pid), exe) for pid in pids)
    return any(_same_program(window_exe_path(h), exe) for h in _all_windows())


def program_windows(exe):
    """[hwnd] of the shown windows of the program `exe`, the largest first."""
    if not exe:
        return []
    found = [h for h in visible_windows() if _same_program(window_exe_path(h), exe)]
    try:
        user = _private_user32()
        user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user.GetWindowRect.restype = wintypes.BOOL
    except (AttributeError, OSError):
        return found

    def area(hwnd):
        rect = wintypes.RECT()
        try:
            if user.GetWindowRect(hwnd, ctypes.byref(rect)):
                return max(0, rect.right - rect.left) * max(0, rect.bottom - rect.top)
        except (OSError, ctypes.ArgumentError, AttributeError, TypeError):
            pass
        return 0

    return sorted(found, key=area, reverse=True)


def window_exists(hwnd):
    """True while `hwnd` is still a window."""
    if not hwnd or user32 is None:
        return False
    try:
        user = _private_user32()
        user.IsWindow.argtypes = [wintypes.HWND]
        user.IsWindow.restype = wintypes.BOOL
        return bool(user.IsWindow(int(hwnd)))
    except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
        return False


QUNS_RUNNING_D3D_FULL_SCREEN = 3


def exclusive_fullscreen_now():
    """True when Windows reports a program running in exclusive (Direct3D) fullscreen."""
    try:
        state = ctypes.c_int(0)
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
            return False
        return state.value == QUNS_RUNNING_D3D_FULL_SCREEN
    except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
        return False


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


FOLDERID_Documents = (0xFDD39AD0, 0x238F, 0x46AF, (0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))


def documents_folder():
    """The user's Documents folder as Windows has it (moved to OneDrive, or elsewhere), or ""."""
    try:
        guid = _GUID(
            FOLDERID_Documents[0],
            FOLDERID_Documents[1],
            FOLDERID_Documents[2],
            (ctypes.c_ubyte * 8)(*FOLDERID_Documents[3]),
        )
        shell = ctypes.WinDLL("shell32")
        shell.SHGetKnownFolderPath.argtypes = [
            ctypes.POINTER(_GUID),
            wintypes.DWORD,
            wintypes.HANDLE,
            ctypes.POINTER(ctypes.c_wchar_p),
        ]
        found = ctypes.c_wchar_p()
        if shell.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(found)) != 0:
            return ""
        try:
            return str(found.value or "")
        finally:
            try:
                ctypes.windll.ole32.CoTaskMemFree(found)
            except (AttributeError, OSError, ctypes.ArgumentError):
                pass
    except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
        return ""
