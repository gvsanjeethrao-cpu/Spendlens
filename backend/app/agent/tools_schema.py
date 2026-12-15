"""Part 1 of the FE524 function-calling pattern: JSON tool definitions.

Every tool is strict: all properties are listed in `required`, optional ones are nullable,
and `additionalProperties` is False.
"""


def _s(desc: str) -> dict:
    return {"type": ["string", "null"], "description": desc}


START = _s("Inclusive start date, YYYY-MM-DD, or null for no lower bound.")
END = _s("Inclusive end date, YYYY-MM-DD, or null for no upper bound.")
CATEGORY = _s("Exact category name (e.g. 'Groceries', 'Food & Dining'), or null for all categories.")
VENDOR = _s("Vendor name or part of it (case-insensitive), or null for all vendors.")
CURRENCY = _s("ISO 4217 code, e.g. USD, or null for all currencies reported separately.")


def _tool(name: str, description: str, properties: dict) -> dict:
    return {
        "type": "function",
        "name": name,
        "description": description,
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": list(properties.keys()),
            "additionalProperties": False,
        },
    }


tools = [
    _tool("get_total_expenses",
          "Get exact total spending (per currency) and receipt count from confirmed receipts, computed with SQL.",
          {"start_date": START, "end_date": END, "category": CATEGORY, "vendor": VENDOR, "currency": CURRENCY}),
    _tool("get_monthly_expenses",
          "Get month-by-month spending totals (per currency) for a year, computed with SQL.",
          {"year": {"type": ["integer", "null"], "description": "Four-digit year, or null for all years."}, "currency": CURRENCY}),
    _tool("get_expenses_by_category",
          "Get exact spending totals per category from confirmed receipts, computed with SQL.",
          {"start_date": START, "end_date": END, "currency": CURRENCY}),
    _tool("get_expenses_by_vendor",
          "Get spending totals and visit counts per vendor (most spent first), computed with SQL. Use it for 'which store/restaurant did I visit most'.",
          {"start_date": START, "end_date": END, "category": CATEGORY,
           "limit": {"type": ["integer", "null"], "description": "Max vendors to return (1-50), or null for 10."}}),
    _tool("get_receipt_details",
          "Get one receipt with its line items, charges and handwritten notes.",
          {"receipt_id": {"type": "integer", "description": "Receipt id."}}),
    _tool("search_receipts",
          "Find receipts with structured filters (vendor, category, amount range, dates, has handwritten notes). Returns matching receipts.",
          {"vendor": VENDOR, "category": CATEGORY,
           "min_amount": {"type": ["number", "null"], "description": "Minimum receipt total, or null."},
           "max_amount": {"type": ["number", "null"], "description": "Maximum receipt total, or null."},
           "start_date": START, "end_date": END,
           "has_notes": {"type": ["boolean", "null"], "description": "true = only receipts with handwritten notes; null = any."},
           "limit": {"type": ["integer", "null"], "description": "Max receipts (1-50), or null for 20."}}),
    _tool("search_products",
          "Look up purchased products by name (SQL LIKE plus semantic vector search). Use for 'what did I buy at X' or 'when did I buy Y'.",
          {"query": {"type": ["string", "null"], "description": "Product words to look for, or null to list all products (e.g. at a vendor)."},
           "vendor": VENDOR,
           "limit": {"type": ["integer", "null"], "description": "Max products (1-100), or null for 30."}}),
    _tool("similarity_search",
          "Semantic search over receipt summaries, line items and handwritten notes (ChromaDB, cosine similarity, metadata filters). Use for descriptive questions, not totals.",
          {"query": {"type": "string", "description": "What to look for, in natural language."},
           "k": {"type": ["integer", "null"], "description": "Number of chunks (1-20), or null for 6."},
           "category": CATEGORY, "vendor": VENDOR, "start_date": START, "end_date": END}),
    _tool("get_tip_summary",
          "Get total and average handwritten tips and how many receipts had a tip, computed with SQL.",
          {"start_date": START, "end_date": END}),
    _tool("compare_spending_periods",
          "Compare spending between two date ranges (totals, difference, percent change), optionally grouped by category or vendor.",
          {"period_a_start": {"type": "string", "description": "Period A start, YYYY-MM-DD."},
           "period_a_end": {"type": "string", "description": "Period A end, YYYY-MM-DD."},
           "period_b_start": {"type": "string", "description": "Period B start, YYYY-MM-DD."},
           "period_b_end": {"type": "string", "description": "Period B end, YYYY-MM-DD."},
           "group_by": {"type": ["string", "null"], "enum": ["category", "vendor", None], "description": "Optional grouping, or null for totals only."}}),
    _tool("get_largest_expenses",
          "Get the N largest receipts by total, computed with SQL.",
          {"n": {"type": ["integer", "null"], "description": "How many (1-50), or null for 5."},
           "start_date": START, "end_date": END, "category": CATEGORY}),
]
