"""Pydantic argument models: every tool call is validated here before it executes
(in addition to the API's strict JSON-schema enforcement)."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

DateStr = str | None


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def _blank_to_none(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("start_date", "end_date", "period_a_start", "period_a_end", "period_b_start", "period_b_end",
                     check_fields=False)
    @classmethod
    def _iso_date(cls, v):
        if v is None:
            return v
        date.fromisoformat(v)  # raises ValueError for anything that is not YYYY-MM-DD
        return v


class TotalArgs(_Args):
    start_date: DateStr = None
    end_date: DateStr = None
    category: str | None = None
    vendor: str | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")


class MonthlyArgs(_Args):
    year: int | None = Field(default=None, ge=1990, le=2100)
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")


class CategoryArgs(_Args):
    start_date: DateStr = None
    end_date: DateStr = None
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")


class VendorArgs(_Args):
    start_date: DateStr = None
    end_date: DateStr = None
    category: str | None = None
    limit: int | None = Field(default=None, ge=1, le=50)


class ReceiptArgs(_Args):
    receipt_id: int = Field(ge=1)


class SearchReceiptsArgs(_Args):
    vendor: str | None = None
    category: str | None = None
    min_amount: float | None = Field(default=None, ge=0)
    max_amount: float | None = Field(default=None, ge=0)
    start_date: DateStr = None
    end_date: DateStr = None
    has_notes: bool | None = None
    limit: int | None = Field(default=None, ge=1, le=50)


class SearchProductsArgs(_Args):
    query: str | None = Field(default=None, max_length=200)
    vendor: str | None = None
    limit: int | None = Field(default=None, ge=1, le=100)


class SimilarityArgs(_Args):
    query: str = Field(min_length=1, max_length=500)
    k: int | None = Field(default=None, ge=1, le=20)
    category: str | None = None
    vendor: str | None = None
    start_date: DateStr = None
    end_date: DateStr = None


class TipArgs(_Args):
    start_date: DateStr = None
    end_date: DateStr = None


class CompareArgs(_Args):
    period_a_start: str
    period_a_end: str
    period_b_start: str
    period_b_end: str
    group_by: Literal["category", "vendor"] | None = None


class LargestArgs(_Args):
    n: int | None = Field(default=None, ge=1, le=50)
    start_date: DateStr = None
    end_date: DateStr = None
    category: str | None = None


TOOL_ARGS: dict[str, type[_Args]] = {
    "get_total_expenses": TotalArgs,
    "get_monthly_expenses": MonthlyArgs,
    "get_expenses_by_category": CategoryArgs,
    "get_expenses_by_vendor": VendorArgs,
    "get_receipt_details": ReceiptArgs,
    "search_receipts": SearchReceiptsArgs,
    "search_products": SearchProductsArgs,
    "similarity_search": SimilarityArgs,
    "get_tip_summary": TipArgs,
    "compare_spending_periods": CompareArgs,
    "get_largest_expenses": LargestArgs,
}
