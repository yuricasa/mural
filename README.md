# Aviso

Esta aplicação foi criada usando o Claude Code. Por mais que meus conhecimentos em Python existam (em algum lugar), eles estão longe de ser o suficiente para criar algo assim com o tempo que eu disponho no meu dia a dia. O código deve estar cheio de aberrações. Bugs são esperados. Não faço ideia dos ambientes em que isso funcionará. Mas, com sorte, o script de instalação fará a mágica. Boa sorte.

# Clipboard Manager

Gerenciador de área de transferência para Ubuntu, inspirado no `Win+V` do Windows.
Desenvolvido em Python com GTK3, compatível com GNOME/Wayland.

---

## Funcionalidades

- **Histórico persistente** — itens copiados são salvos e sobrevivem a reinicializações
- **Texto e imagens** — captura texto, capturas de tela e imagens copiadas
- **Busca** — filtra o histórico em tempo real enquanto você digita
- **Fixar itens** — itens fixados ficam sempre no topo e não são removidos ao limpar
- **Auto-paste** — ao selecionar um item, o conteúdo é colado automaticamente na janela em foco (apps XWayland e Wayland nativos)
- **Atalho de teclado** — `Super+V` abre e fecha a janela perto do cursor
- **Ícone na bandeja** — acesso rápido pelo ícone no painel do sistema
- **Início automático** — inicia com o sistema após a instalação

---

## Requisitos

- Ubuntu 24.04 ou mais recente com GNOME/Wayland
- Python 3.10+

Os demais requisitos são instalados automaticamente pelo `install.sh`.

---

## Instalação

```bash
git clone https://github.com/yuricasa/mural
cd mural
bash install.sh
```

O instalador irá:
1. Instalar os pacotes do sistema necessários (`ydotool`, `ydotoold`, `libnotify-bin` etc.)
2. Configurar permissão de acesso ao `/dev/uinput` e iniciar o daemon `ydotoold` para o auto-paste funcionar
3. Criar a entrada no launcher do GNOME
4. Configurar o início automático com o login
5. Habilitar a detecção de janela em foco no GNOME Shell
6. Registrar o atalho `Super+V`

Após a instalação, **faça logout e login** para o início automático entrar em vigor.
Para usar imediatamente sem reiniciar a sessão:

```bash
python3 main.py &
```

---

## Uso

| Ação | Como fazer |
|---|---|
| Abrir / fechar | `Super+V` |
| Selecionar item | Clique ou `Enter` |
| Navegar na lista | `↑` `↓` |
| Buscar | Digite na barra de busca |
| Fixar item | Botão 📌 na linha |
| Excluir item | Botão ✕ na linha |
| Limpar histórico | Botão "Limpar" no rodapé |
| Fechar sem selecionar | `Escape` ou `X` da janela |

**Auto-paste:** ao clicar num item, a janela fecha e o conteúdo é colado diretamente na janela que estava em foco antes. O app detecta automaticamente emuladores de terminal e usa `Ctrl+Shift+V`; para demais apps, usa `Ctrl+V`. Se a detecção falhar, use o atalho manualmente.

---

## Estrutura do projeto

```
mural/
├── main.py                          # Ponto de entrada
├── install.sh                       # Instalador
├── clipboard_manager/
│   ├── app.py                       # Conecta todos os componentes
│   ├── window.py                    # Janela principal (GTK)
│   ├── monitor.py                   # Monitoramento do clipboard
│   ├── database.py                  # Histórico (SQLite)
│   ├── tray.py                      # Ícone na bandeja
│   └── hotkey.py                    # Atalho de teclado (SIGUSR1)
├── data/
│   └── style.css                    # Estilo visual
└── scripts/
    └── toggle-clipboard.sh          # Script chamado pelo Super+V
```

**Dados do usuário** (criados automaticamente, não versionados):

```
~/.local/share/clipboard-manager/
├── clipboard.db                     # Banco de dados SQLite
├── config.json                      # Configurações
└── images/                          # Imagens capturadas (PNG)
```

---

## Como funciona

**Monitoramento:** o app roda com `GDK_BACKEND=x11` (via XWayland), o que permite receber notificações de mudança de clipboard pelo protocolo XFixes independentemente de qual janela está em foco — comportamento impossível no Wayland nativo, que só entrega eventos a clientes em foco. A cada mudança detectada pelo sinal `owner-change` do GTK (ou por um timer de 150 ms como fallback), a aplicação consulta o conteúdo e salva texto ou imagem no banco de dados.

**Atalho de teclado:** o GNOME executa `toggle-clipboard.sh` ao pressionar `Super+V`. O script envia o sinal `SIGUSR1` ao processo do app, que responde abrindo ou fechando a janela.

**Auto-paste:** ao fechar a janela com um item selecionado, o app injeta `Ctrl+V` diretamente no kernel via `/dev/uinput` usando um dispositivo de teclado virtual mantido aberto durante toda a execução. Isso elimina o overhead de criar processos externos a cada colagem, tornando o paste praticamente instantâneo. Como fallback, tenta `ydotool` (requer o daemon `ydotoold` em execução) e `xdotool` (apps XWayland); se nenhum funcionar, exibe uma notificação pedindo `Ctrl+V` manual.

---

## Limitações conhecidas

- **Auto-paste em terminais** — o app detecta automaticamente emuladores de terminal e usa `Ctrl+Shift+V`. Se a detecção falhar (ex.: terminal Wayland nativo sem `development-tools` habilitado), o paste não funcionará; use `Ctrl+Shift+V` manualmente nesses casos
- **Atalho global** depende do GNOME — não funciona em outras interfaces como KDE ou i3
- Itens de texto muito longos (acima de 10.000 caracteres) são truncados ao serem salvos

---

## Desinstalar

```bash
rm ~/.local/share/applications/clipboard-manager.desktop
rm ~/.config/autostart/clipboard-manager.desktop
gsettings set org.gnome.settings-daemon.plugins.media-keys custom-keybindings "@as []"
gsettings reset org.gnome.shell.keybindings toggle-message-tray
systemctl --user disable --now ydotoold.service 2>/dev/null || true
rm -rf ~/.local/share/clipboard-manager
# Por fim, delete o diretório onde você clonou o repositório
```

