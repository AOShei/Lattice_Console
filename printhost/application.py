"""Application entry point and main window.

Layout:

    Adw.ApplicationWindow
    └── Adw.ToolbarView
        ├── Adw.HeaderBar          (palette toggle + menu)
        └── Adw.OverlaySplitView   (shortcut palette docked on the right)
            └── content: Box
                ├── ConnectionBar
                ├── TemperatureGraph
                └── Gtk.Paned       (jog controls | console)
"""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Gtk, Adw, Gio, Gdk, GLib  # noqa: E402

from .backend import SimulatedBackend, SerialBackend  # noqa: E402
from .widgets.connection import ConnectionBar  # noqa: E402
from .widgets.graph import TemperatureGraph  # noqa: E402
from .widgets.jog import JogPanel  # noqa: E402
from .widgets.console import Console  # noqa: E402
from .widgets.palette import GcodePalette  # noqa: E402

APP_ID = "io.github.printhost.PrintHost"

CSS = """
.readout-value { font-size: 20px; font-weight: 700; }
.readout-row   { padding: 2px 6px; }
.monospace     { font-family: monospace; }
"""


class PrintHostWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="PrintHost")
        self.set_default_size(1180, 780)
        self.backend = None
        self._poll_id = None

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()

        self.toggle_palette = Gtk.ToggleButton()
        self.toggle_palette.set_icon_name("view-list-symbolic")
        self.toggle_palette.set_tooltip_text("Toggle the G-code shortcuts panel")
        self.toggle_palette.set_active(True)
        self.toggle_palette.connect("toggled", self._on_toggle_palette)
        header.pack_end(self.toggle_palette)

        menu = Gio.Menu()
        menu.append("About PrintHost", "app.about")
        menu_btn = Gtk.MenuButton()
        menu_btn.set_icon_name("open-menu-symbolic")
        menu_btn.set_menu_model(menu)
        header.pack_end(menu_btn)

        toolbar.add_top_bar(header)

        self.split = Adw.OverlaySplitView()
        self.split.set_sidebar_position(Gtk.PackType.END)
        self.split.set_min_sidebar_width(280)
        self.split.set_max_sidebar_width(360)
        self.split.set_show_sidebar(True)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        self.connection = ConnectionBar(self._on_connect_requested, self._on_disconnect_requested)
        content.append(self.connection)

        self.graph = TemperatureGraph()
        self.graph.set_margin_start(12)
        self.graph.set_margin_end(12)
        self.graph.set_margin_top(10)
        content.append(self.graph)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_vexpand(True)
        paned.set_position(380)
        paned.set_shrink_start_child(False)
        paned.set_shrink_end_child(False)
        self.jog = JogPanel(self.send)
        self.console = Console(self.send, self._on_show_temps)
        paned.set_start_child(self.jog)
        paned.set_end_child(self.console)
        content.append(paned)

        self.split.set_content(content)

        self.palette = GcodePalette(self.send)
        self.split.set_sidebar(self.palette)

        toolbar.set_content(self.split)
        self.set_content(toolbar)

        self.connect("close-request", self._on_close)

    # ---- connection orchestration ---------------------------------------
    def _on_connect_requested(self, use_sim, port, baud):
        self.backend = SimulatedBackend() if use_sim else SerialBackend()
        self.backend.connect("status", self._on_status)
        self.backend.connect("line", self._on_line)
        self.backend.connect("connected", self._on_connected)
        self.backend.connect("disconnected", self._on_disconnected)
        self.backend.log_temps = self.console.temps_switch.get_active()
        self.backend.connect_printer(port=port, baud=baud)

    def _on_disconnect_requested(self):
        if self.backend:
            self.backend.disconnect_printer()

    def _on_connected(self, backend):
        self.connection.set_connected(True)
        if self._poll_id is None:
            self._poll_id = GLib.timeout_add_seconds(2, self._poll_temps)

    def _on_disconnected(self, backend):
        self.connection.set_connected(False)
        if self._poll_id is not None:
            GLib.source_remove(self._poll_id)
            self._poll_id = None
        self.backend = None

    def _poll_temps(self):
        if self.backend and self.backend.connected:
            self.backend.send("M105", echo=False)
            return True
        self._poll_id = None
        return False

    def send(self, command):
        if self.backend and self.backend.connected:
            self.backend.send(command)
        else:
            self.console.append_line(
                "error", "Not connected — connect to a printer or the simulator first."
            )

    # ---- signal sinks ----------------------------------------------------
    def _on_status(self, backend, status):
        self.graph.push_status(status)
        self.connection.set_online(status.get("online", False))

    def _on_line(self, backend, payload):
        direction, text = payload
        self.console.append_line(direction, text)

    def _on_show_temps(self, active):
        if self.backend:
            self.backend.log_temps = active

    def _on_toggle_palette(self, btn):
        self.split.set_show_sidebar(btn.get_active())

    def _on_close(self, *_a):
        if self.backend:
            self.backend.disconnect_printer()
        return False


class PrintHostApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self._add_action("about", self._on_about)

    def do_activate(self):
        self._load_css()
        win = self.props.active_window or PrintHostWindow(self)
        win.present()

    def _load_css(self):
        provider = Gtk.CssProvider()
        try:
            provider.load_from_string(CSS)           # GTK 4.12+
        except AttributeError:
            provider.load_from_data(CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def _add_action(self, name, callback):
        action = Gio.SimpleAction.new(name, None)
        action.connect("activate", callback)
        self.add_action(action)

    def _on_about(self, *_a):
        kwargs = dict(
            application_name="PrintHost",
            application_icon="applications-engineering-symbolic",
            developer_name="PrintHost contributors",
            version="0.1.0",
            comments="A modern GTK4 / libadwaita host for 3D printers.",
            license_type=Gtk.License.GPL_3_0,
        )
        try:
            about = Adw.AboutDialog(**kwargs)       # libadwaita 1.5+
            about.present(self.props.active_window)
        except (AttributeError, TypeError):
            about = Adw.AboutWindow(transient_for=self.props.active_window, **kwargs)
            about.present()


def main(argv):
    app = PrintHostApp()
    return app.run(argv)
