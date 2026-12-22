"""Currency conversion tool powered by the Frankfurter API (ECB rates)."""

from __future__ import annotations

import httpx

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.finance.models import (
    ConvertCurrencyInput,
    ConvertCurrencyOutput,
)

CONVERT_CURRENCY_DESCRIPTION = (
    "Convert an amount from one currency to another using latest European Central Bank "
    "exchange rates via Frankfurter (supports ISO 4217 codes like USD, EUR, TRY, GBP, JPY)."
)

FRANKFURTER_BASE_URL = "https://api.frankfurter.dev/v1/latest"
DEFAULT_TIMEOUT = 10.0


def convert_currency(
    amount: float,
    from_currency: str,
    to_currency: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    client: httpx.Client | None = None,
) -> ConvertCurrencyOutput:
    """Convert `amount` from `from_currency` to `to_currency` using Frankfurter rates."""
    params = ConvertCurrencyInput(
        amount=amount,
        from_currency=from_currency,
        to_currency=to_currency,
    )
    return _execute_convert_currency(params, timeout=timeout, client=client)


def _execute_convert_currency(
    params: ConvertCurrencyInput,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    client: httpx.Client | None = None,
) -> ConvertCurrencyOutput:
    if params.from_currency == params.to_currency:
        return ConvertCurrencyOutput(
            amount=params.amount,
            from_currency=params.from_currency,
            to_currency=params.to_currency,
            rate=1.0,
            converted_amount=round(params.amount, 6),
            date=None,
        )

    owns_client = client is None
    http_client = client or httpx.Client(follow_redirects=True, timeout=timeout)
    try:
        response = http_client.get(
            FRANKFURTER_BASE_URL,
            params={"base": params.from_currency, "symbols": params.to_currency},
            headers={"Accept": "application/json", "User-Agent": "my-agent-tools/0.1"},
        )
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPStatusError as exc:
        raise ToolExecutionError(
            f"HTTP {exc.response.status_code} while converting "
            f"{params.from_currency} to {params.to_currency}.",
            tool_name="convert_currency",
        ) from exc
    except httpx.HTTPError as exc:
        raise ToolExecutionError(
            f"Request error while fetching exchange rate: {exc}",
            tool_name="convert_currency",
        ) from exc
    except ValueError as exc:
        raise ToolExecutionError(
            "Invalid JSON response from Frankfurter API.",
            tool_name="convert_currency",
        ) from exc
    finally:
        if owns_client:
            http_client.close()

    rates = payload.get("rates") if isinstance(payload, dict) else None
    if not isinstance(rates, dict) or params.to_currency not in rates:
        raise ToolExecutionError(
            f"Exchange rate not available for {params.from_currency} -> {params.to_currency}.",
            tool_name="convert_currency",
        )

    rate = float(rates[params.to_currency])
    converted = round(params.amount * rate, 6)
    date = str(payload["date"]) if payload.get("date") else None

    return ConvertCurrencyOutput(
        amount=params.amount,
        from_currency=params.from_currency,
        to_currency=params.to_currency,
        rate=rate,
        converted_amount=converted,
        date=date,
    )


def create_convert_currency_tool(
    *,
    timeout: float = DEFAULT_TIMEOUT,
    client: httpx.Client | None = None,
) -> Tool[ConvertCurrencyInput, ConvertCurrencyOutput]:
    """Create a configured `convert_currency` Tool instance."""

    def _handler(params: ConvertCurrencyInput) -> ConvertCurrencyOutput:
        return _execute_convert_currency(params, timeout=timeout, client=client)

    return Tool(
        name="convert_currency",
        description=CONVERT_CURRENCY_DESCRIPTION,
        input_model=ConvertCurrencyInput,
        output_model=ConvertCurrencyOutput,
        handler=_handler,
        tags=("finance", "currency"),
    )


convert_currency_tool = create_convert_currency_tool()
