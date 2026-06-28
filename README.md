# PrintHost

A modern 3D-printer host for the Linux desktop, built with **GTK4 + libadwaita**.

It aims for feature parity with [Pronterface](https://github.com/kliment/Printrun)
— manual jog/homing controls, a live temperature graph, and a G-code console —
while looking and behaving like a native GNOME application. The two things it
adds on top:

- **A G-code shortcut palette.** A searchable, categorized list of common
  commands with plain-language descriptions. Pick "Set hotend temperature",
  type a number, send. No memorizing `M104` vs `M109`.
- **A modern temperature graph.** A clean rolling chart of hotend and bed
  (actual *and* target), with live readouts and a fan indicator, that follows
  the system light/dark theme.

It runs out of the box against a **built-in simulator**, so you can try the whole
interface with no printer attached.

> PrintHost is a starting scaffold, not a finished product. It's structured so
> the pieces are easy to extend — see *Project layout* and *Extending* below.

---

## Requirements

The UI needs PyGObject, GTK4 and libadwaita. On **Fedora 44**:

```bash
sudo dnf install python3-gobject gtk4 libadwaita
```

That's everything you need for the simulator.

To talk to a **real printer** you need exactly one small package: **pyserial**.
It is pure Python, installs in seconds, and needs no compiler or wxPython:

```bash
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -r requirements.txt   # just pyserial
```

The `--system-site-packages` flag lets the venv see the system PyGObject/GTK
while pip manages pyserial.

> You may have seen that Pronterface needs `Printrun`, which drags in wxPython
> (slow to compile on Linux). PrintHost does **not** need it — it talks to the
> port with pyserial directly. `printcore` remains an *optional* backend you can
> add later for heavy-duty file streaming; see *Extending*.

### Serial port permissions

On Fedora your user must be in the `dialout` group to open USB serial devices:

```bash
sudo usermod -aG dialout "$USER"
```

Log out and back in for it to take effect.

---

## Running

From the source tree:

```bash
python run.py
```

or as a module:

```bash
python -m printhost
```

**Try the simulator first:** the *Simulator* checkbox in the top bar is on by
default. Click **Connect**, then open the *Set hotend temperature* shortcut (or
use the Temperature controls on the left) and set a target — you'll see the
graph climb toward it and level off. The console echoes everything.

To use real hardware, untick *Simulator*, pick your **Port** and **Baud**
(115200 is the usual default; some Marlin builds use 250000), and **Connect**.

---

## What's included

| Feature | Status |
| --- | --- |
| Connect to a real printer over serial (pyserial only) | ✅ |
| Built-in simulator (no hardware) | ✅ |
| Live temperature/fan graph (actual + target) | ✅ |
| Manual jog: X/Y/Z, step sizes, homing, disable motors | ✅ |
| Extrude / retract | ✅ |
| Set hotend/bed temperature targets | ✅ |
| G-code console with history and colour coding | ✅ |
| Searchable G-code shortcut palette with parameters | ✅ |
| Light/dark theme aware | ✅ |

Deliberately **not** built yet (good next steps):

- Printing a G-code file (progress, pause/resume, time estimate)
- Temperature presets per material (PLA / PETG / ABS …)
- Saving settings (last port/baud, window size)
- A bed-mesh / leveling visualizer
- Plotting fan and multiple hotends on the graph

---

## Project layout

```
printhost/
├── run.py                     # dev entry point  →  python run.py
├── requirements.txt           # optional hardware deps
└── printhost/
    ├── application.py         # Adw.Application + main window, wiring, lifecycle
    ├── backend.py             # PrinterBackend base + Simulated/Serial/Printcore backends
    ├── gcodes.py              # the shortcut catalog (edit this to add commands)
    └── widgets/
        ├── connection.py      # port/baud/simulator connection bar
        ├── graph.py           # live readouts + Cairo temperature chart
        ├── jog.py             # movement / extrusion / temperature controls
        ├── console.py         # G-code console
        └── palette.py         # the searchable shortcut palette
```

### How the pieces talk

The UI never touches a serial port. It talks to a `PrinterBackend`
(`backend.py`), a `GObject` that emits four signals **on the GTK main thread**:

- `connected` / `disconnected`
- `status (dict)` — a snapshot: `hotend`/`bed` as `(actual, target)`, `fan` %,
  `position`, `online`
- `line ((direction, text))` — for the console; direction is
  `sent` / `recv` / `error` / `info`

`SimulatedBackend`, `SerialBackend` and the optional `PrintcoreBackend` all
implement this, so every widget works against any of them with no changes.
Because the serial reader runs on a background thread and GTK isn't
thread-safe, the backend marshals every signal emission through
`GLib.idle_add`.

---

## Extending

**Add a G-code shortcut** — append a `GCommand` to `GCODES` in `gcodes.py`. If it
needs a value, give it a `GParam`; the palette renders the spin button and fills
the `{KEY}` placeholder for you. The search and category grouping update
automatically.

```python
GCommand("Park toolhead", "G27", "Motion",
         "Park the nozzle out of the way.")

GCommand("Set chamber temp", "M141 S{S}", "Temperature",
         "Heat an enclosure (if your firmware supports it).",
         [GParam("S", "Temperature (°C)", 0, 80, 40, 5)])
```

**Add a new panel** — write a `Gtk.Widget` subclass under `widgets/`, take a
`send` callable in its constructor, and slot it into the layout in
`PrintHostWindow.__init__`. To react to the printer, connect to the backend's
`status` / `line` signals in `application.py`.

**Switch the serial layer to printcore** — if you later implement printing a
full G-code file and want printcore's acknowledgment-gated streaming, line
numbering and resend handling, `PrintcoreBackend` is already in `backend.py`
implementing the same interface. Install Printrun and point the window at it
instead of `SerialBackend` in `_on_connect_requested`. (Heads-up: Printrun
pulls in wxPython.)

---

## A note on licensing

By default PrintHost depends only on PyGObject/GTK (LGPL) and **pyserial**
(BSD-3-Clause), so you're free to license your own code however you like.

The one caveat: if you opt into the optional `PrintcoreBackend`, `printcore` is
part of Printrun and licensed **GPL-3.0-or-later**, so a build that ships with
it becomes a combined GPLv3 work. The default pyserial path has no such
obligation.

## Safety

This software drives motors and heaters. A few guards are built in — temperature
spin buttons cap at sane values (hotend ≤ 300 °C, bed ≤ 120 °C) and *Emergency
stop* (`M112`) is flagged — but **you are responsible for what you send**. Never
leave a heating printer unattended, and know that after an emergency stop the
printer must be reset or reconnected before it will respond again.
