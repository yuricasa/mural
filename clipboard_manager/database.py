import sqlite3
import json
import os
from pathlib import Path
from datetime import datetime

# Onde ficam os dados do usuário
DATA_DIR = Path.home() / ".local" / "share" / "clipboard-manager"
DB_PATH = DATA_DIR / "clipboard.db"
CONFIG_PATH = DATA_DIR / "config.json"

DEFAULT_CONFIG = {
    "max_items": 500,
    "start_on_login": True,
    "window_width": 420,
    "window_height": 580,
}


def _get_connection():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def initialize():
    """Cria as tabelas do banco de dados se ainda não existirem."""
    conn = _get_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            content     TEXT    NOT NULL,
            content_type TEXT   NOT NULL DEFAULT 'text',
            created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
            last_used   TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
            use_count   INTEGER NOT NULL DEFAULT 1,
            is_pinned   INTEGER NOT NULL DEFAULT 0,
            UNIQUE(content)
        )
    """)
    conn.commit()
    conn.close()


def add_item(content: str, content_type: str = "text") -> bool:
    """
    Adiciona um item ao histórico.
    Se o item já existir, atualiza a data e incrementa o contador.
    Retorna True se foi adicionado/atualizado, False se estava vazio.
    """
    content = content.strip()
    if not content:
        return False

    # Trunca itens muito longos (ex: arquivo inteiro copiado)
    if len(content) > 10_000:
        content = content[:10_000]

    conn = _get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM items WHERE content = ?", (content,)
        ).fetchone()

        if existing:
            conn.execute(
                "UPDATE items SET last_used = datetime('now', 'localtime'), use_count = use_count + 1 WHERE id = ?",
                (existing["id"],)
            )
        else:
            conn.execute(
                "INSERT INTO items (content, content_type) VALUES (?, ?)",
                (content, content_type)
            )
        conn.commit()
        return True
    finally:
        conn.close()


def get_items(limit: int = 200, search_query: str = None) -> list:
    """
    Retorna itens do histórico.
    Itens fixados aparecem primeiro, depois os mais recentes.
    Se search_query for fornecido, filtra por texto.
    """
    conn = _get_connection()
    try:
        if search_query and search_query.strip():
            rows = conn.execute(
                """
                SELECT * FROM items
                WHERE content LIKE ?
                ORDER BY is_pinned DESC, last_used DESC
                LIMIT ?
                """,
                (f"%{search_query.strip()}%", limit)
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM items
                ORDER BY is_pinned DESC, last_used DESC
                LIMIT ?
                """,
                (limit,)
            ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def delete_item(item_id: int):
    """Remove um item específico do histórico (e o arquivo se for imagem)."""
    conn = _get_connection()
    try:
        row = conn.execute(
            "SELECT content, content_type FROM items WHERE id = ?", (item_id,)
        ).fetchone()
        if row and row["content_type"] == "image":
            try:
                os.remove(row["content"])
            except Exception:
                pass
        conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        conn.commit()
    finally:
        conn.close()


def toggle_pin(item_id: int) -> bool:
    """
    Alterna o estado de fixado de um item.
    Retorna True se agora está fixado, False se foi desfixado.
    """
    conn = _get_connection()
    try:
        row = conn.execute("SELECT is_pinned FROM items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            return False
        new_state = 0 if row["is_pinned"] else 1
        conn.execute("UPDATE items SET is_pinned = ? WHERE id = ?", (new_state, item_id))
        conn.commit()
        return bool(new_state)
    finally:
        conn.close()


def clear_unpinned():
    """Remove todos os itens não-fixados do histórico (e arquivos de imagem)."""
    conn = _get_connection()
    try:
        rows = conn.execute(
            "SELECT content FROM items WHERE is_pinned = 0 AND content_type = 'image'"
        ).fetchall()
        for row in rows:
            try:
                os.remove(row["content"])
            except Exception:
                pass
        conn.execute("DELETE FROM items WHERE is_pinned = 0")
        conn.commit()
    finally:
        conn.close()


def get_item_count() -> int:
    """Retorna quantos itens estão no histórico."""
    conn = _get_connection()
    try:
        row = conn.execute("SELECT COUNT(*) as total FROM items").fetchone()
        return row["total"]
    finally:
        conn.close()


def enforce_limit():
    """
    Remove os itens mais antigos (não-fixados) se o histórico
    ultrapassar o limite configurado em max_items.
    """
    config = load_config()
    max_items = config.get("max_items", 500)
    conn = _get_connection()
    try:
        count = conn.execute("SELECT COUNT(*) as total FROM items WHERE is_pinned = 0").fetchone()["total"]
        if count > max_items:
            to_delete = count - max_items
            conn.execute(
                """
                DELETE FROM items WHERE id IN (
                    SELECT id FROM items WHERE is_pinned = 0
                    ORDER BY last_used ASC LIMIT ?
                )
                """,
                (to_delete,)
            )
            conn.commit()
    finally:
        conn.close()


# --- Configurações ---

def load_config() -> dict:
    """Carrega as configurações do usuário (ou retorna os padrões)."""
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r") as f:
                saved = json.load(f)
            config = DEFAULT_CONFIG.copy()
            config.update(saved)
            return config
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()


def save_config(config: dict):
    """Salva as configurações do usuário."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)
