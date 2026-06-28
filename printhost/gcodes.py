"""The catalog behind the G-code shortcut palette.

Each :class:`GCommand` has a human name, a code template, a category and a
plain-language description. Commands that need a value carry one or more
:class:`GParam` entries; the code template uses ``str.format`` placeholders
(e.g. ``"M104 S{S}"``) that the palette fills in from spin buttons.

To add a shortcut, just append a GCommand to GCODES below - the UI updates
itself, including search and category grouping.
"""

from dataclasses import dataclass, field
from typing import List


@dataclass
class GParam:
    key: str            # placeholder name in the code template, e.g. "S"
    label: str          # shown next to the spin button
    minimum: float
    maximum: float
    default: float
    step: float = 1
    digits: int = 0     # decimal places; 0 means the value is sent as an int


@dataclass
class GCommand:
    name: str
    code: str
    category: str
    description: str
    params: List[GParam] = field(default_factory=list)
    dangerous: bool = False


GCODES: List[GCommand] = [
    # --- Motion -----------------------------------------------------------
    GCommand("Home all axes", "G28", "Motion",
             "Move every axis to its endstop and set the origin."),
    GCommand("Home X", "G28 X", "Motion", "Home only the X axis."),
    GCommand("Home Y", "G28 Y", "Motion", "Home only the Y axis."),
    GCommand("Home Z", "G28 Z", "Motion", "Home only the Z axis."),
    GCommand("Report position", "M114", "Motion",
             "Print the current X / Y / Z / E position."),
    GCommand("Absolute positioning", "G90", "Motion",
             "Treat following coordinates as absolute."),
    GCommand("Relative positioning", "G91", "Motion",
             "Treat following coordinates as relative to the current position."),

    # --- Temperature ------------------------------------------------------
    GCommand("Set hotend temperature", "M104 S{S}", "Temperature",
             "Start heating the hotend. Does not wait.",
             [GParam("S", "Temperature (°C)", 0, 300, 200, 5)]),
    GCommand("Set hotend and wait", "M109 S{S}", "Temperature",
             "Heat the hotend and pause until it is reached.",
             [GParam("S", "Temperature (°C)", 0, 300, 200, 5)]),
    GCommand("Set bed temperature", "M140 S{S}", "Temperature",
             "Start heating the bed. Does not wait.",
             [GParam("S", "Temperature (°C)", 0, 120, 60, 5)]),
    GCommand("Set bed and wait", "M190 S{S}", "Temperature",
             "Heat the bed and pause until it is reached.",
             [GParam("S", "Temperature (°C)", 0, 120, 60, 5)]),
    GCommand("Cool down hotend", "M104 S0", "Temperature",
             "Turn the hotend heater off."),
    GCommand("Cool down bed", "M140 S0", "Temperature",
             "Turn the bed heater off."),
    GCommand("Report temperatures", "M105", "Temperature",
             "Print the current temperatures once."),
    GCommand("Auto-report temperatures", "M155 S{S}", "Temperature",
             "Stream temperatures every few seconds (Marlin).",
             [GParam("S", "Interval (s)", 0, 60, 2, 1)]),

    # --- Fans -------------------------------------------------------------
    GCommand("Fan on", "M106 S{S}", "Fans",
             "Set the part-cooling fan speed.",
             [GParam("S", "Speed (0–255)", 0, 255, 255, 5)]),
    GCommand("Fan off", "M107", "Fans", "Turn the part-cooling fan off."),

    # --- Calibration ------------------------------------------------------
    GCommand("Auto bed leveling", "G29", "Calibration",
             "Run the automatic bed-leveling probe routine."),
    GCommand("Baby-step Z", "M290 Z{Z}", "Calibration",
             "Nudge the Z offset live, e.g. to dial in the first layer.",
             [GParam("Z", "Z offset (mm)", -1, 1, 0.0, 0.01, 2)]),
    GCommand("Set feedrate %", "M220 S{S}", "Calibration",
             "Scale all motion speeds (feedrate override).",
             [GParam("S", "Feedrate (%)", 10, 300, 100, 5)]),
    GCommand("Set flow %", "M221 S{S}", "Calibration",
             "Scale how much filament is extruded (flow override).",
             [GParam("S", "Flow (%)", 10, 300, 100, 5)]),

    # --- Machine ----------------------------------------------------------
    GCommand("Disable steppers", "M84", "Machine",
             "Release the motors so the axes move freely by hand."),
    GCommand("Firmware info", "M115", "Machine",
             "Report firmware name and capabilities."),
    GCommand("Report settings", "M503", "Machine",
             "Print the current configuration."),
    GCommand("Save settings", "M500", "Machine",
             "Store the current settings to EEPROM."),
    GCommand("Restore factory settings", "M502", "Machine",
             "Reset settings to firmware defaults (not saved until you save)."),
    GCommand("Beep", "M300 S{S} P{P}", "Machine", "Sound the buzzer.",
             [GParam("S", "Frequency (Hz)", 100, 5000, 440, 10),
              GParam("P", "Duration (ms)", 50, 2000, 200, 10)]),

    # --- Danger -----------------------------------------------------------
    GCommand("Emergency stop", "M112", "Danger",
             "Halt everything immediately. The printer must be reset or "
             "reconnected afterwards.", dangerous=True),
]
