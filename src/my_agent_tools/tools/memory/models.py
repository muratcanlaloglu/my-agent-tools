"""Pydantic input and output models for persistent memory tools."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator, model_validator


def _normalize_tags(tags: list[str]) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for tag in tags:
        norm = tag.strip().lower()
        if norm and norm not in seen:
            seen.add(norm)
            cleaned.append(norm)
    return cleaned


class MemoryItem(BaseModel):
    """A single stored memory entry."""

    id: int = Field(description="Unique numeric memory ID.")
    key: str | None = Field(
        default=None,
        description="Optional unique key for upserting and direct lookup.",
    )
    content: str = Field(description="Stored memory text.")
    tags: list[str] = Field(default_factory=list, description="Normalized lowercase tags.")
    created_at: str = Field(description="UTC ISO 8601 creation timestamp.")
    updated_at: str = Field(description="UTC ISO 8601 last update timestamp.")

    def to_markdown_line(self) -> str:
        """Format a single memory entry as a bullet item."""
        prefix = f"[{self.id}]"
        if self.key:
            prefix += f" `{self.key}`:"
        tag_suffix = f" (tags: {', '.join(self.tags)})" if self.tags else ""
        return f"- {prefix} {self.content}{tag_suffix}"


class SaveMemoryInput(BaseModel):
    """Input parameters for `save_memory`."""

    content: str = Field(
        ...,
        min_length=1,
        description="Information, preference, or fact to remember.",
    )
    key: str | None = Field(
        default=None,
        description=(
            "Optional unique key (e.g. 'user.language'). If a memory with this key already "
            "exists, it will be updated in place."
        ),
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Optional tags to categorize this memory (e.g. ['preference', 'project']).",
    )

    @field_validator("content")
    @classmethod
    def _strip_content(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("content must not be empty.")
        return stripped

    @field_validator("key")
    @classmethod
    def _strip_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, value: list[str]) -> list[str]:
        return _normalize_tags(value)


class SaveMemoryOutput(BaseModel):
    """Structured output returned by `save_memory`."""

    memory: MemoryItem = Field(description="Saved or updated memory entry.")
    created: bool = Field(description="True if newly created; false if updated by key.")

    def to_markdown(self) -> str:
        """Render confirmation message."""
        action = "Saved" if self.created else "Updated"
        return f"{action} memory:\n{self.memory.to_markdown_line()}"


class SearchMemoryInput(BaseModel):
    """Input parameters for `search_memory`."""

    query: str = Field(
        ...,
        min_length=1,
        description="Search keywords or phrase to match against stored memories.",
    )
    tag: str | None = Field(default=None, description="Optional tag filter.")
    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of matching memories to return.",
    )

    @field_validator("query")
    @classmethod
    def _strip_query(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("query must not be empty.")
        return stripped

    @field_validator("tag")
    @classmethod
    def _clean_tag(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        return cleaned or None


class SearchMemoryOutput(BaseModel):
    """Structured output returned by `search_memory`."""

    query: str = Field(description="Executed search query.")
    results: list[MemoryItem] = Field(default_factory=list, description="Matching memories.")
    total_results: int = Field(description="Number of returned matches.")

    def to_markdown(self) -> str:
        """Render matching memories as Markdown."""
        if not self.results:
            return f'No memories found matching "{self.query}".'
        lines = [f'Memories matching "{self.query}":']
        lines.extend(item.to_markdown_line() for item in self.results)
        return "\n".join(lines)


class ListMemoriesInput(BaseModel):
    """Input parameters for `list_memories`."""

    tag: str | None = Field(default=None, description="Optional tag filter.")
    limit: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Maximum number of recent memories to return.",
    )

    @field_validator("tag")
    @classmethod
    def _clean_tag(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        return cleaned or None


class ListMemoriesOutput(BaseModel):
    """Structured output returned by `list_memories`."""

    memories: list[MemoryItem] = Field(default_factory=list, description="Stored memories.")
    total_memories: int = Field(description="Number of returned memories.")

    def to_markdown(self) -> str:
        """Render memories as a Markdown list."""
        if not self.memories:
            return "No memories stored."
        lines = ["Stored memories:"]
        lines.extend(item.to_markdown_line() for item in self.memories)
        return "\n".join(lines)


class DeleteMemoryInput(BaseModel):
    """Input parameters for `delete_memory`."""

    memory_id: int | None = Field(
        default=None,
        ge=1,
        description="Numeric ID of the memory to delete.",
    )
    key: str | None = Field(
        default=None,
        description="Unique key of the memory to delete.",
    )

    @field_validator("key")
    @classmethod
    def _strip_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @model_validator(mode="after")
    def _require_identifier(self) -> DeleteMemoryInput:
        if self.memory_id is None and self.key is None:
            raise ValueError("Provide either memory_id or key to delete a memory.")
        return self


class DeleteMemoryOutput(BaseModel):
    """Structured output returned by `delete_memory`."""

    deleted: bool = Field(description="True if a matching memory was deleted.")
    memory_id: int | None = Field(default=None, description="Deleted memory ID, if found.")
    key: str | None = Field(default=None, description="Deleted memory key, if any.")

    def to_markdown(self) -> str:
        """Render deletion result."""
        if not self.deleted:
            return "No matching memory found to delete."
        target = f"id={self.memory_id}" if self.memory_id is not None else f"key={self.key!r}"
        return f"Deleted memory ({target})."
