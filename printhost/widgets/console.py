"""The G-code console: a colour-coded log of everything sent and received,
plus a command entry with up/down history."""

from gi.repository import Gtk, Gdk, Pango


class Console(Gtk.Box):
    def __init__(self, send, on_show_temps):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.send = send
        self.on_show_temps = on_show_temps
        self.set_margin_top(8)
        self.set_margin_bottom(8)
        self.set_margin_start(8)
        self.set_margin_end(8)

        self._history = []
        self._hist_index = None

        # header: title, "show temps" switch, clear
        header = Gtk.Box(spacing=8)
        title = Gtk.Label(label="Console", xalign=0)
        title.add_css_class("heading")
        title.set_hexpand(True)
        temps_lbl = Gtk.Label(label="Show temps")
        temps_lbl.add_css_class("dim-label")
        self.temps_switch = Gtk.Switch()
        self.temps_switch.set_valign(Gtk.Align.CENTER)
        self.temps_switch.set_tooltip_text("Include routine temperature reports in the log")
        self.temps_switch.connect(
            "notify::active", lambda *_a: self.on_show_temps(self.temps_switch.get_active())
        )
        clear = Gtk.Button.new_from_icon_name("user-trash-symbolic")
        clear.add_css_class("flat")
        clear.set_tooltip_text("Clear the console")
        clear.connect("clicked", lambda *_a: self.clear())
        header.append(title)
        header.append(temps_lbl)
        header.append(self.temps_switch)
        header.append(clear)
        self.append(header)

        # log
        self.view = Gtk.TextView()
        self.view.set_editable(False)
        self.view.set_cursor_visible(False)
        self.view.set_monospace(True)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.view.set_left_margin(8)
        self.view.set_right_margin(8)
        self.view.set_top_margin(6)
        self.view.set_bottom_margin(6)
        self.buffer = self.view.get_buffer()
        self._make_tags()
        sw = Gtk.ScrolledWindow()
        sw.set_vexpand(True)
        sw.set_child(self.view)
        sw.add_css_class("card")
        self.append(sw)

        # input
        inrow = Gtk.Box(spacing=6)
        self.entry = Gtk.Entry()
        self.entry.set_hexpand(True)
        self.entry.set_placeholder_text("Type a G-code command and press Enter…")
        self.entry.connect("activate", self._on_enter)
        key = Gtk.EventControllerKey()
        key.connect("key-pressed", self._on_key)
        self.entry.add_controller(key)
        send_btn = Gtk.Button(label="Send")
        send_btn.add_css_class("suggested-action")
        send_btn.connect("clicked", self._on_enter)
        inrow.append(self.entry)
        inrow.append(send_btn)
        self.append(inrow)

    def _make_tags(self):
        self.tags = {
            "sent": self.buffer.create_tag("sent", foreground="#3584e4"),
            "recv": self.buffer.create_tag("recv"),  # default theme colour
            "error": self.buffer.create_tag("error", foreground="#e01b24",
                                            weight=Pango.Weight.BOLD),
            "info": self.buffer.create_tag("info", foreground="#26a269",
                                           style=Pango.Style.ITALIC),
        }

    def append_line(self, direction, text):
        prefix = {"sent": "» ", "recv": "", "error": "!! ", "info": "— "}.get(direction, "")
        tag = self.tags.get(direction, self.tags["recv"])
        end = self.buffer.get_end_iter()
        self.buffer.insert_with_tags(end, prefix + text + "\n", tag)
        mark = self.buffer.create_mark(None, self.buffer.get_end_iter(), False)
        self.view.scroll_to_mark(mark, 0.0, False, 0.0, 0.0)
        self.buffer.delete_mark(mark)

    def clear(self):
        self.buffer.set_text("")

    def _on_enter(self, *args):
        text = self.entry.get_text().strip()
        if not text:
            return
        self._history.append(text)
        self._hist_index = None
        self.entry.set_text("")
        self.send(text)

    def _on_key(self, controller, keyval, keycode, state):
        if keyval == Gdk.KEY_Up:
            if self._history:
                if self._hist_index is None:
                    self._hist_index = len(self._history) - 1
                else:
                    self._hist_index = max(0, self._hist_index - 1)
                self.entry.set_text(self._history[self._hist_index])
                self.entry.set_position(-1)
            return True
        if keyval == Gdk.KEY_Down:
            if self._history and self._hist_index is not None:
                self._hist_index += 1
                if self._hist_index >= len(self._history):
                    self._hist_index = None
                    self.entry.set_text("")
                else:
                    self.entry.set_text(self._history[self._hist_index])
                    self.entry.set_position(-1)
            return True
        return False
