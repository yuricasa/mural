import fcntl
import gi
import hashlib
import os
import re
import struct
import subprocess

gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib, GdkPixbuf

POLL_INTERVAL_MS = 150


class ClipboardMonitor:
    """
    Monitora texto E imagens na área de transferência.

    O callback recebe (content_type, content):
      content_type = 'text'  → content é str
      content_type = 'image' → content é GdkPixbuf.Pixbuf
    """

    def __init__(self, on_change_callback):
        self._callback = on_change_callback
        self._last_text = None
        self._last_image_hash = None
        self._timer_id = None
        self._owner_change_id = None
        self._pending = False
        self._needs_recheck = False
        self._clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)

    def start(self):
        # owner-change via XFixes (X11/XWayland): notifica todos os clientes
        # independente de foco. Funciona porque o app roda com GDK_BACKEND=x11;
        # o protocolo Wayland nativo só entrega o evento a clientes em foco.
        self._owner_change_id = self._clipboard.connect(
            "owner-change", self._on_owner_change
        )
        # Timer como fallback: captura imagens e protege contra eventos perdidos
        self._timer_id = GLib.timeout_add(POLL_INTERVAL_MS, self._check)

    def stop(self):
        if self._owner_change_id is not None:
            self._clipboard.disconnect(self._owner_change_id)
            self._owner_change_id = None
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None

    def _on_owner_change(self, clipboard, event):
        """Disparado pelo GTK quando o clipboard muda (event-driven, sem polling)."""
        if not self._pending:
            self._pending = True
            self._clipboard.request_targets(self._got_targets, None)
        else:
            # Mudança ocorreu enquanto uma requisição async estava em voo;
            # agenda nova checagem ao término da atual.
            self._needs_recheck = True

    def _check(self) -> bool:
        if not self._pending:
            self._pending = True
            # Primeiro pergunta quais tipos estão disponíveis
            self._clipboard.request_targets(self._got_targets, None)
        return True

    def _got_targets(self, clipboard, atoms, n_atoms, data):
        """Decide se busca texto ou imagem com base nos tipos disponíveis."""
        has_image = False
        has_text = False

        if atoms:
            for atom in atoms:
                name = atom.name()
                if "image" in name.lower():
                    has_image = True
                elif name in (
                    "UTF8_STRING", "TEXT", "STRING",
                    "text/plain", "text/plain;charset=utf-8",
                ) or name.startswith("text/"):
                    has_text = True

        if has_image:
            clipboard.request_image(self._got_image, None)
        elif has_text:
            clipboard.request_text(self._got_text, None)
        else:
            self._pending = False
            self._flush_recheck()

    def _flush_recheck(self):
        """Se houve mudança durante requisição em voo, dispara nova checagem."""
        if self._needs_recheck:
            self._needs_recheck = False
            self._check()

    def _got_text(self, clipboard, text, data):
        self._pending = False
        if text and text != self._last_text:
            self._last_text = text
            self._last_image_hash = None
            self._callback("text", text)
        self._flush_recheck()

    def _got_image(self, clipboard, pixbuf, data):
        self._pending = False
        if pixbuf is None:
            self._flush_recheck()
            return
        # Usa hash dos pixels para detectar mudança (evita salvar a mesma imagem duas vezes)
        img_hash = hashlib.md5(pixbuf.get_pixels()).hexdigest()
        if img_hash != self._last_image_hash:
            self._last_image_hash = img_hash
            self._last_text = None
            self._callback("image", pixbuf)
        self._flush_recheck()


# ------------------------------------------------------------------ #
# Funções de escrita no clipboard                                     #
# ------------------------------------------------------------------ #

def write_to_clipboard(text: str) -> bool:
    """Escreve texto na área de transferência."""
    try:
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(text, -1)
        # Sem clipboard.store(): o app roda como daemon, a seleção persiste enquanto
        # o processo estiver vivo. store() executa um loop GTK interno aguardando o
        # clipboard manager, o que pode bloquear a janela de responder a eventos.
        return True
    except Exception:
        return False


def write_image_to_clipboard(image_path: str) -> bool:
    """Escreve uma imagem na área de transferência a partir de um arquivo PNG."""
    try:
        pixbuf = GdkPixbuf.Pixbuf.new_from_file(image_path)
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_image(pixbuf)
        return True
    except Exception:
        return False


# ------------------------------------------------------------------ #
# Teclado virtual persistente (injeção direta via /dev/uinput)       #
# ------------------------------------------------------------------ #

class VirtualKeyboard:
    """
    Mantém um dispositivo /dev/uinput aberto durante toda a execução.
    Injetar teclas é uma escrita direta em arquivo — sem fork/exec, sem overhead.
    """
    _UI_SET_EVBIT   = 0x40045564
    _UI_SET_KEYBIT  = 0x40045565
    _UI_DEV_CREATE  = 0x5501
    _UI_DEV_DESTROY = 0x5502

    _EV_SYN, _EV_KEY = 0, 1
    _SYN_REPORT      = 0

    KEY_CTRL  = 29   # KEY_LEFTCTRL
    KEY_SHIFT = 42   # KEY_LEFTSHIFT
    KEY_V     = 47   # KEY_V

    # struct uinput_user_dev: name(80) + id(4×u16) + ff_effects_max(u32) + abs(4×64×i32)
    _DEV_FMT = '80sHHHHI' + '64i' * 4
    # struct input_event (64-bit nativo): timeval(8+8) + type(2) + code(2) + value(4) = 24 bytes
    _EV_FMT  = 'llHHi'

    def __init__(self):
        self._fd = None

    def open(self) -> bool:
        import time
        try:
            fd = os.open('/dev/uinput', os.O_WRONLY | os.O_NONBLOCK)
            fcntl.ioctl(fd, self._UI_SET_EVBIT, self._EV_KEY)
            for key in (self.KEY_CTRL, self.KEY_SHIFT, self.KEY_V):
                fcntl.ioctl(fd, self._UI_SET_KEYBIT, key)
            os.write(fd, struct.pack(
                self._DEV_FMT,
                b'mural-clipboard',
                0x3, 0, 0, 1,  # BUS_USB, vendor, product, version
                0,             # ff_effects_max
                *([0] * 256),  # abs arrays (4 × 64 zeros)
            ))
            fcntl.ioctl(fd, self._UI_DEV_CREATE)
            time.sleep(0.1)    # aguarda o kernel registrar o dispositivo
            self._fd = fd
            return True
        except Exception as e:
            print(f"[vkbd] /dev/uinput indisponível: {e}")
            return False

    def send(self, *keys: int) -> bool:
        """Pressiona e solta uma combinação de teclas (por keycode)."""
        if self._fd is None:
            return False
        try:
            for k in keys:
                self._ev(self._EV_KEY, k, 1)
                self._ev(self._EV_SYN, self._SYN_REPORT, 0)
            for k in reversed(keys):
                self._ev(self._EV_KEY, k, 0)
                self._ev(self._EV_SYN, self._SYN_REPORT, 0)
            return True
        except OSError:
            self._fd = None
            return False

    def _ev(self, type_: int, code: int, value: int):
        os.write(self._fd, struct.pack(self._EV_FMT, 0, 0, type_, code, value))

    def close(self):
        if self._fd is not None:
            try:
                fcntl.ioctl(self._fd, self._UI_DEV_DESTROY)
            except OSError:
                pass
            os.close(self._fd)
            self._fd = None

    @property
    def is_open(self) -> bool:
        return self._fd is not None


_vkbd: 'VirtualKeyboard | None' = None


def init_virtual_keyboard():
    global _vkbd
    kb = VirtualKeyboard()
    if kb.open():
        _vkbd = kb


def close_virtual_keyboard():
    global _vkbd
    if _vkbd is not None:
        _vkbd.close()
        _vkbd = None


# Terminais que usam Ctrl+Shift+V para colar (ao invés de Ctrl+V)
_TERMINAL_CLASSES = {
    "gnome-terminal-server", "gnome-terminal",
    "konsole", "xterm", "rxvt", "urxvt",
    "tilix", "alacritty", "kitty", "wezterm",
    "terminator", "xfce4-terminal", "mate-terminal", "lxterminal",
}


def get_focused_app_class() -> str:
    """
    Retorna o WM_CLASS do app atualmente em foco (best-effort).
    Deve ser chamado ANTES de mostrar a janela do clipboard.
    """
    # Apps XWayland: xdotool obtém o ID da janela ativa; xprop lê o WM_CLASS
    try:
        r = subprocess.run(
            ["xdotool", "getactivewindow"],
            capture_output=True, text=True, timeout=1,
        )
        if r.returncode == 0 and r.stdout.strip():
            wid = r.stdout.strip()
            r2 = subprocess.run(
                ["xprop", "-id", wid, "WM_CLASS"],
                capture_output=True, text=True, timeout=1,
            )
            if r2.returncode == 0:
                # WM_CLASS(STRING) = "instance", "ClassName"
                m = re.search(r'"([^"]+)"\s*$', r2.stdout)
                if m:
                    return m.group(1).lower()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # Apps Wayland nativos: consulta o GNOME Shell via D-Bus
    # (requer 'development-tools' habilitado — feito pelo install.sh)
    try:
        r = subprocess.run(
            [
                "gdbus", "call", "--session",
                "--dest", "org.gnome.Shell",
                "--object-path", "/org/gnome/Shell",
                "--method", "org.gnome.Shell.Eval",
                "global.display.focus_window ? global.display.focus_window.get_wm_class() : ''",
            ],
            capture_output=True, text=True, timeout=2,
        )
        if r.returncode == 0:
            m = re.search(r"'([^'\\]+)'", r.stdout)
            if m and m.group(1):
                return m.group(1).lower()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    return ""


def get_paste_key(app_class: str) -> str:
    """Retorna o atalho de colar adequado para o app."""
    return "ctrl+shift+v" if app_class in _TERMINAL_CLASSES else "ctrl+v"


def try_auto_paste(paste_key: str = "ctrl+v") -> bool:
    """
    Tenta colar automaticamente na janela que estava em foco antes.

    Ordem de tentativas:
    1. VirtualKeyboard — injeção direta via /dev/uinput (sem subprocess, quasi-instantâneo)
    2. ydotool         — fallback via subprocess (Wayland)
    3. xdotool         — fallback para sessões X11 puras
    4. notify-send     — último recurso
    """
    on_wayland = bool(os.environ.get("WAYLAND_DISPLAY"))

    if on_wayland:
        # Injeção direta: dispositivo já aberto, sem fork/exec
        if _vkbd is not None and _vkbd.is_open:
            keys = (VirtualKeyboard.KEY_CTRL, VirtualKeyboard.KEY_SHIFT, VirtualKeyboard.KEY_V) \
                   if paste_key == "ctrl+shift+v" else \
                   (VirtualKeyboard.KEY_CTRL, VirtualKeyboard.KEY_V)
            if _vkbd.send(*keys):
                return True

        # Fallback: ydotool subprocess
        try:
            result = subprocess.run(
                ["ydotool", "key", paste_key],
                capture_output=True,
                timeout=2,
            )
            if result.returncode == 0:
                return True
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass

    # xdotool: sessões X11 puras
    try:
        result = subprocess.run(
            ["xdotool", "key", "--clearmodifiers", paste_key],
            capture_output=True,
            timeout=2,
        )
        if result.returncode == 0:
            return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # Fallback: notifica o usuário para colar manualmente
    try:
        subprocess.run(
            [
                "notify-send",
                "--app-name=Área de Transferência",
                "--icon=edit-paste",
                "--expire-time=3000",
                "Item copiado",
                "Pressione Ctrl+V para colar.",
            ],
            capture_output=True,
            timeout=2,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    return False
