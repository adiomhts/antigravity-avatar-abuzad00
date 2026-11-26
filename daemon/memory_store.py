#!/usr/bin/env python3
"""Dual SQLite memory store: Avatar facts/chats + Antigravity session index + token meter."""

import datetime
import json
from pathlib import Path
import sqlite3
import time
import uuid
from typing import Any, Dict, List, Optional


class MemoryStore:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "memory.db"
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()
        self.current_chat_id = self._ensure_active_avatar_chat()
        self.export_ui_caches()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL UNIQUE,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS avatar_chats (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                rolling_summary TEXT NOT NULL DEFAULT '',
                updated_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS avatar_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at REAL NOT NULL,
                FOREIGN KEY(chat_id) REFERENCES avatar_chats(id)
            );

            CREATE TABLE IF NOT EXISTS antigravity_sessions (
                conversation_id TEXT PRIMARY KEY,
                surface TEXT NOT NULL DEFAULT 'app',
                workspace_path TEXT NOT NULL DEFAULT '',
                last_user_input TEXT NOT NULL DEFAULT '',
                last_status TEXT NOT NULL DEFAULT 'active',
                updated_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS token_usage (
                day TEXT PRIMARY KEY,
                prompt_tokens INTEGER NOT NULL DEFAULT 0,
                output_tokens INTEGER NOT NULL DEFAULT 0,
                zero_token_hits INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        self.conn.commit()

    def _ensure_active_avatar_chat(self) -> str:
        row = self.conn.execute(
            "SELECT id FROM avatar_chats ORDER BY updated_at DESC LIMIT 1"
        ).fetchone()
        if row:
            return row["id"]
        return self.create_avatar_chat("Первый разговор")

    def create_avatar_chat(self, title: str = "Новый чат") -> str:
        cid = str(uuid.uuid4())[:8]
        now = time.time()
        self.conn.execute(
            "INSERT INTO avatar_chats(id, title, rolling_summary, updated_at) VALUES (?, ?, '', ?)",
            (cid, title[:80], now),
        )
        self.conn.commit()
        self.current_chat_id = cid
        self.export_ui_caches()
        return cid

    def add_fact(self, content: str) -> bool:
        clean = (content or "").strip()
        if not clean or len(clean) < 3:
            return False
        try:
            self.conn.execute(
                "INSERT OR IGNORE INTO facts(content, created_at) VALUES (?, ?)",
                (clean[:220], time.time()),
            )
            self.conn.commit()
            return True
        except Exception:
            return False

    def get_facts(self, limit: int = 8) -> List[str]:
        rows = self.conn.execute(
            "SELECT content FROM facts ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [r["content"] for r in rows]

    def append_message(self, role: str, content: str, chat_id: Optional[str] = None) -> None:
        cid = chat_id or self.current_chat_id
        now = time.time()
        self.conn.execute(
            "INSERT INTO avatar_messages(chat_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (cid, role, content[:1000], now),
        )
        # Update title from first user message if still default
        if role == "user":
            row = self.conn.execute("SELECT title, rolling_summary FROM avatar_chats WHERE id = ?", (cid,)).fetchone()
            if row and row["title"] in ("Первый разговор", "Новый чат"):
                self.conn.execute(
                    "UPDATE avatar_chats SET title = ?, updated_at = ? WHERE id = ?",
                    (content.strip()[:64], now, cid),
                )
            else:
                self.conn.execute("UPDATE avatar_chats SET updated_at = ? WHERE id = ?", (now, cid))
            # Maintain ultra-compact 0-token rolling summary from recent turns
            self._refresh_rolling_summary(cid)
        else:
            self.conn.execute("UPDATE avatar_chats SET updated_at = ? WHERE id = ?", (now, cid))
        self.conn.commit()
        self.export_ui_caches()

    def _refresh_rolling_summary(self, chat_id: str) -> None:
        rows = self.conn.execute(
            "SELECT role, content FROM avatar_messages WHERE chat_id = ? ORDER BY id DESC LIMIT 6",
            (chat_id,),
        ).fetchall()
        user_topics = [r["content"].strip()[:70] for r in reversed(rows) if r["role"] == "user"]
        summary = " → ".join(user_topics[-3:])[:240]
        self.conn.execute(
            "UPDATE avatar_chats SET rolling_summary = ? WHERE id = ?",
            (summary, chat_id),
        )

    def get_recent_messages(self, limit: int = 4, chat_id: Optional[str] = None) -> List[Dict[str, str]]:
        cid = chat_id or self.current_chat_id
        rows = self.conn.execute(
            "SELECT role, content FROM avatar_messages WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
            (cid, limit),
        ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    def get_chat_summary(self, chat_id: Optional[str] = None) -> str:
        cid = chat_id or self.current_chat_id
        row = self.conn.execute("SELECT rolling_summary FROM avatar_chats WHERE id = ?", (cid,)).fetchone()
        return row["rolling_summary"] if row else ""

    def upsert_antigravity_session(
        self,
        conversation_id: str,
        workspace_path: str = "",
        last_user_input: str = "",
        surface: str = "app",
        status: str = "active",
    ) -> None:
        if not conversation_id:
            return
        now = time.time()
        self.conn.execute(
            """
            INSERT INTO antigravity_sessions(conversation_id, surface, workspace_path, last_user_input, last_status, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(conversation_id) DO UPDATE SET
                surface = excluded.surface,
                workspace_path = CASE WHEN excluded.workspace_path != '' THEN excluded.workspace_path ELSE workspace_path END,
                last_user_input = CASE WHEN excluded.last_user_input != '' THEN excluded.last_user_input ELSE last_user_input END,
                last_status = excluded.last_status,
                updated_at = excluded.updated_at
            """,
            (conversation_id, surface, workspace_path, last_user_input[:240], status, now),
        )
        self.conn.commit()
        self.export_ui_caches()

    def scan_local_antigravity_brains(self) -> None:
        """Zero-token discovery of Antigravity App brain folders on disk."""
        brain_root = Path.home() / ".gemini" / "antigravity" / "brain"
        if not brain_root.exists():
            return
        try:
            for d in sorted(brain_root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)[:10]:
                if not d.is_dir():
                    continue
                cid = d.name
                row = self.conn.execute(
                    "SELECT conversation_id FROM antigravity_sessions WHERE conversation_id = ?", (cid,)
                ).fetchone()
                if row:
                    continue
                mtime = d.stat().st_mtime
                self.conn.execute(
                    """
                    INSERT OR IGNORE INTO antigravity_sessions(conversation_id, surface, workspace_path, last_user_input, last_status, updated_at)
                    VALUES (?, 'app', '', ?, 'indexed', ?)
                    """,
                    (cid, f"Сессия Antigravity {cid[:8]}", mtime),
                )
            self.conn.commit()
        except Exception:
            pass

    def list_recent_sessions(self, limit: int = 6) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for r in self.conn.execute(
            "SELECT id, title, rolling_summary, updated_at FROM avatar_chats ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall():
            results.append(
                {
                    "id": r["id"],
                    "source": "avatar",
                    "title": r["title"],
                    "summary": r["rolling_summary"],
                    "updated_at": r["updated_at"],
                }
            )
        for r in self.conn.execute(
            "SELECT conversation_id, surface, workspace_path, last_user_input, updated_at FROM antigravity_sessions ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall():
            label = r["last_user_input"] or Path(r["workspace_path"]).name or r["conversation_id"][:8]
            results.append(
                {
                    "id": r["conversation_id"],
                    "source": r["surface"],
                    "workspace": r["workspace_path"],
                    "title": label[:60],
                    "summary": r["last_user_input"],
                    "updated_at": r["updated_at"],
                }
            )
        results.sort(key=lambda x: x["updated_at"], reverse=True)
        return results[:limit]

    def get_last_antigravity_session(self) -> Optional[Dict[str, Any]]:
        row = self.conn.execute(
            "SELECT conversation_id, surface, workspace_path, last_user_input, updated_at FROM antigravity_sessions ORDER BY updated_at DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    def record_tokens(self, prompt_tokens: int = 0, output_tokens: int = 0, zero_token_hit: bool = False) -> None:
        day = datetime.date.today().isoformat()
        self.conn.execute(
            """
            INSERT INTO token_usage(day, prompt_tokens, output_tokens, zero_token_hits)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(day) DO UPDATE SET
                prompt_tokens = prompt_tokens + excluded.prompt_tokens,
                output_tokens = output_tokens + excluded.output_tokens,
                zero_token_hits = zero_token_hits + excluded.zero_token_hits
            """,
            (day, int(prompt_tokens), int(output_tokens), 1 if zero_token_hit else 0),
        )
        self.conn.commit()
        self.export_ui_caches()

    def get_today_stats(self) -> Dict[str, int]:
        day = datetime.date.today().isoformat()
        row = self.conn.execute(
            "SELECT prompt_tokens, output_tokens, zero_token_hits FROM token_usage WHERE day = ?",
            (day,),
        ).fetchone()
        if not row:
            return {"today_tokens": 0, "prompt_tokens": 0, "output_tokens": 0, "zero_token_hits": 0}
        return {
            "today_tokens": row["prompt_tokens"] + row["output_tokens"],
            "prompt_tokens": row["prompt_tokens"],
            "output_tokens": row["output_tokens"],
            "zero_token_hits": row["zero_token_hits"],
        }

    def export_ui_caches(self) -> None:
        """Write lightweight JSON caches read asynchronously by GNOME Shell UI."""
        try:
            (self.data_dir / "recent_sessions.json").write_text(
                json.dumps(self.list_recent_sessions(6), ensure_ascii=False),
                encoding="utf-8",
            )
            (self.data_dir / "stats.json").write_text(
                json.dumps(self.get_today_stats(), ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass
