"""Pydantic input and output models for utility tools."""

from __future__ import annotations

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator


class GetCurrentTimeInput(BaseModel):
    """Input parameters for the `get_current_time` tool."""

    timezone: str = Field(
        default="UTC",
        description=(
            "IANA timezone name (e.g. 'UTC', 'Europe/Istanbul', 'America/New_York', 'Asia/Tokyo')."
        ),
    )

    @field_validator("timezone")
    @classmethod
    def _validate_timezone(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("timezone must not be empty.")
        try:
            ZoneInfo(stripped)
        except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
            raise ValueError(
                f"Invalid IANA timezone {stripped!r}. Example: 'UTC' or 'Europe/Istanbul'."
            ) from exc
        return stripped


class GetCurrentTimeOutput(BaseModel):
    """Structured output returned by `get_current_time`."""

    timezone: str = Field(description="IANA timezone name.")
    iso: str = Field(description="ISO 8601 timestamp with timezone offset.")
    date: str = Field(description="Calendar date in YYYY-MM-DD format.")
    time: str = Field(description="Wall-clock time in HH:MM:SS format.")
    weekday: str = Field(description="Day of the week name in English.")
    utc_offset: str = Field(description="UTC offset formatted as ±HH:MM.")
    unix_timestamp: int = Field(description="Unix timestamp in seconds.")

    def to_markdown(self) -> str:
        """Render current date and time as a compact single-line summary."""
        return (
            f"{self.date} {self.time} ({self.weekday}) — "
            f"{self.timezone} (UTC{self.utc_offset})"
        )


class CalculateInput(BaseModel):
    """Input parameters for the `calculate` tool."""

    expression: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description=(
            "Mathematical expression to evaluate (e.g. '(2 + 3) * 4.5', '2**10', "
            "'sqrt(144)', 'round(sin(pi / 4), 4)'). Use '**' for exponentiation."
        ),
    )

    @field_validator("expression")
    @classmethod
    def _strip_expression(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("expression must not be empty or whitespace only.")
        return stripped


class CalculateOutput(BaseModel):
    """Structured output returned by `calculate`."""

    expression: str = Field(description="Evaluated mathematical expression.")
    result: int | float = Field(description="Numeric result of the calculation.")
    formatted: str = Field(description="Clean string representation of the result.")

    def to_markdown(self) -> str:
        """Render the expression and result."""
        return f"{self.expression} = {self.formatted}"
