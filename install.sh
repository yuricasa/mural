#!/bin/bash
# Instalador do Gerenciador de Clipboard
# Execute uma vez: bash install.sh

set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USER_HOME="$HOME"

echo "=== Instalando Gerenciador de Clipboard ==="
echo ""

# 1. Instala pacotes necessários
echo "[1/5] Instalando pacotes do sistema..."
sudo apt install -y \
    gir1.2-ayatanaappindicator3-0.1 \
    wl-clipboard \
    python3-pil \
    python3-gi \
    python3-gi-cairo \
    gir1.2-gtk-3.0 \
    xdotool \
    ydotool \
    libnotify-bin \
    2>/dev/null

echo "      Pacotes instalados OK"

# 2. Configura auto-paste Wayland (/dev/uinput e ydotoold)
echo "[2/5] Configurando auto-paste Wayland..."

# Garante que o usuário tem permissão ao /dev/uinput (VirtualKeyboard e ydotool)
if groups "$USER" | grep -qw input; then
    echo "      Usuário já está no grupo input"
elif getfacl /dev/uinput 2>/dev/null | grep -q "user:$USER:rw"; then
    echo "      Acesso ao /dev/uinput já configurado via ACL"
else
    sudo usermod -aG input "$USER"
    echo "      Usuário adicionado ao grupo input (efetivo após logout/login)"
fi

# Instala e habilita o daemon do ydotool (obrigatório a partir do ydotool 1.x / Ubuntu 24.04+)
if sudo apt install -y ydotoold 2>/dev/null; then
    systemctl --user enable --now ydotoold.service 2>/dev/null && \
        echo "      ydotoold habilitado OK" || \
        echo "      ydotoold instalado (será iniciado no próximo login)"
else
    echo "      ydotoold não disponível nesta versão do Ubuntu — auto-paste via /dev/uinput apenas"
fi

# 3. Cria a entrada .desktop para o app aparecer nos aplicativos
echo "[3/5] Criando entrada de aplicativo..."
mkdir -p "$USER_HOME/.local/share/applications"
cat > "$USER_HOME/.local/share/applications/clipboard-manager.desktop" << EOF
[Desktop Entry]
Name=Gerenciador de Clipboard
Comment=Histórico da área de transferência
Exec=env GDK_BACKEND=x11 /usr/bin/python3 $PROJECT_DIR/main.py
Icon=edit-paste
Type=Application
Categories=Utility;
StartupNotify=false
NoDisplay=false
EOF
echo "      Entrada .desktop criada OK"

# 4. Cria entrada de inicialização automática
echo "[4/5] Configurando início automático..."
mkdir -p "$USER_HOME/.config/autostart"
cat > "$USER_HOME/.config/autostart/clipboard-manager.desktop" << EOF
[Desktop Entry]
Name=Gerenciador de Clipboard
Comment=Inicia com o sistema
Exec=/usr/bin/python3 $PROJECT_DIR/main.py
Icon=edit-paste
Type=Application
Hidden=false
NoDisplay=false
X-GNOME-Autostart-enabled=true
EOF
echo "      Início automático configurado OK"

# 5. Habilita Shell.Eval no GNOME Shell (necessário para detecção de janela em foco)
echo "[5/5] Habilitando detecção de janela em foco..."
gsettings set org.gnome.shell development-tools true
echo "      OK"

# 6. Registra o atalho de teclado Super+V no GNOME
echo "[6/6] Registrando atalho de teclado Super+V..."
SCRIPT_PATH="$PROJECT_DIR/scripts/toggle-clipboard.sh"
chmod +x "$SCRIPT_PATH"

# Remove o Super+V nativo do GNOME (abre painel de notificações por padrão)
gsettings set org.gnome.shell.keybindings toggle-message-tray "[]"
echo "      Atalho nativo Super+V (notificações) removido"

# Verifica atalhos personalizados existentes e adiciona sem sobrescrever
EXISTING=$(gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings 2>/dev/null || echo "@as []")

# Se já tem o nosso atalho registrado, pula
if echo "$EXISTING" | grep -q "custom-clipboard"; then
    echo "      Atalho já registrado"
else
    BASE="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings"
    KEY="$BASE/custom-clipboard/"

    # Adiciona ao array existente
    if [ "$EXISTING" = "@as []" ] || [ "$EXISTING" = "[]" ]; then
        NEW_LIST="['$KEY']"
    else
        # Insere antes do último ']'
        NEW_LIST="${EXISTING%]*}, '$KEY']"
    fi

    gsettings set org.gnome.settings-daemon.plugins.media-keys custom-keybindings "$NEW_LIST"
    gsettings set "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$KEY" name "Toggle Clipboard"
    gsettings set "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$KEY" command "$SCRIPT_PATH"
    gsettings set "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$KEY" binding "<Super>v"
    echo "      Atalho Super+V registrado OK"
fi

echo ""
echo "=== Instalação concluída! ==="
echo ""
echo "Para iniciar agora: python3 $PROJECT_DIR/main.py"
echo "Na próxima sessão o app inicia automaticamente."
echo ""
echo "Atalho de teclado: Super+V  (abre/fecha o histórico)"
echo ""
echo "Auto-paste:"
echo "  - Apps XWayland (VS Code, Firefox, etc.): funciona imediatamente"
echo "  - Apps Wayland nativos: faça logout e login para ativar o ydotool"
echo ""
