"""All Pydantic schemas (FE524 Week 5: Structured Outputs).

LLM output schemas are used with `client.responses.parse(text_format=...)`. Structured Outputs
in strict mode requires every field to be present, so optional values are nullable
(`str | None`) rather than omitted. Money is returned by the model as *strings exactly as
printed*; Python converts them to integer cents afterwards (app.validation.money).
"""
from typing import Literal

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------------------
# Receipt extraction (multimodal LLM output)
# --------------------------------------------------------------------------------------


class LineItemExtraction(BaseModel):
    description: str | None = Field(description="Item text as printed, or null if unreadable.")
    quantity: str | None = Field(description="Quantity as printed, e.g. '2' or '1.25'. Null if not shown.")
    unit_price: str | None = Field(description="Unit price as printed, digits only, e.g. '3.49'. Null if not shown.")
    line_total: str | None = Field(description="Line total as printed, e.g. '6.98'. Negative for discount lines.")


class AdditionalCharge(BaseModel):
    label: str | None = Field(description="Charge label as printed, e.g. 'Service fee', 'Delivery'.")
    amount: str | None = Field(description="Amount as printed, e.g. '2.50'.")


class FieldNote(BaseModel):
    field: str = Field(description="Name of the uncertain field, e.g. 'handwritten_tip'.")
    note: str = Field(description="Why the field is uncertain or missing.")


class ReceiptExtraction(BaseModel):
    vendor_name: str | None
    transaction_date: str | None = Field(description="Date normalized to YYYY-MM-DD, or null.")
    transaction_time: str | None = Field(description="Time as HH:MM (24h), or null.")
    receipt_number: str | None
    line_items: list[LineItemExtraction]
    subtotal: str | None
    tax: str | None
    discounts: str | None = Field(description="Total discount as a positive amount, or null if none.")
    additional_charges: list[AdditionalCharge]
    handwritten_tip: str | None
    handwritten_notes: list[str]
    printed_total: str | None
    handwritten_total: str | None
    currency: str | None = Field(description="ISO 4217 code, e.g. USD, EUR.")
    payment_method: str | None
    category: str | None
    category_confidence: float = Field(description="0.0 to 1.0")
    uncertain_fields: list[str]
    field_notes: list[FieldNote]


# --------------------------------------------------------------------------------------
# Categorization (few-shot + retrieval few-shot)
# --------------------------------------------------------------------------------------


class CategoryPrediction(BaseModel):
    category: str
    confidence: float = Field(description="0.0 to 1.0")
    rationale: str


# --------------------------------------------------------------------------------------
# Chatbot final answer
# --------------------------------------------------------------------------------------


class ChartSpec(BaseModel):
    """The model only *points at* verified tool data; the UI draws numbers from tool results."""

    chart_type: Literal["bar", "line", "donut"]
    tool_call_index: int = Field(description="Index into this turn's tool calls whose result holds the rows.")
    rows_key: str = Field(description="Key in that tool result holding the list of rows, e.g. 'rows'.")
    label_key: str = Field(description="Row key used for labels, e.g. 'category' or 'month'.")
    value_key: str = Field(description="Row key used for values, e.g. 'total'.")
    title: str


class ChatAnswer(BaseModel):
    answer_markdown: str
    cited_receipt_ids: list[int]
    numbers_used: list[str] = Field(description="Every number that appears in answer_markdown, as written.")
    chart_spec: ChartSpec | None
    insufficient_data: bool


# --------------------------------------------------------------------------------------
# Validation results
# --------------------------------------------------------------------------------------

IssueKind = Literal["missing", "uncertain", "inconsistent", "duplicate", "warning"]


class ValidationIssue(BaseModel):
    field: str
    kind: IssueKind
    message: str
    computed: str | None = None
    extracted: str | None = None


class DuplicateMatch(BaseModel):
    receipt_id: int
    kind: Literal["exact", "fuzzy"]
    reason: str


# --------------------------------------------------------------------------------------
# API models (receipts)
# --------------------------------------------------------------------------------------


class LineItemIn(BaseModel):
    description: str | None = None
    quantity: str | None = None
    unit_price: str | None = None
    line_total: str | None = None


class ChargeIn(BaseModel):
    label: str | None = None
    amount: str | None = None


class ReceiptUpdate(BaseModel):
    """Fields the user can edit on the review page. Amounts are decimal strings."""

    vendor_name: str | None = None
    transaction_date: str | None = None
    transaction_time: str | None = None
    receipt_number: str | None = None
    subtotal: str | None = None
    tax: str | None = None
    discounts: str | None = None
    tip: str | None = None
    printed_total: str | None = None
    handwritten_total: str | None = None
    currency: str | None = None
    payment_method: str | None = None
    category: str | None = None
    line_items: list[LineItemIn] = []
    additional_charges: list[ChargeIn] = []
    handwritten_notes: list[str] = []


class ChatRequest(BaseModel):
    message: str
    conversation_id: int | None = None


class CategoryIn(BaseModel):
    name: str
    color: str | None = None


class SettingsUpdate(BaseModel):
    default_currency: str | None = None
