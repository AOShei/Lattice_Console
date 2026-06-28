"""The connection bar at the top of the window: pick the simulator or a real
serial port + baud rate, then connect. Shows link status on the right."""

from gi.repository import Gtk

from ..backend import list_serial_ports


class ConnectionBar(Gtk.Box):
    def __init__(self, on_connect, on_disconnect):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.add_css_class("toolbar")
        self.on_connect = on_connect
        self.on_disconnect = on_disconnect
        self._connected = False
        self.set_margin_top(6)
        self.set_margin_bottom(6)
        self.set_margin_start(10)
        self.set_margin_end(10)

        self.sim_check = Gtk.CheckButton(label="Simulator")
        self.sim_check.set_active(True)
        self.sim_check.set_tooltip_text("Run against a built-in virtual printer (no hardware needed)")
        self.sim_check.connect("toggled", lambda *_a: self._update_sensitivity())
        self.append(self.sim_check)

        self.append(Gtk.Label(label="Port"))
        self.port_model = Gtk.StringList()
        self.port_drop = Gtk.DropDown(model=self.port_model)
        self.port_drop.set_tooltip_text("Serial port")
        self.append(self.port_drop)
        refresh = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        refresh.add_css_class("flat")
        refresh.set_tooltip_text("Refresh the list of ports")
        refresh.connect("clicked", lambda *_a: self.refresh_ports())
        self.append(refresh)

        self.append(Gtk.Label(label="Baud"))
        self.baud_drop = Gtk.DropDown.new_from_strings(
            ["115200", "250000", "230400", "57600", "38400", "19200", "9600"]
        )
        self.baud_drop.set_selected(0)
        self.append(self.baud_drop)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        self.append(spacer)

        self.status = Gtk.Label(label="Disconnected")
        self.status.add_css_class("dim-label")
        self.append(self.status)

        self.connect_btn = Gtk.Button(label="Connect")
        self.connect_btn.add_css_class("suggested-action")
        self.connect_btn.connect("clicked", self._on_click)
        self.append(self.connect_btn)

        self.refresh_ports()
        self._update_sensitivity()

    def refresh_ports(self):
        ports = list_serial_ports()
        n = self.port_model.get_n_items()
        self.port_model.splice(0, n, ports if ports else [])
        if ports:
            self.port_drop.set_selected(0)

    def _update_sensitivity(self):
        use_sim = self.sim_check.get_active()
        enabled = (not use_sim) and (not self._connected)
        self.port_drop.set_sensitive(enabled)
        self.baud_drop.set_sensitive(enabled)

    def _on_click(self, *_a):
        if self._connected:
            self.on_disconnect()
            return
        use_sim = self.sim_check.get_active()
        port = None
        item = self.port_drop.get_selected_item()
        if item is not None:
            port = item.get_string()
        baud = self.baud_drop.get_selected_item().get_string()
        self.on_connect(use_sim, port, baud)

    def set_connected(self, connected):
        self._connected = connected
        self.connect_btn.set_label("Disconnect" if connected else "Connect")
        if connected:
            self.connect_btn.remove_css_class("suggested-action")
            self.connect_btn.add_css_class("destructive-action")
            self.status.set_text("Connected")
            self.status.remove_css_class("dim-label")
        else:
            self.connect_btn.remove_css_class("destructive-action")
            self.connect_btn.add_css_class("suggested-action")
            self.status.set_text("Disconnected")
            self.status.add_css_class("dim-label")
        self.sim_check.set_sensitive(not connected)
        self._update_sensitivity()

    def set_online(self, online):
        if self._connected:
            self.status.set_text("Online" if online else "Connected")
