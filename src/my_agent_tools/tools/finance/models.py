"""Pydantic input and output models for finance tools."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator

_CURRENCY_CODE_RE = re.compile(r"^[A-Z]{3}$")


class ConvertCurrencyInput(BaseModel):
    """Input parameters for `convert_currency`."""

    amount: float = Field(..., gt=0, description="Positive amount of money to convert.")
    from_currency: str = Field(
        ...,
        description="3-letter ISO 4217 source currency code (e.g. 'USD', 'EUR', 'TRY').",
    )
    to_currency: str = Field(
        ...,
        description="3-letter ISO 4217 target currency code (e.g. 'TRY', 'EUR', 'GBP').",
    )

    @field_validator("from_currency", "to_currency")
    @classmethod
    def _validate_currency_code(cls, value: str) -> str:
        code = value.strip().upper()
        if not _CURRENCY_CODE_RE.match(code):
            raise ValueError(
                f"Invalid currency code {value!r}. Expected a 3-letter ISO code (e.g. 'USD')."
            )
        return code


class ConvertCurrencyOutput(BaseModel):
    """Structured output returned by `convert_currency`."""

    amount: float = Field(description="Original amount.")
    from_currency: str = Field(description="Source 3-letter currency code.")
    to_currency: str = Field(description="Target 3-letter currency code.")
    rate: float = Field(description="Exchange rate for 1 unit of source currency.")
    converted_amount: float = Field(description="Converted amount in target currency.")
    date: str | None = Field(default=None, description="ECB rate date in YYYY-MM-DD format.")

    def to_markdown(self) -> str:
        """Render the conversion result as a concise summary."""
        date_note = f" (as of {self.date})" if self.date else ""
        return (
            f"{self.amount:g} {self.from_currency} = "
            f"{self.converted_amount:,.2f} {self.to_currency} "
            f"(rate: {self.rate:.6g}){date_note}"
        )
