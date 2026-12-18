"""Unit tests for utility tools (`get_current_time` and `calculate`)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from my_agent_tools import (
    ToolExecutionError,
    ToolValidationError,
    calculate,
    calculate_tool,
    get_current_time,
    get_current_time_tool,
)


def test_get_current_time_formats_utc_and_iana_timezones() -> None:
    fixed = datetime(2026, 12, 19, 10, 30, 45, tzinfo=UTC)

    utc_out = get_current_time("UTC", now=fixed)
    assert utc_out.timezone == "UTC"
    assert utc_out.date == "2026-12-19"
    assert utc_out.time == "10:30:45"
    assert utc_out.weekday == "Saturday"
    assert utc_out.utc_offset == "+00:00"
    assert utc_out.iso == "2026-12-19T10:30:45+00:00"
    assert utc_out.unix_timestamp == int(fixed.timestamp())

    ist_out = get_current_time("Europe/Istanbul", now=fixed)
    assert ist_out.timezone == "Europe/Istanbul"
    assert ist_out.time == "13:30:45"
    assert ist_out.utc_offset == "+03:00"
    assert "Europe/Istanbul (UTC+03:00)" in ist_out.to_markdown()


def test_get_current_time_tool_defaults_and_validation() -> None:
    result = json.loads(get_current_time_tool.run_json({}))
    assert result["timezone"] == "UTC"
    assert len(result["date"]) == 10

    with pytest.raises(ToolValidationError):
        get_current_time_tool.run({"timezone": "Mars/Olympus"})

    with pytest.raises(ToolValidationError):
        get_current_time_tool.run({"timezone": "   "})


def test_calculate_arithmetic_functions_and_constants() -> None:
    assert calculate("(2 + 3) * 4").result == 20
    assert calculate("2**10").result == 1024
    assert calculate("sqrt(144)").result == 12
    assert calculate("sqrt(144)").to_markdown() == "sqrt(144) = 12"
    assert calculate("factorial(5)").result == 120
    assert calculate("gcd(48, 18)").result == 6
    assert calculate("lcm(12, 18)").result == 36
    assert calculate("round(sin(pi / 2), 6)").result == 1
    assert calculate("-5 + abs(-12)").result == 7
    assert calculate("max(3, 9, 1) + min(4, 2)").result == 11

    parsed = json.loads(calculate_tool.run_json('{"expression": "10 / 4"}'))
    assert parsed["result"] == 2.5
    assert parsed["formatted"] == "2.5"


def test_calculate_rejects_unsafe_or_invalid_expressions() -> None:
    with pytest.raises(ToolExecutionError, match="Division by zero"):
        calculate("1 / 0")

    with pytest.raises(ToolExecutionError, match="exponentiation"):
        calculate("2 ^ 3")

    with pytest.raises(ToolExecutionError, match="exceeds maximum"):
        calculate("9 ** 999999")

    with pytest.raises(ToolExecutionError, match="factorial"):
        calculate("factorial(5000)")

    with pytest.raises(ToolExecutionError):
        calculate("__import__('os').system('echo hi')")

    with pytest.raises(ToolExecutionError):
        calculate("open('/etc/passwd')")

    with pytest.raises(ToolExecutionError):
        calculate("1 +")

    with pytest.raises(ToolValidationError):
        calculate_tool.run({"expression": "   "})
