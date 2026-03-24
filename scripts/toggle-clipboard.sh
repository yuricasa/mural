#!/bin/bash
# Script de atalho para mostrar/esconder o gerenciador de clipboard.
# Registre este script como atalho de teclado no GNOME:
#   Configurações > Teclado > Atalhos Personalizados > "+"
#   Nome: Toggle Clipboard
#   Comando: /home/SEUUSUARIO/clipboard-manager/scripts/toggle-clipboard.sh
#   Tecla: Super+V

pkill -SIGUSR1 -f "python3.*main.py"
