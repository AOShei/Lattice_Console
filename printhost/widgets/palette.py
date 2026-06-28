"""The G-code shortcut palette - the feature that means you don't have to
memorize commands. A searchable, category-grouped list of common operations;
activating one either sends it straight away or, if it needs a value, opens a
small popover with spin buttons."""

from gi.repository import Gtk

from ..gcodes import GCODES


class GcodePalette(Gtk.Box):
    def __init__(self, send):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.send = send
        self.set_margin_top(12)
        self.set_margin_bottom(12)
        self.set_margin_start(8)
        self.set_margin_end(8)
        self._query = ""

        title = Gtk.Label(label="G-code Shortcuts", xalign=0)
        title.add_css_class("title-4")
        subtitle = Gtk.Label(
            label="Search by name or code — no need to memorize commands.",
            xalign=0,
        )
        subtitle.add_css_class("dim-label")
        subtitle.add_css_class("caption")
        subtitle.set_wrap(True)
        self.append(title)
        self.append(subtitle)

        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Search shortcuts…")
        self.search.connect("search-changed", self._on_search)
        self.append(self.search)

        self.listbox = Gtk.ListBox()
        self.listbox.add_css_class("boxed-list")
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.set_filter_func(self._filter)
        self.listbox.set_header_func(self._header)
        self.listbox.connect("row-activated", self._on_activate)
        for cmd in GCODES:
            self.listbox.append(self._make_row(cmd))

        sw = Gtk.ScrolledWindow()
        sw.set_vexpand(True)
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_child(self.listbox)
        self.append(sw)

    def _make_row(self, cmd):
        row = Gtk.ListBoxRow()
        row.command = cmd
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_margin_top(8)
        box.set_margin_bottom(8)
        box.set_margin_start(10)
        box.set_margin_end(10)

        top = Gtk.Box(spacing=8)
        name = Gtk.Label(label=cmd.name, xalign=0)
        name.set_hexpand(True)
        if cmd.dangerous:
            name.add_css_class("error")
        code = Gtk.Label(label=cmd.code, xalign=1)
        code.add_css_class("dim-label")
        code.add_css_class("monospace")
        top.append(name)
        top.append(code)

        desc = Gtk.Label(label=cmd.description, xalign=0)
        desc.add_css_class("dim-label")
        desc.add_css_class("caption")
        desc.set_wrap(True)

        box.append(top)
        box.append(desc)
        row.set_child(box)
        return row

    # ---- search & grouping ----------------------------------------------
    def _on_search(self, entry):
        self._query = entry.get_text().strip().lower()
        self.listbox.invalidate_filter()
        self.listbox.invalidate_headers()

    def _filter(self, row):
        if not self._query:
            return True
        c = row.command
        hay = f"{c.name} {c.code} {c.description} {c.category}".lower()
        return all(part in hay for part in self._query.split())

    def _header(self, row, before):
        cat = row.command.category
        if before is not None and before.command.category == cat:
            row.set_header(None)
            return
        lbl = Gtk.Label(label=cat, xalign=0)
        lbl.add_css_class("heading")
        lbl.add_css_class("dim-label")
        lbl.set_margin_top(10)
        lbl.set_margin_bottom(4)
        lbl.set_margin_start(4)
        row.set_header(lbl)

    # ---- activation ------------------------------------------------------
    def _on_activate(self, listbox, row):
        cmd = row.command
        if not cmd.params:
            self.send(cmd.code)
            return
        self._show_param_popover(row, cmd)

    def _show_param_popover(self, row, cmd):
        pop = Gtk.Popover()
        pop.set_parent(row)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)

        head = Gtk.Label(label=cmd.name, xalign=0)
        head.add_css_class("heading")
        box.append(head)

        spins = {}
        grid = Gtk.Grid(row_spacing=8, column_spacing=10)
        for i, p in enumerate(cmd.params):
            lab = Gtk.Label(label=p.label, xalign=0)
            spin = Gtk.SpinButton.new_with_range(p.minimum, p.maximum, p.step)
            spin.set_digits(p.digits)
            spin.set_value(p.default)
            grid.attach(lab, 0, i, 1, 1)
            grid.attach(spin, 1, i, 1, 1)
            spins[p.key] = spin
        box.append(grid)

        send_btn = Gtk.Button(label="Send")
        send_btn.add_css_class("suggested-action")

        def do_send(*_a):
            values = {
                k: (int(s.get_value()) if s.get_digits() == 0 else round(s.get_value(), s.get_digits()))
                for k, s in spins.items()
            }
            self.send(cmd.code.format(**values))
            pop.popdown()

        send_btn.connect("clicked", do_send)
        box.append(send_btn)

        pop.set_child(box)
        pop.connect("closed", lambda *_a: pop.unparent())
        pop.popup()
