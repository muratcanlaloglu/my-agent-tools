"""Current date and time tool with IANA timezone support."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from my_agent_tools.core.base import Tool
from my_agent_tools.tools.utility.models import (
    GetCurrentTimeInput,
    GetCurrentTimeOutput,
)

GET_CURRENT_TIME_DESCRIPTION = (
    "Get the current date, time, weekday, and UTC offset for a given IANA timezone "
    "(defaults to 'UTC')."
)


def get_current_time(
    timezone: str = "UTC",
    *,
    now: datetime | None = None,
) -> GetCurrentTimeOutput:
    """Return the current date and time in the specified IANA timezone."""
    params = GetCurrentTimeInput(timezone=timezone)
    return _execute_get_current_time(params, now=now)


def _execute_get_current_time(
    params: GetCurrentTimeInput,
    *,
    now: datetime | None = None,
) -> GetCurrentTimeOutput:
    tz = ZoneInfo(params.timezone)
    base_dt = now if now is not None else datetime.now(UTC)
    if base_dt.tzinfo is None:
        base_dt = base_dt.replace(tzinfo=UTC)

    localized = base_dt.astimezone(tz)
    raw_offset = localized.strftime("%z")  # e.g. "+0300"
    utc_offset = f"{raw_offset[:3]}:{raw_offset[3:]}" if len(raw_offset) == 5 else "+00:00"

    return GetCurrentTimeOutput(
        timezone=params.timezone,
        iso=localized.isoformat(timespec="seconds"),
        date=localized.strftime("%Y-%m-%d"),
        time=localized.strftime("%H:%M:%S"),
        weekday=localized.strftime("%A"),
        utc_offset=utc_offset,
        unix_timestamp=int(localized.timestamp()),
    )


def create_get_current_time_tool() -> Tool[GetCurrentTimeInput, GetCurrentTimeOutput]:
    """Create a `get_current_time` Tool instance."""
    return Tool(
        name="get_current_time",
        description=GET_CURRENT_TIME_DESCRIPTION,
        input_model=GetCurrentTimeInput,
        output_model=GetCurrentTimeOutput,
        handler=_execute_get_current_time,
        tags=("utility", "time"),
    )


get_current_time_tool = create_get_current_time_tool()
