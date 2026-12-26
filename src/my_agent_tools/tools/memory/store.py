"""SQLite-backed persistent memory store with FTS5 full-text search and agent tools."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any

from my_agent_tools.core.base import Tool
from my_agent_tools.tools.memory.models import (
    DeleteMemoryInput,
    DeleteMemoryOutput,
    ListMemoriesInput,
    ListMemoriesOutput,
    MemoryItem,
    SaveMemoryInput,
    SaveMemoryOutput,
    SearchMemoryInput,
    SearchMemoryOutput,
)

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class MemoryStore:
    """Thread-safe SQLite memory store with FTS5 full-text search."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            if self._db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key TEXT UNIQUE,
                    content TEXT NOT NULL,
                    tags TEXT NOT NULL DEFAULT '[]',
                    tags_text TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                    key,
                    content,
                    tags_text,
                    content='memories',
                    content_rowid='id'
                )
                """
            )
            self._conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
                    INSERT INTO memories_fts(rowid, key, content, tags_text)
                    VALUES (new.id, COALESCE(new.key, ''), new.content, new.tags_text);
                END;
                """
            )
            self._conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
                    INSERT INTO memories_fts(memories_fts, rowid, key, content, tags_text)
                    VALUES ('delete', old.id, COALESCE(old.key, ''), old.content, old.tags_text);
                END;
                """
            )
            self._conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
                    INSERT INTO memories_fts(memories_fts, rowid, key, content, tags_text)
                    VALUES ('delete', old.id, COALESCE(old.key, ''), old.content, old.tags_text);
                    INSERT INTO memories_fts(rowid, key, content, tags_text)
                    VALUES (new.id, COALESCE(new.key, ''), new.content, new.tags_text);
                END;
                """
            )

    def save(
        self,
        content: str,
        *,
        key: str | None = None,
        tags: list[str] | None = None,
    ) -> SaveMemoryOutput:
        params = SaveMemoryInput(content=content, key=key, tags=tags or [])
        return self._save(params)

    def _save(self, params: SaveMemoryInput) -> SaveMemoryOutput:
        now = _utc_now_iso()
        tags_json = json.dumps(params.tags, ensure_ascii=False)
        tags_text = " ".join(params.tags)

        with self._lock, self._conn:
            if params.key is not None:
                existing = self._conn.execute(
                    "SELECT id FROM memories WHERE key = ?",
                    (params.key,),
                ).fetchone()
                if existing is not None:
                    self._conn.execute(
                        """
                        UPDATE memories
                        SET content = ?, tags = ?, tags_text = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (params.content, tags_json, tags_text, now, existing["id"]),
                    )
                    row = self._conn.execute(
                        "SELECT * FROM memories WHERE id = ?",
                        (existing["id"],),
                    ).fetchone()
                    return SaveMemoryOutput(memory=_row_to_item(row), created=False)

            cursor = self._conn.execute(
                """
                INSERT INTO memories(key, content, tags, tags_text, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (params.key, params.content, tags_json, tags_text, now, now),
            )
            row = self._conn.execute(
                "SELECT * FROM memories WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
            return SaveMemoryOutput(memory=_row_to_item(row), created=True)

    def search(
        self,
        query: str,
        *,
        tag: str | None = None,
        limit: int = 10,
    ) -> SearchMemoryOutput:
        params = SearchMemoryInput(query=query, tag=tag, limit=limit)
        return self._search(params)

    def _search(self, params: SearchMemoryInput) -> SearchMemoryOutput:
        fts_query = _build_fts_query(params.query)
        rows: list[sqlite3.Row] = []

        with self._lock:
            if fts_query:
                try:
                    rows = self._conn.execute(
                        """
                        SELECT m.*
                        FROM memories_fts f
                        JOIN memories m ON m.id = f.rowid
                        WHERE memories_fts MATCH ?
                        ORDER BY bm25(memories_fts), m.updated_at DESC
                        LIMIT ?
                        """,
                        (fts_query, params.limit * 3 if params.tag else params.limit),
                    ).fetchall()
                except sqlite3.OperationalError:
                    rows = []

            if not rows:
                like_pattern = f"%{params.query.lower()}%"
                rows = self._conn.execute(
                    """
                    SELECT * FROM memories
                    WHERE LOWER(content) LIKE ?
                       OR LOWER(COALESCE(key, '')) LIKE ?
                       OR LOWER(tags_text) LIKE ?
                    ORDER BY updated_at DESC, id DESC
                    LIMIT ?
                    """,
                    (
                        like_pattern,
                        like_pattern,
                        like_pattern,
                        params.limit * 3 if params.tag else params.limit,
                    ),
                ).fetchall()

        items = [_row_to_item(r) for r in rows]
        if params.tag is not None:
            items = [item for item in items if params.tag in item.tags]
        items = items[: params.limit]

        return SearchMemoryOutput(
            query=params.query,
            results=items,
            total_results=len(items),
        )

    def list(self, *, tag: str | None = None, limit: int = 20) -> ListMemoriesOutput:
        params = ListMemoriesInput(tag=tag, limit=limit)
        return self._list(params)

    def _list(self, params: ListMemoriesInput) -> ListMemoriesOutput:
        with self._lock:
            fetch_limit = params.limit * 5 if params.tag else params.limit
            rows = self._conn.execute(
                "SELECT * FROM memories ORDER BY updated_at DESC, id DESC LIMIT ?",
                (fetch_limit,),
            ).fetchall()

        items = [_row_to_item(r) for r in rows]
        if params.tag is not None:
            items = [item for item in items if params.tag in item.tags]
        items = items[: params.limit]

        return ListMemoriesOutput(memories=items, total_memories=len(items))

    def delete(
        self,
        *,
        memory_id: int | None = None,
        key: str | None = None,
    ) -> DeleteMemoryOutput:
        params = DeleteMemoryInput(memory_id=memory_id, key=key)
        return self._delete(params)

    def _delete(self, params: DeleteMemoryInput) -> DeleteMemoryOutput:
        with self._lock, self._conn:
            if params.memory_id is not None:
                row = self._conn.execute(
                    "SELECT id, key FROM memories WHERE id = ?",
                    (params.memory_id,),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT id, key FROM memories WHERE key = ?",
                    (params.key,),
                ).fetchone()

            if row is None:
                return DeleteMemoryOutput(
                    deleted=False,
                    memory_id=params.memory_id,
                    key=params.key,
                )

            self._conn.execute("DELETE FROM memories WHERE id = ?", (row["id"],))
            return DeleteMemoryOutput(
                deleted=True,
                memory_id=int(row["id"]),
                key=row["key"],
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> MemoryStore:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()


def _row_to_item(row: sqlite3.Row) -> MemoryItem:
    raw_tags = row["tags"]
    try:
        parsed_tags = json.loads(raw_tags) if raw_tags else []
    except json.JSONDecodeError:
        parsed_tags = []
    return MemoryItem(
        id=int(row["id"]),
        key=row["key"],
        content=str(row["content"]),
        tags=[str(t) for t in parsed_tags],
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _build_fts_query(query: str) -> str:
    tokens = _TOKEN_RE.findall(query)
    if not tokens:
        return ""
    return " OR ".join(f'"{token}"*' for token in tokens)


def create_save_memory_tool(store: MemoryStore) -> Tool[SaveMemoryInput, SaveMemoryOutput]:
    """Create a `save_memory` tool bound to `store`."""
    return Tool(
        name="save_memory",
        description=(
            "Store a fact, user preference, or note in persistent memory. "
            "Pass a unique `key` to update an existing memory in place."
        ),
        input_model=SaveMemoryInput,
        output_model=SaveMemoryOutput,
        handler=store._save,
        tags=("memory", "write"),
    )


def create_search_memory_tool(store: MemoryStore) -> Tool[SearchMemoryInput, SearchMemoryOutput]:
    """Create a `search_memory` tool bound to `store`."""
    return Tool(
        name="search_memory",
        description="Search stored memories by keywords and optional tag filter.",
        input_model=SearchMemoryInput,
        output_model=SearchMemoryOutput,
        handler=store._search,
        tags=("memory", "read", "search"),
    )


def create_list_memories_tool(store: MemoryStore) -> Tool[ListMemoriesInput, ListMemoriesOutput]:
    """Create a `list_memories` tool bound to `store`."""
    return Tool(
        name="list_memories",
        description="List recently stored memories, optionally filtered by tag.",
        input_model=ListMemoriesInput,
        output_model=ListMemoriesOutput,
        handler=store._list,
        tags=("memory", "read"),
    )


def create_delete_memory_tool(store: MemoryStore) -> Tool[DeleteMemoryInput, DeleteMemoryOutput]:
    """Create a `delete_memory` tool bound to `store`."""
    return Tool(
        name="delete_memory",
        description="Delete a stored memory by its numeric memory_id or unique key.",
        input_model=DeleteMemoryInput,
        output_model=DeleteMemoryOutput,
        handler=store._delete,
        tags=("memory", "write"),
    )


def create_memory_tools(
    db_path: str | Path = ":memory:",
    *,
    store: MemoryStore | None = None,
) -> list[Tool[Any, Any]]:
    """Create all 4 memory tools sharing a single SQLite `MemoryStore`."""
    backing_store = store if store is not None else MemoryStore(db_path)
    return [
        create_save_memory_tool(backing_store),
        create_search_memory_tool(backing_store),
        create_list_memories_tool(backing_store),
        create_delete_memory_tool(backing_store),
    ]
