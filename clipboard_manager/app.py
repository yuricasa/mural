import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

from pathlib import Path
from datetime import datetime

from clipboard_manager import database
from clipboard_manager.monitor import ClipboardMonitor, init_virtual_keyboard, close_virtual_keyboard
from clipboard_manager.window import ClipboardWindow
from clipboard_manager.tray import SystemTray
from clipboard_manager.hotkey import setup_toggle_signal

IMAGES_DIR = Path.home() / ".local" / "share" / "clipboard-manager" / "images"


class ClipboardApp:
    """
    Aplicação principal. Conecta todos os componentes.
    """

    def __init__(self):
        self.window = None
        self.tray = None
        self._monitor = None

    def run(self):
        # 1. Inicializa o banco de dados
        database.initialize()
        IMAGES_DIR.mkdir(parents=True, exist_ok=True)

        # 2. Inicializa teclado virtual (abre /dev/uinput uma vez, persiste até sair)
        init_virtual_keyboard()

        # 3. Cria a janela (escondida inicialmente)
        self.window = ClipboardWindow(self)
        self.window.hide()

        # 4. Cria o ícone na bandeja
        self.tray = SystemTray(self)

        # 5. Inicia o monitor de clipboard
        self._monitor = ClipboardMonitor(self._on_clipboard_change)
        self._monitor.start()

        # 6. Configura o atalho de teclado via sinal SIGUSR1
        setup_toggle_signal(self.toggle_window)

        print("Gerenciador de Clipboard iniciado.")
        print("Para mostrar a janela: use o atalho de teclado ou o ícone na bandeja.")
        print("Para fechar o app: clique no ícone da bandeja > Sair")

        # 6. Inicia o loop principal do GTK
        Gtk.main()

    def _on_clipboard_change(self, content_type: str, content):
        """Chamado toda vez que o clipboard muda (texto ou imagem)."""
        if content_type == "text":
            database.add_item(content, "text")
        elif content_type == "image":
            path = self._save_image(content)
            if path:
                database.add_item(path, "image")

        database.enforce_limit()
        if self.window and self.window.get_visible():
            self.window.refresh_list()

    def _save_image(self, pixbuf) -> str | None:
        """Salva um GdkPixbuf como PNG e retorna o caminho do arquivo."""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = IMAGES_DIR / f"{timestamp}.png"
            pixbuf.savev(str(path), "png", [], [])
            return str(path)
        except Exception as e:
            print(f"[app] Erro ao salvar imagem: {e}")
            return None

    def toggle_window(self, auto_paste: bool = True):
        """Mostra ou esconde a janela principal."""
        if self.window:
            self.window.toggle(auto_paste=auto_paste)

    def quit(self):
        """Encerra o aplicativo."""
        if self._monitor:
            self._monitor.stop()
        close_virtual_keyboard()
        Gtk.main_quit()
