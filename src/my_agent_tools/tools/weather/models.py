"""Pydantic input and output models for the weather tool."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class GetWeatherInput(BaseModel):
    """Input parameters for the `get_weather` tool."""

    city: str = Field(
        ...,
        min_length=1,
        description="City name to fetch weather for (e.g. 'Istanbul', 'London', 'New York').",
    )

    @field_validator("city")
    @classmethod
    def _strip_city(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("city must not be empty or whitespace only.")
        return stripped


class WeatherForecastDay(BaseModel):
    """Daily temperature forecast entry."""

    date: str = Field(description="Forecast date in YYYY-MM-DD format.")
    min_temp_c: int | None = Field(default=None, description="Minimum temperature in Celsius.")
    max_temp_c: int | None = Field(default=None, description="Maximum temperature in Celsius.")


class GetWeatherOutput(BaseModel):
    """Structured weather output returned by `get_weather`."""

    city: str = Field(description="Resolved city or area name.")
    country: str | None = Field(default=None, description="Country name, if available.")
    condition: str = Field(description="Current weather condition description.")
    temp_c: int = Field(description="Current temperature in Celsius.")
    feels_like_c: int | None = Field(default=None, description="Feels-like temperature in Celsius.")
    humidity: int | None = Field(default=None, description="Relative humidity percentage.")
    wind_kmph: int | None = Field(default=None, description="Wind speed in km/h.")
    wind_dir: str | None = Field(default=None, description="16-point compass wind direction.")
    uv_index: int | None = Field(default=None, description="UV index.")
    visibility_km: int | None = Field(default=None, description="Visibility in kilometers.")
    observation_time: str | None = Field(default=None, description="Observation timestamp.")
    forecast: list[WeatherForecastDay] = Field(
        default_factory=list,
        description="Upcoming daily forecast summaries.",
    )

    def to_markdown(self) -> str:
        """Render weather information as concise Markdown."""
        location = f"{self.city}, {self.country}" if self.country else self.city
        lines = [f"Weather in {location}: {self.condition}, {self.temp_c}°C"]

        details: list[str] = []
        if self.feels_like_c is not None:
            details.append(f"Feels like {self.feels_like_c}°C")
        if self.humidity is not None:
            details.append(f"Humidity {self.humidity}%")
        if self.wind_kmph is not None:
            wind = f"Wind {self.wind_kmph} km/h"
            if self.wind_dir:
                wind += f" {self.wind_dir}"
            details.append(wind)
        if self.uv_index is not None:
            details.append(f"UV {self.uv_index}")

        if details:
            lines.append(" | ".join(details))

        if self.forecast:
            lines.append("Forecast:")
            for day in self.forecast:
                temp_range = f"{day.min_temp_c}°C - {day.max_temp_c}°C"
                lines.append(f"- {day.date}: {temp_range}")

        return "\n".join(lines)
