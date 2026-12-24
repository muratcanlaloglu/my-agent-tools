"""Unit tests for `get_youtube_transcript` tool."""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from youtube_transcript_api._errors import NoTranscriptFound, TranscriptsDisabled

from my_agent_tools import (
    ToolExecutionError,
    ToolValidationError,
    create_youtube_transcript_tool,
    extract_youtube_video_id,
    get_youtube_transcript,
    get_youtube_transcript_tool,
)


@dataclass
class _FakeSnippet:
    text: str
    start: float
    duration: float = 2.0


class _FakeFetched:
    def __init__(
        self,
        snippets: list[_FakeSnippet],
        *,
        language: str,
        language_code: str,
        is_generated: bool = False,
    ) -> None:
        self._snippets = snippets
        self.language = language
        self.language_code = language_code
        self.is_generated = is_generated

    def __iter__(self):
        return iter(self._snippets)


class _FakeTranscript:
    def __init__(
        self,
        *,
        language: str,
        language_code: str,
        snippets: list[_FakeSnippet],
        is_generated: bool = False,
    ) -> None:
        self.language = language
        self.language_code = language_code
        self.is_generated = is_generated
        self._snippets = snippets

    def fetch(self) -> _FakeFetched:
        return _FakeFetched(
            self._snippets,
            language=self.language,
            language_code=self.language_code,
            is_generated=self.is_generated,
        )


class _FakeTranscriptList:
    def __init__(self, transcripts: list[_FakeTranscript], video_id: str = "dQw4w9WgXcQ") -> None:
        self._transcripts = transcripts
        self._video_id = video_id

    def __iter__(self):
        return iter(self._transcripts)

    def find_transcript(self, languages: list[str]) -> _FakeTranscript:
        for code in languages:
            for t in self._transcripts:
                if t.language_code == code:
                    return t
        raise NoTranscriptFound(self._video_id, languages, None)


class _FakeApi:
    def __init__(
        self,
        transcripts: list[_FakeTranscript] | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self._transcripts = transcripts or []
        self._error = error
        self.requested_ids: list[str] = []

    def list(self, video_id: str) -> _FakeTranscriptList:
        self.requested_ids.append(video_id)
        if self._error is not None:
            raise self._error
        return _FakeTranscriptList(self._transcripts, video_id=video_id)


def test_extract_youtube_video_id_formats() -> None:
    vid = "dQw4w9WgXcQ"
    assert extract_youtube_video_id(vid) == vid
    assert extract_youtube_video_id(f"https://www.youtube.com/watch?v={vid}&t=30s") == vid
    assert extract_youtube_video_id(f"https://youtu.be/{vid}?si=abc") == vid
    assert extract_youtube_video_id(f"https://www.youtube.com/shorts/{vid}") == vid
    assert extract_youtube_video_id(f"https://www.youtube.com/embed/{vid}") == vid
    assert extract_youtube_video_id(f"https://m.youtube.com/live/{vid}") == vid

    with pytest.raises(ToolValidationError):
        get_youtube_transcript_tool.run({"url_or_id": "https://example.com/not-youtube"})


def test_get_youtube_transcript_plain_and_timestamped() -> None:
    api = _FakeApi(
        [
            _FakeTranscript(
                language="English",
                language_code="en",
                is_generated=False,
                snippets=[
                    _FakeSnippet(text="Hello everyone.", start=0.0),
                    _FakeSnippet(text="Welcome to the talk.", start=65.4),
                    _FakeSnippet(text="Final wrap-up.", start=3661.0),
                ],
            )
        ]
    )

    plain = get_youtube_transcript("https://youtu.be/dQw4w9WgXcQ", api=api)
    assert api.requested_ids == ["dQw4w9WgXcQ"]
    assert plain.video_id == "dQw4w9WgXcQ"
    assert plain.language_code == "en"
    assert plain.is_generated is False
    assert plain.transcript == "Hello everyone. Welcome to the talk. Final wrap-up."
    assert plain.segment_count == 3
    assert "# YouTube Transcript (dQw4w9WgXcQ)" in plain.to_markdown()

    stamped = get_youtube_transcript(
        "dQw4w9WgXcQ",
        include_timestamps=True,
        api=api,
    )
    assert "[00:00] Hello everyone." in stamped.transcript
    assert "[01:05] Welcome to the talk." in stamped.transcript
    assert "[1:01:01] Final wrap-up." in stamped.transcript


def test_get_youtube_transcript_language_fallback_and_errors() -> None:
    german_only = _FakeApi(
        [
            _FakeTranscript(
                language="German",
                language_code="de",
                is_generated=True,
                snippets=[_FakeSnippet(text="Hallo Welt", start=0.0)],
            )
        ]
    )

    # Without explicit languages, automatically falls back to any available language
    tool = create_youtube_transcript_tool(api=german_only)
    out = tool.run({"url_or_id": "dQw4w9WgXcQ"})
    assert out.language_code == "de"
    assert out.is_generated is True
    assert out.transcript == "Hallo Welt"

    # Explicit language request fails clearly with available codes
    with pytest.raises(ToolExecutionError, match="Available language codes: de"):
        tool.run({"url_or_id": "dQw4w9WgXcQ", "languages": ["fr"]})

    disabled = _FakeApi(error=TranscriptsDisabled("dQw4w9WgXcQ"))
    with pytest.raises(ToolExecutionError, match="Could not fetch YouTube transcript"):
        get_youtube_transcript("dQw4w9WgXcQ", api=disabled)
