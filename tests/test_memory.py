"""Unit tests for persistent SQLite FTS5 memory tools."""

from __future__ import annotations

from pathlib import Path

import pytest

from my_agent_tools import (
    MemoryStore,
    ToolRegistry,
    ToolValidationError,
    create_memory_tools,
)


def test_memory_save_upsert_search_list_and_delete(tmp_path: Path) -> None:
    db_file = tmp_path / "memory.db"
    with MemoryStore(db_file) as store:
        registry = ToolRegistry(create_memory_tools(store=store))
        assert set(registry.names()) == {
            "save_memory",
            "search_memory",
            "list_memories",
            "delete_memory",
        }

        saved = registry.execute(
            "save_memory",
            {
                "key": "user.language",
                "content": "User prefers concise Turkish replies.",
                "tags": ["Preference", "user", "preference"],
            },
        )
        assert saved.created is True
        assert saved.memory.tags == ["preference", "user"]

        # Upsert with same key updates in place
        updated = registry.execute(
            "save_memory",
            {
                "key": "user.language",
                "content": "User prefers concise Turkish replies and clean Python code.",
                "tags": ["preference"],
            },
        )
        assert updated.created is False
        assert updated.memory.id == saved.memory.id

        # Note without key
        note = registry.execute(
            "save_memory",
            {
                "content": "Project uses uv, ruff, and pytest for verification.",
                "tags": ["project"],
            },
        )
        assert note.memory.key is None

        # Full-text search
        hits = registry.execute("search_memory", {"query": "pytest verification"})
        assert hits.total_results == 1
        assert "pytest" in hits.results[0].content
        assert "Memories matching" in hits.to_markdown()

        # Tag-filtered search and list
        pref_list = registry.execute("list_memories", {"tag": "preference"})
        assert pref_list.total_memories == 1
        assert pref_list.memories[0].key == "user.language"

        # Punctuation / special characters do not break FTS5
        special = registry.execute("search_memory", {"query": "user.language"})
        assert special.total_results >= 1

        # Delete by key and by id
        del_key = registry.execute("delete_memory", {"key": "user.language"})
        assert del_key.deleted is True
        del_missing = registry.execute("delete_memory", {"key": "user.language"})
        assert del_missing.deleted is False

        del_id = registry.execute("delete_memory", {"memory_id": note.memory.id})
        assert del_id.deleted is True
        assert registry.execute("list_memories", {}).total_memories == 0

    # Verify persistence across reopen
    with MemoryStore(db_file) as reopened:
        reopened.save("Persisted fact", key="k1")
    with MemoryStore(db_file) as reopened2:
        assert reopened2.list().total_memories == 1


def test_memory_validation_errors() -> None:
    with MemoryStore(":memory:") as store:
        registry = ToolRegistry(create_memory_tools(store=store))

        with pytest.raises(ToolValidationError):
            registry.execute("save_memory", {"content": "   "})

        with pytest.raises(ToolValidationError):
            registry.execute("delete_memory", {})
