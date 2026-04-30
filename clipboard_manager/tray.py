import gi
gi.require_version('Gtk', '3.0')

try:
    gi.require_version('AyatanaAppIndicator3', '0.1')
    from gi.repository import AyatanaAppIndicator3 as AppIndicator3
    _INDICATOR_AVAILABLE = True
except (ValueError, ImportError):
    try:
        gi.require_version('AppIndicator3', '0.1')
        from gi.repository import AppIndicator3
        _INDICATOR_AVAILABLE = True
    except (ValueError, ImportError):
        _INDICATOR_AVAILABLE = False

from gi.repository import Gtk
from clipboard_manager import database


class SystemTray:
    """
    Ícone na bandeja do sistema com menu de contexto.
    """

    def __init__(self, app):
        self._app = app
        self._indicator = None
        self._setup()

    def _setup(self):
        if not _INDICATOR_AVAILABLE:
            print("[aviso] AppIndicator3 não disponível — bandeja desabilitada.")
            return

        self._indicator = AppIndicator3.Indicator.new(
            "clipboard-manager",
            "edit-paste",  # Ícone do tema do sistema
            AppIndicator3.IndicatorCategory.APPLICATION_STATUS,
        )
        self._indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
        self._indicator.set_title("Gerenciador de Clipboard")
        self._indicator.set_menu(self._build_menu())

    def _build_menu(self) -> Gtk.Menu:
        menu = Gtk.Menu()

        item_show = Gtk.MenuItem(label="Mostrar histórico")
        item_show.connect("activate", lambda _: self._app.toggle_window(auto_paste=False))
        menu.append(item_show)

        menu.append(Gtk.SeparatorMenuItem())

        item_clear = Gtk.MenuItem(label="Limpar histórico")
        item_clear.connect("activate", self._on_clear)
        menu.append(item_clear)

        menu.append(Gtk.SeparatorMenuItem())

        item_quit = Gtk.MenuItem(label="Sair")
        item_quit.connect("activate", lambda _: self._app.quit())
        menu.append(item_quit)

        menu.show_all()
        return menu

    def _on_clear(self, _):
        database.clear_unpinned()
        if hasattr(self._app, "window") and self._app.window:
            self._app.window.refresh_list()
