"""Live temperature/fan readouts and a rolling Cairo line chart.

The chart keeps the last :data:`WINDOW_SECONDS` of data for hotend and bed,
plotting the actual value as a solid line and the target as a dashed line. It
reads its text colour from the widget so it follows light/dark automatically,
and redraws when the system theme flips.
"""

import math
import time
import collections

from gi.repository import Gtk, GLib, Adw

WINDOW_SECONDS = 120

# Line colours (R, G, B in 0..1). Chosen to read on both light and dark.
COLORS = {
    "hotend": (0.90, 0.38, 0.0),   # orange
    "bed":    (0.21, 0.52, 0.89),  # blue
}


def _hex(c):
    return "#%02x%02x%02x" % (int(c[0] * 255), int(c[1] * 255), int(c[2] * 255))


class TemperatureGraph(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        self._t0 = time.monotonic()
        self._series = {
            "hotend_actual": collections.deque(),
            "hotend_target": collections.deque(),
            "bed_actual": collections.deque(),
            "bed_target": collections.deque(),
        }

        self._build_readouts()

        self.area = Gtk.DrawingArea()
        self.area.set_hexpand(True)
        self.area.set_content_height(220)
        self.area.set_draw_func(self._on_draw, None)
        card = Gtk.Frame()
        card.add_css_class("card")
        card.set_child(self.area)
        self.append(card)

        Adw.StyleManager.get_default().connect(
            "notify::dark", lambda *_a: self.area.queue_draw()
        )

    # ---- readout row -----------------------------------------------------
    def _build_readouts(self):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24)
        row.add_css_class("readout-row")
        row.set_hexpand(True)

        self.hotend_label = self._make_readout(row, "Hotend", COLORS["hotend"])
        self.bed_label = self._make_readout(row, "Bed", COLORS["bed"])

        fan_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        cap = Gtk.Label(label="Fan", xalign=0)
        cap.add_css_class("dim-label")
        cap.add_css_class("caption")
        self.fan_label = Gtk.Label(label="0%", xalign=0)
        self.fan_label.add_css_class("readout-value")
        self.fan_level = Gtk.LevelBar()
        self.fan_level.set_min_value(0)
        self.fan_level.set_max_value(100)
        self.fan_level.set_value(0)
        self.fan_level.set_size_request(96, -1)
        self.fan_level.set_valign(Gtk.Align.CENTER)
        fan_box.append(cap)
        fan_box.append(self.fan_label)
        fan_box.append(self.fan_level)
        row.append(fan_box)

        self.append(row)

    def _make_readout(self, parent, title, color):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        dot = Gtk.Label()
        dot.set_markup(f"<span foreground='{_hex(color)}'>\u25CF</span>")
        cap = Gtk.Label(label=title, xalign=0)
        cap.add_css_class("dim-label")
        cap.add_css_class("caption")
        head.append(dot)
        head.append(cap)
        value = Gtk.Label(label="–", xalign=0)
        value.add_css_class("readout-value")
        box.append(head)
        box.append(value)
        parent.append(box)
        return value

    # ---- data feed -------------------------------------------------------
    def push_status(self, status):
        t = time.monotonic() - self._t0
        h = status.get("hotend", (0.0, 0.0))
        b = status.get("bed", (0.0, 0.0))
        self._append("hotend_actual", t, h[0])
        self._append("hotend_target", t, h[1])
        self._append("bed_actual", t, b[0])
        self._append("bed_target", t, b[1])

        self.hotend_label.set_text(f"{h[0]:.1f} / {h[1]:.0f} °C")
        self.bed_label.set_text(f"{b[0]:.1f} / {b[1]:.0f} °C")
        fan = status.get("fan", 0.0)
        self.fan_label.set_text(f"{fan:.0f}%")
        self.fan_level.set_value(fan)

        self.area.queue_draw()

    def _append(self, key, t, v):
        dq = self._series[key]
        dq.append((t, v))
        cutoff = t - WINDOW_SECONDS
        while dq and dq[0][0] < cutoff:
            dq.popleft()

    # ---- drawing ---------------------------------------------------------
    def _on_draw(self, area, cr, width, height, data):
        ml, mr, mt, mb = 44, 12, 10, 22       # plot margins
        plot_w = max(1, width - ml - mr)
        plot_h = max(1, height - mt - mb)

        fg = area.get_color()                  # follows the current theme

        now = time.monotonic() - self._t0
        tmin, tmax = now - WINDOW_SECONDS, now

        vmax = 0.0
        for dq in self._series.values():
            for _, v in dq:
                vmax = max(vmax, v)
        ymax = math.ceil(max(60.0, vmax + 20.0) / 20.0) * 20.0
        ymin = 0.0

        def X(t):
            return ml + (t - tmin) / (tmax - tmin + 1e-9) * plot_w

        def Y(v):
            return mt + (1 - (v - ymin) / (ymax - ymin)) * plot_h

        cr.set_line_width(1.0)
        cr.select_font_face("sans-serif", 0, 0)
        cr.set_font_size(10)

        # horizontal grid lines + temperature labels
        steps = 5
        for i in range(steps + 1):
            v = ymin + (ymax - ymin) * i / steps
            y = Y(v)
            cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.10)
            cr.move_to(ml, y)
            cr.line_to(ml + plot_w, y)
            cr.stroke()
            cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.55)
            label = f"{v:.0f}"
            (_xb, _yb, tw, _th, _xa, _ya) = cr.text_extents(label)
            cr.move_to(ml - 6 - tw, y + 3)
            cr.show_text(label)

        # time labels along the bottom
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.55)
        for sec in (0, WINDOW_SECONDS // 2, WINDOW_SECONDS):
            x = X(now - sec)
            lab = "now" if sec == 0 else f"-{sec}s"
            (_xb, _yb, tw, _th, _xa, _ya) = cr.text_extents(lab)
            cr.move_to(min(max(x - tw / 2, ml), ml + plot_w - tw), mt + plot_h + 16)
            cr.show_text(lab)

        def draw_series(key, color, dashed):
            dq = self._series[key]
            if len(dq) < 2:
                return
            cr.set_source_rgba(color[0], color[1], color[2], 0.6 if dashed else 0.95)
            cr.set_line_width(1.5 if dashed else 2.0)
            cr.set_dash([5, 4] if dashed else [])
            first = True
            for t, v in dq:
                x, y = X(t), Y(v)
                if first:
                    cr.move_to(x, y)
                    first = False
                else:
                    cr.line_to(x, y)
            cr.stroke()
            cr.set_dash([])

        draw_series("hotend_target", COLORS["hotend"], True)
        draw_series("bed_target", COLORS["bed"], True)
        draw_series("hotend_actual", COLORS["hotend"], False)
        draw_series("bed_actual", COLORS["bed"], False)
