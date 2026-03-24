import signal
from gi.repository import GLib


def setup_toggle_signal(toggle_callback):
    """
    Configura o handler para o sinal SIGUSR1.
    Quando o app recebe SIGUSR1 (enviado pelo script toggle-clipboard.sh),
    a função toggle_callback é chamada para mostrar/esconder a janela.
    """
    def _handler(signum, frame):
        # Usa GLib.idle_add para chamar na thread principal do GTK
        GLib.idle_add(toggle_callback)

    signal.signal(signal.SIGUSR1, _handler)
