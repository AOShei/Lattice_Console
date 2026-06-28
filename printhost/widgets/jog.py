"""Manual control panel: jog the axes, home, extrude/retract and set
temperature targets. All actions go out through the ``send`` callable passed
in by the window."""

from gi.repository import Gtk, Adw


class JogPanel(Gtk.ScrolledWindow):
    def __init__(self, send):
        super().__init__()
        self.send = send
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        self._step = 10.0
        self._feed = 3000

        clamp = Adw.Clamp(maximum_size=440, tightening_threshold=380)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        outer.set_margin_top(16)
        outer.set_margin_bottom(16)
        outer.set_margin_start(12)
        outer.set_margin_end(12)
        clamp.set_child(outer)
        self.set_child(clamp)

        outer.append(self._build_move_group())
        outer.append(self._build_extrude_group())
        outer.append(self._build_temp_group())

    # ---- helpers ---------------------------------------------------------
    def _group(self, title):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        head = Gtk.Label(label=title, xalign=0)
        head.add_css_class("heading")
        box.append(head)
        return box

    def _icon_button(self, icon, axis, sign, tooltip):
        b = Gtk.Button.new_from_icon_name(icon)
        b.add_css_class("circular")
        b.set_tooltip_text(tooltip)
        b.connect("clicked", lambda *_a: self._jog(axis, sign))
        return b

    # ---- movement --------------------------------------------------------
    def _build_move_group(self):
        g = self._group("Movement")

        step_box = Gtk.Box(spacing=0)
        step_box.add_css_class("linked")
        group_btn = None
        for val, lab in ((0.1, "0.1"), (1, "1"), (10, "10"), (100, "100")):
            btn = Gtk.ToggleButton(label=lab)
            if group_btn is None:
                group_btn = btn
            else:
                btn.set_group(group_btn)
            if val == self._step:
                btn.set_active(True)
            btn.connect("toggled", self._on_step, val)
            step_box.append(btn)
        step_row = Gtk.Box(spacing=8)
        lbl = Gtk.Label(label="Step (mm)", xalign=0)
        lbl.set_hexpand(True)
        lbl.add_css_class("dim-label")
        step_row.append(lbl)
        step_row.append(step_box)
        g.append(step_row)

        grid = Gtk.Grid(row_spacing=6, column_spacing=6)
        grid.set_halign(Gtk.Align.CENTER)
        grid.set_margin_top(4)

        home = Gtk.Button.new_from_icon_name("go-home-symbolic")
        home.add_css_class("circular")
        home.set_tooltip_text("Home all (G28)")
        home.connect("clicked", lambda *_a: self.send("G28"))
        zlbl = Gtk.Label(label="Z")
        zlbl.add_css_class("dim-label")

        grid.attach(self._icon_button("go-up-symbolic", "Y", 1, "Y +"), 1, 0, 1, 1)
        grid.attach(self._icon_button("go-previous-symbolic", "X", -1, "X −"), 0, 1, 1, 1)
        grid.attach(home, 1, 1, 1, 1)
        grid.attach(self._icon_button("go-next-symbolic", "X", 1, "X +"), 2, 1, 1, 1)
        grid.attach(self._icon_button("go-down-symbolic", "Y", -1, "Y −"), 1, 2, 1, 1)
        grid.attach(self._icon_button("go-up-symbolic", "Z", 1, "Z +"), 4, 0, 1, 1)
        grid.attach(zlbl, 4, 1, 1, 1)
        grid.attach(self._icon_button("go-down-symbolic", "Z", -1, "Z −"), 4, 2, 1, 1)
        g.append(grid)

        row = Gtk.Box(spacing=6)
        row.set_homogeneous(True)
        for lab, cmd, tip in (("Home X", "G28 X", "Home the X axis"),
                              ("Home Y", "G28 Y", "Home the Y axis"),
                              ("Home Z", "G28 Z", "Home the Z axis")):
            b = Gtk.Button(label=lab)
            b.set_tooltip_text(tip)
            b.connect("clicked", lambda _w, c=cmd: self.send(c))
            row.append(b)
        g.append(row)

        disable = Gtk.Button(label="Disable motors")
        disable.add_css_class("flat")
        disable.set_tooltip_text("Release the steppers (M84)")
        disable.connect("clicked", lambda *_a: self.send("M84"))
        g.append(disable)
        return g

    def _on_step(self, btn, val):
        if btn.get_active():
            self._step = val

    def _jog(self, axis, sign):
        dist = self._step * sign
        self.send("G91")
        self.send(f"G0 {axis}{dist:g} F{self._feed}")
        self.send("G90")

    # ---- extrusion -------------------------------------------------------
    def _build_extrude_group(self):
        g = self._group("Extrusion")
        row = Gtk.Box(spacing=8)
        self.extrude_amount = Gtk.SpinButton.new_with_range(0.1, 200, 1)
        self.extrude_amount.set_value(5)
        self.extrude_amount.set_hexpand(True)
        self.extrude_feed = Gtk.SpinButton.new_with_range(10, 6000, 10)
        self.extrude_feed.set_value(300)
        self.extrude_feed.set_hexpand(True)
        am = Gtk.Label(label="mm")
        am.add_css_class("dim-label")
        fm = Gtk.Label(label="mm/min")
        fm.add_css_class("dim-label")
        row.append(self.extrude_amount)
        row.append(am)
        row.append(self.extrude_feed)
        row.append(fm)
        g.append(row)

        brow = Gtk.Box(spacing=6)
        brow.set_homogeneous(True)
        retract = Gtk.Button(label="Retract")
        retract.connect("clicked", lambda *_a: self._extrude(-1))
        extrude = Gtk.Button(label="Extrude")
        extrude.connect("clicked", lambda *_a: self._extrude(1))
        brow.append(retract)
        brow.append(extrude)
        g.append(brow)
        return g

    def _extrude(self, sign):
        amt = self.extrude_amount.get_value() * sign
        feed = int(self.extrude_feed.get_value())
        self.send("G91")
        self.send(f"G1 E{amt:g} F{feed}")
        self.send("G90")

    # ---- temperature targets --------------------------------------------
    def _build_temp_group(self):
        g = self._group("Temperature")
        g.append(self._temp_row("Hotend", "M104", 0, 300, 200))
        g.append(self._temp_row("Bed", "M140", 0, 120, 60))
        return g

    def _temp_row(self, label, code, lo, hi, default):
        row = Gtk.Box(spacing=8)
        name = Gtk.Label(label=label, xalign=0)
        name.set_size_request(60, -1)
        spin = Gtk.SpinButton.new_with_range(lo, hi, 5)
        spin.set_value(default)
        spin.set_hexpand(True)
        set_btn = Gtk.Button(label="Set")
        set_btn.add_css_class("suggested-action")
        off_btn = Gtk.Button(label="Off")
        off_btn.add_css_class("flat")
        set_btn.connect("clicked", lambda _w, s=spin, c=code: self.send(f"{c} S{int(s.get_value())}"))
        off_btn.connect("clicked", lambda _w, c=code: self.send(f"{c} S0"))
        row.append(name)
        row.append(spin)
        row.append(set_btn)
        row.append(off_btn)
        return row
