#!/usr/bin/env python3
"""
Gerenciador de Área de Transferência
Clone do Win+V para Ubuntu/Wayland

Uso: python3 main.py
"""
import sys
import os

# Força o backend X11 (via XWayland) para que o GTK receba notificações de
# clipboard via XFixes independente de foco — o modelo Wayland nativo só entrega
# wl_data_device::selection a clientes com superfície mapeada e em foco.
os.environ['GDK_BACKEND'] = 'x11'

# Garante que o diretório do projeto está no caminho de importação
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from clipboard_manager.app import ClipboardApp

if __name__ == "__main__":
    app = ClipboardApp()
    app.run()
