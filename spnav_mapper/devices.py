"""3Dconnexion six-axis HID devices: finding, reading and decoding reports, and the LED.

The SpaceNavigator and the older Logitech-made models, the SpaceMouse Compact
and the SpaceMouse Wireless (cable, its receiver, the Universal Receiver).
"""

import struct
import time

try:
    import hid
except Exception:
    hid = None

try:
    import pywinusb.hid as hidwin

    _PWIN_OK = True
    _PWIN_ERR = None
except Exception as e:
    hidwin = None
    _PWIN_OK = False
    _PWIN_ERR = e

VENDOR_ID = 0x046D  # Logitech: the older 3Dconnexion models
VENDOR_3DCONNEXION = 0x256F  # 3Dconnexion's own: the SpaceMouse models
PRODUCT_ID = 0xC626  # Original SpaceNavigator; retained for compatibility.

# How a model sends its six axes:
SPLIT = "split"  # report 1 = X, Y, Z; report 2 = the three rotations (SpaceNavigator)
SIX_IN_ONE = "six in one"  # report 1 = all six axes, 12 bytes (SpaceMouse Wireless)

# (vendor, product): (name, layout). Device selection is automatic; with
# several supported devices connected, the first in this order is used, so
# the SpaceNavigator stays the first preference as before. The SpaceMouse
# entries come from 3Dconnexion's published USB ids and the report layouts
# that PySpaceMouse uses for them; only the SpaceNavigator has been tried
# with real hardware.
SUPPORTED_DEVICES = {
    (VENDOR_ID, 0xC626): ("SpaceNavigator", SPLIT),
    (VENDOR_ID, 0xC628): ("SpaceNavigator for Notebooks", SPLIT),
    (VENDOR_ID, 0xC623): ("SpaceTraveler", SPLIT),
    (VENDOR_ID, 0xC625): ("SpacePilot", SPLIT),
    (VENDOR_ID, 0xC627): ("SpaceExplorer", SPLIT),
    (VENDOR_ID, 0xC629): ("SpacePilot Pro", SPLIT),
    (VENDOR_3DCONNEXION, 0xC635): ("SpaceMouse Compact", SPLIT),
    (VENDOR_3DCONNEXION, 0xC62E): ("SpaceMouse Wireless (cable)", SIX_IN_ONE),
    (VENDOR_3DCONNEXION, 0xC62F): ("SpaceMouse Wireless (receiver)", SIX_IN_ONE),
    (VENDOR_3DCONNEXION, 0xC63A): ("SpaceMouse Wireless", SIX_IN_ONE),
    (VENDOR_3DCONNEXION, 0xC652): ("SpaceMouse Wireless (Universal Receiver)", SIX_IN_ONE),
}
PREFERRED_DEVICE_ORDER = tuple(SUPPORTED_DEVICES)
# Product id: name, for the models above (kept for older callers).
SUPPORTED_PRODUCT_NAMES = {pid: name for (_vid, pid), (name, _layout) in SUPPORTED_DEVICES.items()}


def device_key(info):
    """The (vendor, product) pair of a hidapi device entry, or None when it is not supported."""
    try:
        key = (int(info.get("vendor_id") or 0), int(info.get("product_id") or 0))
    except (TypeError, ValueError, AttributeError):
        return None
    return key if key in SUPPORTED_DEVICES else None


def device_text(key):
    """'SpaceMouse Compact (256F:C635, axes split over two reports)' for the log."""
    name, layout = SUPPORTED_DEVICES[key]
    how = "all six axes in one report" if layout == SIX_IN_ONE else "axes split over two reports"
    return f"{name} ({key[0]:04X}:{key[1]:04X}, {how})"


def _spnav_interface_priority(info):
    """Prefer the USB multi-axis controller HID interface over button/LCD interfaces.

    hidapi exposes `usage_page`/`usage` on Windows. Many older devices have
    only one interface and some backends leave these fields unset.
    """
    try:
        page = int(info.get("usage_page") or 0)
        usage = int(info.get("usage") or 0)
        if page == 0x01 and usage == 0x08:  # Generic Desktop / Multi-axis Controller
            return 0
        if page == 0x01:
            return 1
        if page == 0:
            return 2
        return 3
    except (TypeError, ValueError, AttributeError):
        return 3


# --- SpaceNavigator parse helpers ---
def _sat(v: float) -> float:
    """Clamp a normalized axis value to the range -1.0 to +1.0."""
    if v > 1.0:
        return 1.0
    if v < -1.0:
        return -1.0
    return v


def _parse_sn_report(report, layout=SPLIT):
    """Decode a HID report into translation, rotation, motion (all six) or button data."""
    if not report or len(report) < 2:
        return None
    rid = report[0]
    if rid == 1 and layout == SIX_IN_ONE and len(report) >= 13:
        return ("motion", struct.unpack("<6h", bytes(report[1:13])))
    if rid == 1 and len(report) >= 7:
        x = struct.unpack("<h", bytes(report[1:3]))[0]
        y = struct.unpack("<h", bytes(report[3:5]))[0]
        z = struct.unpack("<h", bytes(report[5:7]))[0]
        return ("translation", (x, y, z))
    if rid == 2 and len(report) >= 7:
        p = struct.unpack("<h", bytes(report[1:3]))[0]
        r = struct.unpack("<h", bytes(report[3:5]))[0]
        yaw = struct.unpack("<h", bytes(report[5:7]))[0]
        return ("rotation", (p, r, yaw))
    if rid == 3 and len(report) >= 2:
        # Button reports are 16 bits (Navigator/Explorer/Traveler, Compact,
        # Wireless), 24 bits (SpacePilot), or 32 bits (SpacePilot Pro).
        # Preserve the whole mask; the UI maps button #1/#2 (bits 0 and 1).
        return ("buttons", int.from_bytes(bytes(report[1:5]), "little"))
    return None


def supported_candidates(infos):
    """The supported entries of hid.enumerate(), in the order to try them.

    First by model (PREFERRED_DEVICE_ORDER), then the multi-axis controller
    interface before the others (a receiver also lists its mouse's), then
    by interface number.
    """
    found = [i for i in infos if device_key(i) is not None and i.get("path")]

    def interface(i):
        text = str(i.get("interface_number") or "0")
        return int(text) if text.lstrip("-").isdigit() else 0

    found.sort(
        key=lambda i: (
            PREFERRED_DEVICE_ORDER.index(device_key(i)),
            _spnav_interface_priority(i),
            interface(i),
        )
    )
    return found


# How often tick() checks that the opened device is still plugged in, in seconds.
PRESENCE_CHECK_S = 1.0


# --- Logitech / 3Dconnexion legacy six-axis HID devices ---
class SpaceNavigator:
    """Read any of the listed 3Dconnexion 6-DOF models using the HID protocol.

    The older models and the SpaceMouse Compact send X, Y, Z in report 1 and
    the rotations in report 2; the SpaceMouse Wireless sends all six in
    report 1. Button reports vary in width, but this app binds the first two
    bits. No drivers, kernel modifications, or INF edits are made by this
    program.
    """

    def __init__(self):
        """Start with six zero axes, no buttons pressed and no device open."""
        self.dev = None
        self.axes = [0.0] * 6
        self.buttons = 0
        self._requested_led = False
        self.led_supported = True
        self._device_path = None
        self.vendor_id = None
        self.product_id = None
        self.device_name = None
        self.layout = SPLIT
        self._pwin_dev = None
        self._disconnected = False
        self._next_presence_check = 0.0
        self._next_reopen_ts = 0.0

    def _forget_device(self):
        """No device: path, ids, name and layout cleared."""
        self.dev = None
        self._device_path = None
        self.vendor_id = None
        self.product_id = None
        self.device_name = None
        self.layout = SPLIT

    def device_text(self):
        """The opened device for the log, or '' when none is open."""
        if self.vendor_id is None or self.product_id is None:
            return ""
        return device_text((self.vendor_id, self.product_id))

    def open(self):
        """Find and open the first supported 3Dconnexion HID device."""
        if hid is None:
            self.dev = None
            self._disconnected = True
            return False
        try:
            # Some products expose several HID interfaces (including LCD or
            # media buttons, or a receiver's mouse). Prefer the multi-axis
            # controller interface.
            for info in supported_candidates(hid.enumerate()):
                path = info["path"]
                try:
                    if hasattr(hid, "Device"):
                        d = hid.Device(path=path)
                    else:
                        d = hid.device()
                        d.open_path(path)
                    try:
                        d.nonblocking = True
                    except Exception:
                        try:
                            d.set_nonblocking(1)
                        except Exception:
                            pass
                except Exception:
                    # An LCD-only/locked interface may be inaccessible. Try
                    # the next interface or next supported model.
                    continue
                key = device_key(info)
                self.dev = d
                self._device_path = path
                self.vendor_id, self.product_id = key
                self.device_name, self.layout = SUPPORTED_DEVICES[key]
                self._disconnected = False
                self.led_supported = key == (VENDOR_ID, PRODUCT_ID)
                if self.led_supported:
                    self.set_led(self._requested_led)
                return True
            self._forget_device()
            self._disconnected = True
            return False
        except Exception:
            self._forget_device()
            self._disconnected = True
            return False

    def close(self):
        """Close the HID handle and the LED fallback device."""
        try:
            if self.dev:
                try:
                    self.dev.close()
                except Exception:
                    pass
        finally:
            self._forget_device()
            # Unplugging a device must release any held axis/button inputs.
            self.axes = [0.0] * 6
            self.buttons = 0
        if self._pwin_dev:
            try:
                self._pwin_dev.close()
            except Exception:
                pass
            self._pwin_dev = None

    def _device_still_present(self):
        """True while the opened HID path is still enumerated."""
        if hid is None or not self._device_path or self.product_id is None:
            return False
        try:
            for i in hid.enumerate(self.vendor_id or VENDOR_ID, self.product_id):
                if i.get("path") == self._device_path:
                    return True
        except Exception:
            pass
        return False

    def tick(self):
        """Detect a disconnect (checked once a second) and try to reconnect at a timed interval.

        Called every GUI tick; listing the HID devices is slow, so the device's
        presence is checked at most every PRESENCE_CHECK_S seconds. A read
        error closes the device at once anyway.
        """
        now = time.perf_counter()
        if self.dev and now >= self._next_presence_check:
            self._next_presence_check = now + PRESENCE_CHECK_S
            if not self._device_still_present():
                self.close()
                self._disconnected = True
                self._next_reopen_ts = now
        if (self._disconnected or not self.dev) and now >= self._next_reopen_ts:
            if self.open():
                self._disconnected = False
            else:
                self._next_reopen_ts = now + 1.0

    def read(self):
        """Read pending HID reports into the six axes and two button bits."""
        if not self.dev:
            return
        try:
            for _ in range(5):
                data = self.dev.read(64)
                if not data:
                    break
                parsed = _parse_sn_report(data, self.layout)
                if not parsed:
                    continue
                kind, val = parsed
                if kind == "motion":
                    self.axes[:] = [_sat(float(v) / 350.0) for v in val]
                elif kind == "translation":
                    x, y, z = val
                    self.axes[0] = _sat(float(x) / 350.0)
                    self.axes[1] = _sat(float(y) / 350.0)
                    self.axes[2] = _sat(float(z) / 350.0)
                elif kind == "rotation":
                    p, r, yaw = val
                    self.axes[3] = _sat(float(p) / 350.0)
                    self.axes[4] = _sat(float(r) / 350.0)
                    self.axes[5] = _sat(float(yaw) / 350.0)
                elif kind == "buttons":
                    self.buttons = val
        except OSError:
            self.close()
            self._disconnected = True
            self._next_reopen_ts = time.perf_counter() + 0.25
        except Exception:
            self.close()
            self._disconnected = True
            self._next_reopen_ts = time.perf_counter() + 0.5

    def _is_original_navigator(self):
        """True when the opened device is the original SpaceNavigator (046D:C626)."""
        return (self.vendor_id, self.product_id) == (VENDOR_ID, PRODUCT_ID)

    def _ensure_pwin_device(self):
        """Open the pywinusb device used for the LED fallback."""
        if not self._is_original_navigator():
            return False, "LED control is limited to the original SpaceNavigator"
        if not _PWIN_OK:
            return False, f"pywinusb not available: {_PWIN_ERR!r}"
        try:
            dev = None
            for d in hidwin.find_all_hid_devices():
                if d.vendor_id == VENDOR_ID and d.product_id == self.product_id:
                    dev = d
                    break
            if dev is None:
                return False, "pywinusb: device not found"
            dev.open()
            self._pwin_dev = dev
            return True, "pywinusb: device opened"
        except Exception as e:
            self._pwin_dev = None
            return False, f"pywinusb open exception: {e}"

    def _set_led_pywinusb(self, on: bool):
        """Switch the device LED through pywinusb."""
        ok, info = self._ensure_pwin_device()
        if not ok:
            return False, info
        try:
            LED_USAGE = hidwin.get_full_usage_id(0x08, 0x4B)
            reports = self._pwin_dev.find_output_reports()
            for rpt in reports:
                try:
                    if LED_USAGE in rpt:
                        rpt[LED_USAGE] = bool(on)
                        rpt.send()
                        return True, "pywinusb: sent"
                except Exception:
                    pass
            for rpt in reports:
                wrote = False
                try:
                    for item in rpt:
                        try:
                            if hidwin.get_usage_page(item) == 0x08:
                                rpt[item] = bool(on)
                                wrote = True
                        except Exception:
                            pass
                    if wrote:
                        rpt.send()
                        return True, "pywinusb: page fallback"
                except Exception:
                    pass
            return False, "pywinusb: no LED usage"
        except Exception as e:
            return False, f"pywinusb exception: {e}"
        finally:
            try:
                if self._pwin_dev:
                    self._pwin_dev.close()
            except Exception:
                pass
            self._pwin_dev = None

    def _set_led_hidapi(self, on: bool):
        """Switch the device LED through hidapi."""
        if not self.dev or not self._is_original_navigator():
            return False, "hidapi: LED control not supported on this device"
        val = 0x01 if on else 0x00
        candidate_report_ids = [0x06, 0x07, 0x08, 0x05]
        payload_lengths = [2, 8, 16, 32, 64]
        for rid in candidate_report_ids:
            for ln in payload_lengths:
                try:
                    buf = [0x00] * ln
                    buf[0] = rid
                    buf[1] = val
                    sent = self.dev.send_feature_report(buf)
                    if sent and sent > 0:
                        return True, f"feature {hex(rid)} len={ln}"
                except Exception:
                    pass
        for rid in candidate_report_ids:
            for ln in payload_lengths:
                try:
                    buf = [0x00] * ln
                    buf[0] = rid
                    buf[1] = val
                    written = self.dev.write(bytes(buf))
                    if written == ln:
                        return True, f"output {hex(rid)} len={ln}"
                except Exception:
                    pass
        return False, "hidapi: no variant accepted"

    def set_led(self, on: bool, status_callback=None):
        """Switch the device LED with the first backend that works."""
        self._requested_led = bool(on)
        if not self.dev:
            if status_callback:
                status_callback("No supported 3Dconnexion device connected")
            return False
        # Do not send speculative feature/output reports to hardware with
        # screens, many buttons, or different LED control protocols.
        if not self._is_original_navigator():
            self.led_supported = False
            if status_callback:
                status_callback("LED control is unavailable for this device")
            return False
        if _PWIN_OK:
            ok, _ = self._set_led_pywinusb(on)
            if ok:
                self.led_supported = True
                return True
        ok2, _ = self._set_led_hidapi(on)
        if ok2:
            self.led_supported = True
            return True
        self.led_supported = False
        if status_callback:
            status_callback("Device LED not controllable")
        return False
