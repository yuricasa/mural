#!/usr/bin/env python3
"""
Gerenciador de Área de Transferência
Clone do Win+V para Ubuntu/Wayland

Uso: python3 main.py
"""
import sys
import os

# Garante que o diretório do projeto está no caminho de importação
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from clipboard_manager.app import ClipboardApp

if __name__ == "__main__":
    app = ClipboardApp()
    app.run()
