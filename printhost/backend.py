"""Printer communication backends.

The UI never talks to a serial port directly. Instead it talks to a
:class:`PrinterBackend`, which is a ``GObject.Object`` that emits signals on
the GTK main thread. Three concrete backends are provided:

* :class:`SimulatedBackend` - a virtual printer with a small thermal model.
  Needs nothing but PyGObject, so the app runs and the graph animates with no
  hardware attached.
* :class:`SerialBackend` - drives a real printer using ONLY ``pyserial``
  (``pip install pyserial``). pyserial is small, pure Python and installs in
  seconds, with no compiler and no wxPython. This is the default for hardware
  and is all the manual-control features need.
* :class:`PrintcoreBackend` - an OPTIONAL wrapper around Printrun's
  ``printcore`` library, useful later for robust streaming of a full G-code
  file. Note that ``pip install Printrun`` also pulls in wxPython, so this is
  not installed or used unless you choose it.

Both emit the same four signals, so widgets are written once and work against
either backend:

    connected      ()              - link is open
    disconnected   ()              - link is closed
    status         (object)        - dict snapshot of the printer state
    line           (object)        - a (direction, text) tuple for the console
                                     direction is one of sent/recv/error/info
"""

import re
import time
import random
import threading

from gi.repository import GLib, GObject


# Marlin-style temperature report, e.g. "ok T:210.00 /210.00 B:60.00 /60.00 @:0"
# The (?:T\d*|B) group matches T, T0, T1 ... and B, but NOT the @ / B@ power
# fields, so we never mistake those for a temperature.
TEMP_RE = re.compile(
    r"(?P<tool>T\d*|B):\s*(?P<actual>-?\d+(?:\.\d+)?)\s*/\s*(?P<target>-?\d+(?:\.\d+)?)"
)


def list_serial_ports():
    """Return a list of available serial port device paths.

    Uses pyserial if present; returns an empty list otherwise (in which case
    the user can still run against the simulator).
    """
    try:
        from serial.tools import list_ports
        return [p.device for p in list_ports.comports()]
    except Exception:
        return []


class PrinterBackend(GObject.Object):
    """Abstract base class for printer backends.

    Note: GObject reserves the method names ``connect``, ``disconnect`` and
    ``emit`` for signal handling, so the printer API uses ``connect_printer``,
    ``disconnect_printer`` and ``send`` instead.
    """

    __gsignals__ = {
        "connected": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "disconnected": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "status": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
        "line": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
    }

    def __init__(self):
        super().__init__()
        self.connected = False
        # When False, routine temperature reports are kept out of the console
        # so the 2-second poll does not bury everything else.
        self.log_temps = False
        self.state = {
            "hotend": (0.0, 0.0),   # (actual, target)
            "bed": (0.0, 0.0),      # (actual, target)
            "fan": 0.0,             # percent 0-100
            "position": {"X": 0.0, "Y": 0.0, "Z": 0.0, "E": 0.0},
            "online": False,
        }

    # ---- helpers that marshal emissions onto the GTK main thread ----------
    def _emit_main(self, name, *args):
        def cb():
            self.emit(name, *args)
            return GLib.SOURCE_REMOVE
        GLib.idle_add(cb)

    def _post_status(self):
        self._emit_main("status", dict(self.state))

    def _post_line(self, direction, text):
        self._emit_main("line", (direction, text))

    # ---- shared parsing --------------------------------------------------
    def _parse_temps(self, line):
        """Update state from a temperature report line. Returns True if the
        line actually was a temperature report."""
        found = False
        for m in TEMP_RE.finditer(line):
            found = True
            key = m.group("tool")
            actual = float(m.group("actual"))
            target = float(m.group("target"))
            if key in ("T", "T0"):
                self.state["hotend"] = (actual, target)
            elif key == "B":
                self.state["bed"] = (actual, target)
        return found

    def _note_sent(self, command):
        """Track fan speed from outgoing commands so the readout stays live."""
        cmd = command.strip().upper()
        m = re.match(r"M106(?:\s+S(\d+))?", cmd)
        if m:
            val = int(m.group(1)) if m.group(1) else 255
            self.state["fan"] = round(val / 255 * 100, 1)
            self._post_status()
        elif cmd.startswith("M107"):
            self.state["fan"] = 0.0
            self._post_status()

    # ---- API to override -------------------------------------------------
    def connect_printer(self, **kwargs):
        raise NotImplementedError

    def disconnect_printer(self):
        raise NotImplementedError

    def send(self, command, echo=True):
        raise NotImplementedError


class SimulatedBackend(PrinterBackend):
    """A virtual printer. Runs a background thread with a simple first-order
    thermal model and understands enough G-code to feel real."""

    AMBIENT = 22.0

    def __init__(self):
        super().__init__()
        self._thread = None
        self._running = False
        self._lock = threading.Lock()
        self._hotend_target = 0.0
        self._bed_target = 0.0
        self._hotend_actual = self.AMBIENT
        self._bed_actual = self.AMBIENT
        self._pos = {"X": 0.0, "Y": 0.0, "Z": 0.0, "E": 0.0}
        self._absolute = True

    def connect_printer(self, **kwargs):
        if self._running:
            return
        self._running = True
        self.connected = True
        self.state["online"] = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._post_line("info", "Connected to the built-in simulator.")
        self._emit_main("connected")
        self._post_status()

    def disconnect_printer(self):
        self._running = False
        self._thread = None
        self.connected = False
        self.state["online"] = False
        self._post_line("info", "Disconnected from the simulator.")
        self._emit_main("disconnected")

    def _run(self):
        while self._running:
            with self._lock:
                self._hotend_actual = self._step_temp(self._hotend_actual, self._hotend_target)
                self._bed_actual = self._step_temp(self._bed_actual, self._bed_target)
                self.state["hotend"] = (round(self._hotend_actual, 1), round(self._hotend_target, 1))
                self.state["bed"] = (round(self._bed_actual, 1), round(self._bed_target, 1))
                self.state["position"] = dict(self._pos)
            self._post_status()
            time.sleep(0.2)

    def _step_temp(self, actual, target):
        goal = target if target > 0 else self.AMBIENT
        rate = 0.06 if goal >= actual else 0.03   # heats faster than it cools
        actual += (goal - actual) * rate
        actual += random.uniform(-0.15, 0.15)     # a little sensor noise
        return actual

    def send(self, command, echo=True):
        cmd = command.strip()
        if not cmd:
            return
        if echo:
            self._post_line("sent", cmd)
        self._note_sent(cmd)
        self._handle(cmd)

    def _handle(self, cmd):
        up = cmd.upper()

        m = re.match(r"M10[49]\s+S(-?\d+(?:\.\d+)?)", up)
        if m:
            with self._lock:
                self._hotend_target = float(m.group(1))
            self._post_status()

        m = re.match(r"M1[49]0\s+S(-?\d+(?:\.\d+)?)", up)
        if m:
            with self._lock:
                self._bed_target = float(m.group(1))
            self._post_status()

        if up.startswith("G90"):
            self._absolute = True
        elif up.startswith("G91"):
            self._absolute = False
        elif up.startswith("G28"):
            with self._lock:
                axes = re.findall(r"[XYZ]", up[3:]) or ["X", "Y", "Z"]
                for a in axes:
                    self._pos[a] = 0.0
            self._post_status()
        elif up.startswith(("G0", "G1")):
            with self._lock:
                for a in ("X", "Y", "Z", "E"):
                    mm = re.search(a + r"(-?\d+(?:\.\d+)?)", up)
                    if mm:
                        v = float(mm.group(1))
                        self._pos[a] = v if self._absolute else self._pos[a] + v
            self._post_status()
        elif up.startswith("M114"):
            p = self._pos
            self._post_line(
                "recv",
                f"X:{p['X']:.2f} Y:{p['Y']:.2f} Z:{p['Z']:.2f} E:{p['E']:.2f} Count A:0 B:0 C:0",
            )
        elif up.startswith("M105"):
            h, b = self.state["hotend"], self.state["bed"]
            if self.log_temps:
                self._post_line(
                    "recv",
                    f"ok T:{h[0]:.2f} /{h[1]:.2f} B:{b[0]:.2f} /{b[1]:.2f} @:0 B@:0",
                )
            return  # M105 carries its own ok; do not post a second one
        elif up.startswith("M115"):
            self._post_line(
                "recv",
                "FIRMWARE_NAME:PrintHost Simulator 1.0 PROTOCOL_VERSION:1.0 "
                "MACHINE_TYPE:Virtual EXTRUDER_COUNT:1",
            )

        self._post_line("recv", "ok")


class SerialBackend(PrinterBackend):
    """Drives a real printer over a serial port using only ``pyserial``.

    This is the default backend for hardware. pyserial is a small, pure-Python
    package that installs in seconds with no compiler and no wxPython. It sends
    commands immediately (send-now semantics), which is everything the manual
    controls, console and shortcuts need. For reliable streaming of a full
    G-code file you may later prefer :class:`PrintcoreBackend`.
    """

    def __init__(self):
        super().__init__()
        self._serial = None
        self._reader = None
        self._running = False
        self._write_lock = threading.Lock()
        self._online_seen = False

    @staticmethod
    def is_available():
        try:
            import serial  # noqa: F401
            return True
        except Exception:
            return False

    def connect_printer(self, port=None, baud=115200, **kwargs):
        try:
            import serial
        except Exception as exc:
            self._post_line("error", f"pyserial is not available: {exc}")
            self._post_line("info", "Install it with:  pip install pyserial")
            self._emit_main("disconnected")
            return

        if not port:
            self._post_line("error", "No serial port selected.")
            self._emit_main("disconnected")
            return

        try:
            self._serial = serial.Serial(port, int(baud), timeout=0.25)
        except Exception as exc:
            self._post_line("error", f"Could not open {port}: {exc}")
            self._serial = None
            self._emit_main("disconnected")
            return

        self.connected = True
        self._online_seen = False
        self._running = True
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()
        self._post_line("info", f"Opened {port} at {baud} baud. Waiting for the printer...")
        self._emit_main("connected")

    def disconnect_printer(self):
        self._running = False
        reader = self._reader
        self._reader = None
        # The reader uses a 0.25s timeout, so it returns and exits promptly;
        # join before closing the port so we never close while a read blocks.
        if reader is not None and reader.is_alive():
            reader.join(timeout=1.0)
        if self._serial is not None:
            try:
                self._serial.close()
            except Exception:
                pass
            self._serial = None
        self.connected = False
        self.state["online"] = False
        self._post_line("info", "Disconnected.")
        self._emit_main("disconnected")

    def send(self, command, echo=True):
        cmd = command.strip()
        if not cmd:
            return
        if self._serial is None:
            self._post_line("error", "Not connected.")
            return
        if echo:
            self._post_line("sent", cmd)
        self._note_sent(cmd)
        try:
            with self._write_lock:
                self._serial.write((cmd + "\n").encode("ascii", "replace"))
                self._serial.flush()
        except Exception as exc:
            self._post_line("error", f"Send failed: {exc}")

    def _read_loop(self):
        ser = self._serial
        while self._running:
            try:
                raw = ser.readline()
            except Exception as exc:
                if self._running:
                    self._post_line("error", f"Serial read error: {exc}")
                break
            if not raw:
                continue  # read timed out; loop and re-check the running flag
            text = raw.decode("utf-8", "replace").strip()
            if text:
                self._handle_line(text)

    def _handle_line(self, text):
        # The first line of any kind means the printer is talking to us.
        if not self._online_seen:
            self._online_seen = True
            self.state["online"] = True
            self._post_status()
            self._post_line("info", "Printer is online.")

        if self._parse_temps(text):
            self._post_status()
            if self.log_temps:
                self._post_line("recv", text)
            return

        lowered = text.lower()
        if lowered.startswith("error") or "fatal" in lowered:
            self._post_line("error", text)
        else:
            self._post_line("recv", text)


class PrintcoreBackend(PrinterBackend):
    """Optional: drives hardware through Printrun's ``printcore`` library.

    Useful later for robust streaming of a full G-code file. ``printcore`` is
    imported lazily, so this class costs nothing unless it is actually used -
    but note that ``pip install Printrun`` also installs wxPython.
    """

    def __init__(self):
        super().__init__()
        self._core = None

    @staticmethod
    def is_available():
        try:
            import printrun.printcore  # noqa: F401
            return True
        except Exception:
            return False

    def connect_printer(self, port=None, baud=115200, **kwargs):
        try:
            from printrun.printcore import printcore
        except Exception as exc:
            self._post_line("error", f"printcore is not available: {exc}")
            self._post_line("info", "Install hardware support with:  pip install Printrun")
            self._emit_main("disconnected")
            return

        if not port:
            self._post_line("error", "No serial port selected.")
            self._emit_main("disconnected")
            return

        self._core = printcore()
        self._core.recvcb = self._on_recv
        self._core.errorcb = self._on_error
        self._core.onlinecb = self._on_online
        # Not present in every printcore version; harmless to set regardless.
        self._core.disconnectcb = self._on_disconnect

        try:
            self._core.connect(port, int(baud))
        except Exception as exc:
            self._post_line("error", f"Could not open {port}: {exc}")
            self._core = None
            self._emit_main("disconnected")
            return

        self.connected = True
        self._post_line("info", f"Opening {port} at {baud} baud, waiting for the printer...")
        self._emit_main("connected")

    def disconnect_printer(self):
        if self._core is not None:
            try:
                self._core.disconnect()
            except Exception:
                pass
            self._core = None
        self.connected = False
        self.state["online"] = False
        self._post_line("info", "Disconnected.")
        self._emit_main("disconnected")

    def send(self, command, echo=True):
        cmd = command.strip()
        if not cmd:
            return
        if self._core is None:
            self._post_line("error", "Not connected.")
            return
        if echo:
            self._post_line("sent", cmd)
        self._note_sent(cmd)
        try:
            self._core.send_now(cmd)
        except Exception as exc:
            self._post_line("error", f"Send failed: {exc}")

    # ---- printcore callbacks (these fire on printcore's own thread) -------
    def _on_recv(self, line):
        text = (line or "").strip()
        if not text:
            return
        if self._parse_temps(text):
            self._post_status()
            if self.log_temps:
                self._post_line("recv", text)
        else:
            self._post_line("recv", text)

    def _on_error(self, error):
        self._post_line("error", str(error).strip())

    def _on_online(self):
        self.state["online"] = True
        self._post_status()
        self._post_line("info", "Printer is online.")

    def _on_disconnect(self, *args):
        self.state["online"] = False
        self._post_status()
