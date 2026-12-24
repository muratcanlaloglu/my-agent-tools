"""YouTube transcript tool powered by `youtube-transcript-api`."""

from __future__ import annotations

import re
from typing import Any

from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import NoTranscriptFound, YouTubeTranscriptApiException
from youtube_transcript_api.proxies import ProxyConfig

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.media.models import (
    GetYoutubeTranscriptInput,
    GetYoutubeTranscriptOutput,
    extract_youtube_video_id,
)

GET_YOUTUBE_TRANSCRIPT_DESCRIPTION = (
    "Fetch the captions/transcript of a YouTube video by URL or video ID. "
    "Supports language preference, automatic fallback, and optional timestamps."
)

_DEFAULT_PREFERRED_LANGUAGES = ("tr", "en")
_WHITESPACE_RE = re.compile(r"\s+")


def get_youtube_transcript(
    url_or_id: str,
    *,
    languages: list[str] | None = None,
    include_timestamps: bool = False,
    max_chars: int = 20_000,
    proxy_config: ProxyConfig | None = None,
    api: YouTubeTranscriptApi | None = None,
) -> GetYoutubeTranscriptOutput:
    """Fetch a YouTube video transcript by URL or 11-character video ID."""
    params = GetYoutubeTranscriptInput(
        url_or_id=url_or_id,
        languages=languages,
        include_timestamps=include_timestamps,
        max_chars=max_chars,
    )
    return _execute_get_youtube_transcript(params, proxy_config=proxy_config, api=api)


def _execute_get_youtube_transcript(
    params: GetYoutubeTranscriptInput,
    *,
    proxy_config: ProxyConfig | None = None,
    api: YouTubeTranscriptApi | None = None,
) -> GetYoutubeTranscriptOutput:
    video_id = extract_youtube_video_id(params.url_or_id)
    ytt_api = api or YouTubeTranscriptApi(proxy_config=proxy_config)

    try:
        transcript_list = ytt_api.list(video_id)
        selected = _select_transcript(transcript_list, requested_languages=params.languages)
        fetched = selected.fetch()
    except ToolExecutionError:
        raise
    except YouTubeTranscriptApiException as exc:
        raise ToolExecutionError(
            f"Could not fetch YouTube transcript for {video_id!r}: {exc}",
            tool_name="get_youtube_transcript",
        ) from exc
    except Exception as exc:
        raise ToolExecutionError(
            f"Unexpected error fetching YouTube transcript for {video_id!r}: {exc}",
            tool_name="get_youtube_transcript",
        ) from exc

    snippets = list(fetched)
    if not snippets:
        raise ToolExecutionError(
            f"Transcript for video {video_id!r} is empty.",
            tool_name="get_youtube_transcript",
        )

    formatted = _format_snippets(snippets, include_timestamps=params.include_timestamps)
    transcript_text, truncated = _truncate_text(formatted, max_chars=params.max_chars)

    return GetYoutubeTranscriptOutput(
        video_id=video_id,
        url=f"https://www.youtube.com/watch?v={video_id}",
        language=str(getattr(fetched, "language", "") or selected.language),
        language_code=str(getattr(fetched, "language_code", "") or selected.language_code),
        is_generated=bool(getattr(fetched, "is_generated", selected.is_generated)),
        transcript=transcript_text,
        segment_count=len(snippets),
        char_count=len(transcript_text),
        truncated=truncated,
    )


def _select_transcript(transcript_list: Any, *, requested_languages: list[str] | None) -> Any:
    if requested_languages is not None:
        try:
            return transcript_list.find_transcript(requested_languages)
        except NoTranscriptFound as exc:
            available = [t.language_code for t in transcript_list]
            avail_text = ", ".join(available) if available else "none"
            raise ToolExecutionError(
                f"No transcript found for languages {requested_languages}. "
                f"Available language codes: {avail_text}.",
                tool_name="get_youtube_transcript",
            ) from exc

    try:
        return transcript_list.find_transcript(list(_DEFAULT_PREFERRED_LANGUAGES))
    except NoTranscriptFound:
        first = next(iter(transcript_list), None)
        if first is None:
            raise ToolExecutionError(
                "No transcripts are available for this video.",
                tool_name="get_youtube_transcript",
            ) from None
        return first


def _format_snippets(snippets: list[Any], *, include_timestamps: bool) -> str:
    if include_timestamps:
        lines: list[str] = []
        for snippet in snippets:
            text = _WHITESPACE_RE.sub(" ", str(snippet.text)).strip()
            if not text:
                continue
            ts = _format_timestamp(float(snippet.start))
            lines.append(f"[{ts}] {text}")
        return "\n".join(lines).strip()

    parts = [
        _WHITESPACE_RE.sub(" ", str(snippet.text)).strip()
        for snippet in snippets
    ]
    return " ".join(part for part in parts if part).strip()


def _format_timestamp(seconds: float) -> str:
    total_seconds = max(0, int(seconds))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _truncate_text(text: str, *, max_chars: int) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False
    cut = text[:max_chars]
    for sep in ("\n", " "):
        idx = cut.rfind(sep)
        if idx > int(max_chars * 0.8):
            cut = cut[:idx]
            break
    return cut.rstrip(), True


def create_youtube_transcript_tool(
    *,
    proxy_config: ProxyConfig | None = None,
    api: YouTubeTranscriptApi | None = None,
) -> Tool[GetYoutubeTranscriptInput, GetYoutubeTranscriptOutput]:
    """Create a configured `get_youtube_transcript` Tool instance."""

    def _handler(params: GetYoutubeTranscriptInput) -> GetYoutubeTranscriptOutput:
        return _execute_get_youtube_transcript(params, proxy_config=proxy_config, api=api)

    return Tool(
        name="get_youtube_transcript",
        description=GET_YOUTUBE_TRANSCRIPT_DESCRIPTION,
        input_model=GetYoutubeTranscriptInput,
        output_model=GetYoutubeTranscriptOutput,
        handler=_handler,
        tags=("media", "youtube"),
    )


get_youtube_transcript_tool = create_youtube_transcript_tool()
