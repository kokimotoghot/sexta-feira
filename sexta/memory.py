"""Memoria em camadas em SQLite (data/sexta.db).

- fatos/perfil/preferencia: o que a Sexta sabe sobre o usuario (remember/recall)
- episodios: historico de conversa por sessao
- lembretes: tarefas com hora para avisar
"""

from __future__ import annotations

import sqlite3
import time
from contextlib import closing

from . import config


def _db() -> sqlite3.Connection:
    path = config.DATA / "sexta.db"
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS facts ("
        " id INTEGER PRIMARY KEY, ts REAL, layer TEXT DEFAULT 'fato',"
        " text TEXT, tags TEXT DEFAULT '')"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS episodes ("
        " id INTEGER PRIMARY KEY, ts REAL, session TEXT, role TEXT, text TEXT)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS reminders ("
        " id INTEGER PRIMARY KEY, ts REAL, due REAL, text TEXT,"
        " done INTEGER DEFAULT 0, notified INTEGER DEFAULT 0)"
    )
    return conn


# ---------------------------------------------------------------- fatos
def remember(text: str, layer: str = "fato", tags: str = "") -> str:
    text = text.strip()
    if not text:
        return "Nada para memorizar."
    with closing(_db()) as conn, conn:
        conn.execute(
            "INSERT INTO facts (ts, layer, text, tags) VALUES (?, ?, ?, ?)",
            (time.time(), layer.strip() or "fato", text, tags.strip()),
        )
    return "Memorizado."


def recall(query: str = "", limit: int = 12, layer: str = "") -> str:
    rows = recall_list(query=query, limit=limit, layer=layer)
    return "\n".join(f"[{r['layer']}] {r['text']}" for r in rows) if rows else "(nada na memoria)"


def recall_list(query: str = "", limit: int = 12, layer: str = "") -> list[dict]:
    sql = "SELECT layer, text, tags, ts FROM facts WHERE 1=1"
    args: list = []
    if query:
        sql += " AND (text LIKE ? OR tags LIKE ?)"
        args += [f"%{query}%", f"%{query}%"]
    if layer:
        sql += " AND layer = ?"
        args.append(layer)
    sql += " ORDER BY ts DESC LIMIT ?"
    args.append(limit)
    with closing(_db()) as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def profile_context(limit: int = 20) -> str:
    """Fatos de perfil/preferencia para injetar no prompt do orquestrador."""
    with closing(_db()) as conn:
        rows = conn.execute(
            "SELECT layer, text FROM facts WHERE layer IN ('perfil', 'preferencia')"
            " ORDER BY ts DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return "\n".join(f"- [{r['layer']}] {r['text']}" for r in rows)


# ---------------------------------------------------------------- episodios
def add_episode(session: str, role: str, text: str) -> None:
    with closing(_db()) as conn, conn:
        conn.execute(
            "INSERT INTO episodes (ts, session, role, text) VALUES (?, ?, ?, ?)",
            (time.time(), session or "default", role, text),
        )


def recent_episodes(session: str, limit: int = 10) -> list[dict]:
    with closing(_db()) as conn:
        rows = conn.execute(
            "SELECT role, text, ts FROM episodes WHERE session = ? ORDER BY id DESC LIMIT ?",
            (session or "default", limit),
        ).fetchall()
    return [dict(r) for r in reversed(rows)]


# ---------------------------------------------------------------- lembretes
def add_reminder(text: str, due: float) -> int:
    with closing(_db()) as conn, conn:
        cur = conn.execute(
            "INSERT INTO reminders (ts, due, text) VALUES (?, ?, ?)",
            (time.time(), due, text.strip()),
        )
        return int(cur.lastrowid)


def due_reminders(now: float | None = None) -> list[dict]:
    now = now if now is not None else time.time()
    with closing(_db()) as conn:
        rows = conn.execute(
            "SELECT id, due, text FROM reminders WHERE done = 0 AND notified = 0 AND due <= ?"
            " ORDER BY due",
            (now,),
        ).fetchall()
    return [dict(r) for r in rows]


def mark_reminder_notified(rid: int) -> None:
    with closing(_db()) as conn, conn:
        conn.execute("UPDATE reminders SET notified = 1 WHERE id = ?", (rid,))


def list_reminders(include_done: bool = False) -> list[dict]:
    sql = "SELECT id, due, text, done FROM reminders"
    if not include_done:
        sql += " WHERE done = 0"
    sql += " ORDER BY due"
    with closing(_db()) as conn:
        rows = conn.execute(sql).fetchall()
    return [dict(r) for r in rows]


def cancel_reminder(rid: int) -> bool:
    with closing(_db()) as conn, conn:
        cur = conn.execute("UPDATE reminders SET done = 1 WHERE id = ? AND done = 0", (rid,))
        return cur.rowcount > 0
