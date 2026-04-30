import gi
gi.require_version('Gtk', '3.0')
gi.require_version('GdkX11', '3.0')
from gi.repository import Gtk, Gdk, GLib, Pango, GdkPixbuf

try:
    from gi.repository import GdkX11
    _GDKX11_AVAILABLE = True
except ImportError:
    _GDKX11_AVAILABLE = False

from clipboard_manager import database
from clipboard_manager.monitor import (
    write_to_clipboard, write_image_to_clipboard,
    try_auto_paste, get_focused_app_class, get_paste_key,
)


class ClipboardWindow(Gtk.Window):
    """
    Janela principal do gerenciador de área de transferência.
    Exibe o histórico de itens copiados com busca e opções.
    """

    def __init__(self, app):
        super().__init__(title="Área de Transferência")
        self._app = app
        self._paste_key = "ctrl+v"
        self._auto_paste = True
        self._setup_window()
        self._setup_ui()
        self._refresh_list()

    # ------------------------------------------------------------------ #
    # Configuração da janela                                               #
    # ------------------------------------------------------------------ #

    def _setup_window(self):
        config = database.load_config()
        self.set_default_size(
            config.get("window_width", 420),
            config.get("window_height", 580),
        )
        self.set_decorated(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)

        # Fechar a janela a esconde, não a destrói
        self.connect("delete-event", self._on_delete)
        self.connect("key-press-event", self._on_key_press)

        # Carrega o CSS
        self._load_css()

    def _load_css(self):
        import os
        css_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data", "style.css"
        )
        provider = Gtk.CssProvider()
        if os.path.exists(css_path):
            provider.load_from_path(css_path)
        else:
            provider.load_from_data(b"""
                .item-row { padding: 6px 10px; }
                .item-row:hover { background-color: alpha(@theme_selected_bg_color, 0.15); }
                .item-row.pinned { border-left: 3px solid @theme_selected_bg_color; }
                .item-text { font-size: 13px; }
                .item-text.pinned-text { font-weight: bold; }
                .section-label { font-size: 11px; color: alpha(@theme_fg_color, 0.5); padding: 4px 10px 2px; }
                .search-bar { padding: 6px; }
                .count-label { font-size: 11px; color: alpha(@theme_fg_color, 0.5); padding: 2px 10px 4px; }
            """)
        screen = Gdk.Screen.get_default()
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    # ------------------------------------------------------------------ #
    # Construção da interface                                              #
    # ------------------------------------------------------------------ #

    def _setup_ui(self):
        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(main_box)

        # --- Barra de busca ---
        self._search = Gtk.SearchEntry()
        self._search.set_placeholder_text("Buscar no histórico...")
        self._search.get_style_context().add_class("search-bar")
        self._search.connect("search-changed", self._on_search_changed)
        main_box.pack_start(self._search, False, False, 0)

        Gtk.Separator().show()

        # --- Lista com scroll ---
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)
        main_box.pack_start(scrolled, True, True, 0)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.connect("row-activated", self._on_row_activated)
        scrolled.add(self._listbox)

        # --- Rodapé ---
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        footer.get_style_context().add_class("footer")
        main_box.pack_end(footer, False, False, 0)

        self._count_label = Gtk.Label(label="")
        self._count_label.get_style_context().add_class("count-label")
        self._count_label.set_xalign(0)
        footer.pack_start(self._count_label, True, True, 6)

        btn_clear = Gtk.Button(label="Limpar")
        btn_clear.get_style_context().add_class("flat")
        btn_clear.connect("clicked", self._on_clear_clicked)
        footer.pack_end(btn_clear, False, False, 6)

    # ------------------------------------------------------------------ #
    # Atualização da lista                                                 #
    # ------------------------------------------------------------------ #

    def refresh_list(self, search_query=None):
        """Recarrega a lista de itens do banco de dados."""
        if search_query is None:
            search_query = self._search.get_text()

        # Remove todos os itens atuais
        for child in self._listbox.get_children():
            child.destroy()

        items = database.get_items(limit=200, search_query=search_query or None)

        if not items:
            row = Gtk.ListBoxRow()
            row.set_selectable(False)
            label = Gtk.Label(label="Nenhum item no histórico")
            label.get_style_context().add_class("section-label")
            label.set_margin_top(20)
            row.add(label)
            self._listbox.add(row)
        else:
            showed_pin_divider = False
            showed_normal_divider = False

            for item in items:
                if item["is_pinned"] and not showed_pin_divider:
                    self._listbox.add(self._make_header("Fixados"))
                    showed_pin_divider = True
                elif not item["is_pinned"] and showed_pin_divider and not showed_normal_divider:
                    self._listbox.add(self._make_header("Histórico"))
                    showed_normal_divider = True
                elif not item["is_pinned"] and not showed_pin_divider and not showed_normal_divider:
                    showed_normal_divider = True

                self._listbox.add(self._make_item_row(item))

        total = database.get_item_count()
        self._count_label.set_text(f"{total} item{'s' if total != 1 else ''}")
        self._listbox.show_all()

    def _refresh_list(self):
        """Alias para uso interno."""
        self.refresh_list()

    def _make_header(self, text: str) -> Gtk.ListBoxRow:
        """Cria um cabeçalho de seção (Fixados / Histórico)."""
        row = Gtk.ListBoxRow()
        row.set_selectable(False)
        label = Gtk.Label(label=text.upper())
        label.get_style_context().add_class("section-label")
        label.set_xalign(0)
        row.add(label)
        return row

    def _make_item_row(self, item: dict) -> Gtk.ListBoxRow:
        """Cria uma linha da lista para um item do histórico."""
        row = Gtk.ListBoxRow()
        row.item_id = item["id"]
        row.item_content = item["content"]
        row.item_type = item["content_type"]
        row.is_pinned = bool(item["is_pinned"])
        row.get_style_context().add_class("item-row")
        if item["is_pinned"]:
            row.get_style_context().add_class("pinned")

        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row.add(hbox)

        if item["content_type"] == "image":
            # Exibe thumbnail da imagem
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                    item["content"], 72, 48, True
                )
                img_widget = Gtk.Image.new_from_pixbuf(pixbuf)
                hbox.pack_start(img_widget, False, False, 0)
            except Exception:
                pass
            label = Gtk.Label(label="[Imagem]")
            label.set_xalign(0)
            label.get_style_context().add_class("item-text")
        else:
            # Texto do item (truncado para exibição)
            display_text = item["content"].replace("\n", " ").replace("\t", " ")
            if len(display_text) > 120:
                display_text = display_text[:117] + "..."
            label = Gtk.Label(label=display_text)
            label.set_xalign(0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.set_max_width_chars(60)
            label.get_style_context().add_class("item-text")
            if item["is_pinned"]:
                label.get_style_context().add_class("pinned-text")

        hbox.pack_start(label, True, True, 0)

        # Botão de fixar/desafixar
        pin_icon = "🔒" if item["is_pinned"] else "📌"
        btn_pin = Gtk.Button(label=pin_icon)
        btn_pin.set_relief(Gtk.ReliefStyle.NONE)
        btn_pin.set_tooltip_text("Fixar" if not item["is_pinned"] else "Desafixar")
        btn_pin.connect("clicked", self._on_pin_clicked, item["id"])
        btn_pin.set_opacity(0.5)
        hbox.pack_end(btn_pin, False, False, 0)

        # Botão de excluir
        btn_del = Gtk.Button(label="✕")
        btn_del.set_relief(Gtk.ReliefStyle.NONE)
        btn_del.set_tooltip_text("Excluir este item")
        btn_del.connect("clicked", self._on_delete_item_clicked, item["id"])
        btn_del.set_opacity(0.5)
        hbox.pack_end(btn_del, False, False, 0)

        return row

    # ------------------------------------------------------------------ #
    # Eventos                                                              #
    # ------------------------------------------------------------------ #

    def _on_row_activated(self, listbox, row):
        """O usuário clicou num item — copia para o clipboard, fecha a janela e cola."""
        if not hasattr(row, "item_content"):
            return

        if row.item_type == "image":
            write_image_to_clipboard(row.item_content)
        else:
            write_to_clipboard(row.item_content)

        database.add_item(row.item_content, row.item_type)
        self.hide()

        if self._auto_paste:
            GLib.timeout_add(10, self._do_auto_paste)

    def _do_auto_paste(self):
        try_auto_paste(self._paste_key)
        return False  # Não repetir

    def _on_search_changed(self, entry):
        self.refresh_list(search_query=entry.get_text())

    def _on_pin_clicked(self, button, item_id):
        database.toggle_pin(item_id)
        self.refresh_list()

    def _on_delete_item_clicked(self, button, item_id):
        database.delete_item(item_id)
        self.refresh_list()

    def _on_clear_clicked(self, button):
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text="Limpar histórico?",
        )
        dialog.format_secondary_text(
            "Todos os itens não-fixados serão removidos. Esta ação não pode ser desfeita."
        )
        response = dialog.run()
        dialog.destroy()
        if response == Gtk.ResponseType.YES:
            database.clear_unpinned()
            self.refresh_list()

    def _on_delete(self, window, event):
        """Esconde a janela em vez de fechar o app."""
        self.hide()
        return True  # Impede o destroy

    def _on_key_press(self, window, event):
        """Atalhos de teclado dentro da janela."""
        key = event.keyval

        if key == Gdk.KEY_Escape:
            self.hide()
            return True

        if key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            row = self._listbox.get_selected_row()
            if row and hasattr(row, "item_content"):
                if row.item_type == "image":
                    write_image_to_clipboard(row.item_content)
                else:
                    write_to_clipboard(row.item_content)
                database.add_item(row.item_content, row.item_type)
                self.hide()
                if self._auto_paste:
                    GLib.timeout_add(10, self._do_auto_paste)
            return True

        # Setas movem a seleção para cima/baixo
        if key == Gdk.KEY_Down:
            self._move_selection(1)
            return True
        if key == Gdk.KEY_Up:
            self._move_selection(-1)
            return True

        return False

    def _move_selection(self, direction: int):
        """Move a seleção na lista (direction: +1 = baixo, -1 = cima)."""
        rows = [r for r in self._listbox.get_children() if r.get_selectable()]
        if not rows:
            return
        selected = self._listbox.get_selected_row()
        if selected is None:
            self._listbox.select_row(rows[0] if direction > 0 else rows[-1])
        else:
            try:
                idx = rows.index(selected)
                new_idx = max(0, min(len(rows) - 1, idx + direction))
                self._listbox.select_row(rows[new_idx])
            except ValueError:
                pass

    # ------------------------------------------------------------------ #
    # Mostrar/esconder                                                     #
    # ------------------------------------------------------------------ #

    def toggle(self, auto_paste: bool = True):
        """Alterna visibilidade da janela."""
        if self.get_visible():
            self.hide()
        else:
            self._auto_paste = auto_paste
            # Detecta o app em foco ANTES de mostrar a janela (enquanto o foco ainda é do app anterior)
            self._paste_key = get_paste_key(get_focused_app_class()) if auto_paste else "ctrl+v"
            self._search.set_text("")
            self.refresh_list()
            self._position_near_cursor()
            self.show_all()
            self._present_with_timestamp()
            GLib.timeout_add(50, self._focus_search)

    def _present_with_timestamp(self):
        """Traz a janela ao foco com timestamp X11 válido, contornando o focus-stealing prevention do GNOME."""
        gdk_win = self.get_window()
        if _GDKX11_AVAILABLE and gdk_win is not None:
            try:
                ts = GdkX11.x11_get_server_time(gdk_win)
                self.present_with_time(ts)
                return
            except Exception:
                pass
        self.present()

    def _position_near_cursor(self):
        """
        Posiciona a janela perto do cursor do mouse.
        No Wayland, lê a posição via GDK antes de mostrar a janela.
        """
        display = Gdk.Display.get_default()
        seat = display.get_default_seat()
        pointer = seat.get_pointer()

        # get_position retorna (screen, x, y) no GTK3
        screen, cx, cy = pointer.get_position()

        win_w, win_h = self.get_default_size()

        # Descobre o tamanho do monitor atual para não sair da tela
        monitor = display.get_monitor_at_point(cx, cy)
        if monitor:
            geom = monitor.get_geometry()
            mx, my = geom.x, geom.y
            mw, mh = geom.width, geom.height
        else:
            mx, my, mw, mh = 0, 0, 1920, 1080

        # Posiciona um pouco abaixo e à esquerda do cursor (como Win+V)
        x = cx - win_w // 2
        y = cy + 20

        # Mantém dentro dos limites do monitor
        x = max(mx + 8, min(x, mx + mw - win_w - 8))
        y = max(my + 8, min(y, my + mh - win_h - 8))

        self.move(x, y)

    def _focus_search(self):
        self._search.grab_focus()
        return False
