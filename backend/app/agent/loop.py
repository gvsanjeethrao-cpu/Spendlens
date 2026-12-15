"""Part 3 of the FE524 function-calling pattern: the explicit tool-execution loop.

No agent framework: each step is one Responses API call with a `tools` list, `instructions` and a
running `input_list`; `function_call` items are dispatched through `tool_function_map`.
Token budget: every step is `client.responses.parse(tools=..., text_format=ChatAnswer)`, so the step
that stops calling tools already *is* the structured final answer (no extra full-context call).
The answer is then validated by the backend (numbers, sources, abstention) before it reaches the user.
"""
import json
import re
import time
from datetime import date
from decimal import Decimal, InvalidOperation

import openai
from pydantic import ValidationError

from app.agent import tools_impl
from app.agent.args import TOOL_ARGS
from app.agent.tools_schema import tools
from app.agent.validators import (abstention_answer, all_tools_empty, fallback_answer, unsupported_numbers,
                                  validate_sources)
from app.config import get_client, settings
from app.prompts.assistant import assistant_instructions
from app.rag.embeddings import count_tokens
from app.structure.schema import ChatAnswer

# Only these read-only analytics/retrieval functions can ever execute.
tool_function_map = {
    "get_total_expenses": tools_impl.get_total_expenses,
    "get_monthly_expenses": tools_impl.get_monthly_expenses,
    "get_expenses_by_category": tools_impl.get_expenses_by_category,
    "get_expenses_by_vendor": tools_impl.get_expenses_by_vendor,
    "get_receipt_details": tools_impl.get_receipt_details,
    "search_receipts": tools_impl.search_receipts,
    "search_products": tools_impl.search_products,
    "similarity_search": tools_impl.similarity_search,
    "get_tip_summary": tools_impl.get_tip_summary,
    "compare_spending_periods": tools_impl.compare_spending_periods,
    "get_largest_expenses": tools_impl.get_largest_expenses,
}

FINANCIAL_RE = re.compile(
    r"\b(spen[dt]|spending|cost|paid|pay|total|how much|how many|receipts?|purchas\w*|bought|buy|vendor|store|shop\w*|"
    r"restaurant|tips?|expens\w*|largest|biggest|compare|category|categories|month|year|week|product|items?|notes?|"
    r"grocer\w*|visit\w*|average)\b|\$|€|£", re.I)
STEP_LIMIT_MESSAGE = ("I couldn't fully answer that question within the allowed number of tool steps "
                      f"({settings.max_tool_steps}). Try asking a narrower question, e.g. one time period or one category.")


def is_financial(question: str) -> bool:
    return bool(FINANCIAL_RE.search(question))


def cap_result(result: dict, max_tokens: int | None = None) -> dict:
    """Keep tool outputs within budget (tiktoken): halve the longest list until it fits."""
    max_tokens = max_tokens or settings.max_tool_output_tokens
    out = dict(result)
    while count_tokens(json.dumps(out, default=str)) > max_tokens:
        lists = [(k, v) for k, v in out.items() if isinstance(v, list) and len(v) > 3 and k != "receipt_ids"]
        if not lists:
            if isinstance(out.get("context"), str) and len(out["context"]) > 400:
                out["context"] = out["context"][: len(out["context"]) // 2] + " …[truncated]"
                continue
            break
        k, v = max(lists, key=lambda kv: len(kv[1]))
        out[k] = v[: len(v) // 2]
        out["truncated"] = True
    return out


def _summarize(result: dict) -> str:
    if "error" in result:
        return f"error: {result['error']}"
    if result.get("no_matching_records"):
        return "no matching records"
    for k in ("totals_by_currency", "tips_by_currency", "rows", "exact_matches", "results", "line_items"):
        if isinstance(result.get(k), list):
            return f"{len(result[k])} row(s), {len(result.get('receipt_ids', []))} receipt(s)"
    return f"{len(result.get('receipt_ids', []))} receipt(s)"


def _call(client, instructions: str, input_list: list, tool_choice: str = "auto"):
    kwargs = dict(model=settings.openai_model, reasoning={"effort": settings.openai_reasoning_effort},
                  instructions=instructions, tools=tools, input=input_list, tool_choice=tool_choice,
                  text_format=ChatAnswer, prompt_cache_key=f"{settings.prompt_cache_key}-chat")
    if settings.compaction_enabled:
        try:
            return client.responses.parse(
                **kwargs, context_management=[{"type": "compaction", "compact_threshold": settings.compact_threshold}])
        except (openai.BadRequestError, TypeError) as err:
            if "context_management" not in str(err) and "compaction" not in str(err):
                raise
            settings.compaction_enabled = False   # model/SDK does not support it: fall back to history trimming
    return client.responses.parse(**kwargs)


def _answer_of(response) -> ChatAnswer:
    if response.output_parsed is None:
        raise RuntimeError("The model did not return a ChatAnswer.")
    return response.output_parsed


def _tool_loop(client, instructions: str, input_list: list, tool_trace: list,
               response) -> tuple[list, ChatAnswer | None, bool]:
    """The professor's loop. Returns (input_list, final_answer, hit_step_limit)."""
    for step in range(settings.max_tool_steps):
        input_list += response.output
        called_tool = any(item.type == "function_call" for item in response.output)
        if not called_tool:
            return input_list, _answer_of(response), False
        for item in response.output:
            if item.type == "function_call":
                started = time.perf_counter()
                if item.name in tool_function_map:
                    try:
                        args = TOOL_ARGS[item.name].model_validate(json.loads(item.arguments))   # Pydantic validation
                        result = tool_function_map[item.name](**args.model_dump())
                        status = "ok"
                    except ValidationError as err:
                        result = {"error": f"Invalid arguments: {err.errors()[0]['msg']} ({err.errors()[0]['loc']})"}
                        status = "error"
                    except Exception as err:
                        result = {"error": f"{type(err).__name__}: {err}"}
                        status = "error"
                else:
                    result = {"error": f"Unknown or unauthorized tool: {item.name}"}
                    status = "rejected"
                result = cap_result(result)
                try:
                    parsed_args = json.loads(item.arguments)
                except json.JSONDecodeError:
                    parsed_args = item.arguments
                tool_trace.append({"name": item.name, "arguments": parsed_args, "result": result, "status": status,
                                   "summary": _summarize(result), "duration_ms": round((time.perf_counter() - started) * 1000)})
                input_list.append({
                    "type": "function_call_output",
                    "call_id": item.call_id,
                    # compact separators: tool output is re-sent on every later step
                    "output": json.dumps(result, default=str, separators=(",", ":")),
                })
        response = _call(client, instructions, input_list)
    # Step budget used up: accept the last response only if it is a plain answer.
    if any(item.type == "function_call" for item in response.output):
        return input_list, None, True
    input_list += response.output
    return input_list, _answer_of(response), False


def resolve_chart(answer: ChatAnswer, tool_trace: list[dict]) -> dict | None:
    """Charts are drawn from verified tool rows; the model only says which rows to use."""
    spec = answer.chart_spec
    if spec is None or not (0 <= spec.tool_call_index < len(tool_trace)):
        return None
    rows = (tool_trace[spec.tool_call_index].get("result") or {}).get(spec.rows_key)
    if not isinstance(rows, list) or len(rows) < 2:
        return None
    currencies = [r.get("currency") for r in rows if isinstance(r, dict) and r.get("currency")]
    main_currency = max(set(currencies), key=currencies.count) if currencies else None
    data = []
    for r in rows:
        if not isinstance(r, dict) or spec.label_key not in r or spec.value_key not in r:
            return None
        if main_currency and r.get("currency") and r["currency"] != main_currency:
            continue   # never mix currencies in one chart
        try:
            value = float(Decimal(str(r[spec.value_key])))
        except (InvalidOperation, ValueError):
            return None
        data.append({"label": str(r[spec.label_key]), "value": value})
    return {"type": spec.chart_type, "title": spec.title, "currency": main_currency, "data": data} if len(data) >= 2 else None


def run_agent(question: str, history: list[dict], *, client=None, today: date | None = None,
              categories: list[str] | None = None, currencies: list[str] | None = None) -> dict:
    client = client or get_client()
    today = today or date.today()
    started = time.perf_counter()
    instructions = assistant_instructions(today, categories or [], currencies or [])
    base = list(history) + [{"role": "user", "content": question}]
    tool_trace: list[dict] = []
    flags = {"forced_tool_retry": False, "hit_step_limit": False, "corrective_reask": False, "fallback_used": False,
             "abstained": False, "unsupported_numbers": [], "dropped_source_ids": []}

    input_list = list(base)
    response = _call(client, instructions, input_list)
    input_list, answer, hit_limit = _tool_loop(client, instructions, input_list, tool_trace, response)

    # Grounding: a financial question answered without any tool call is retried with tool_choice="required".
    if not tool_trace and not hit_limit and is_financial(question):
        flags["forced_tool_retry"] = True
        input_list = list(base)
        response = _call(client, instructions, input_list, tool_choice="required")
        input_list, answer, hit_limit = _tool_loop(client, instructions, input_list, tool_trace, response)

    if hit_limit:
        flags["hit_step_limit"] = True
        return _result(STEP_LIMIT_MESSAGE, [], tool_trace, None, True, flags, started)

    # Numeric validation: one corrective re-ask, then a deterministic template.
    bad = unsupported_numbers(answer.answer_markdown, tool_trace, question)
    if bad:
        flags["unsupported_numbers"] = bad
        flags["corrective_reask"] = True
        answer = _answer_of(_call(client, instructions, input_list + [
            {"role": "developer", "content": f"These numbers in your answer do not appear in any tool result: {', '.join(bad)}. "
                                             "Rewrite the answer using only numbers that appear verbatim in the tool results. "
                                             "Do not add, subtract or estimate."}], tool_choice="none"))
        still_bad = unsupported_numbers(answer.answer_markdown, tool_trace, question)
        if still_bad:
            flags["fallback_used"] = True
            flags["unsupported_numbers"] = still_bad
            answer = ChatAnswer(answer_markdown=fallback_answer(tool_trace), cited_receipt_ids=answer.cited_receipt_ids,
                                numbers_used=[], chart_spec=answer.chart_spec, insufficient_data=False)

    # Abstention: tools found nothing -> say so deterministically.
    insufficient = answer.insufficient_data
    if tool_trace and all_tools_empty(tool_trace):
        flags["abstained"] = True
        insufficient = True
        answer = ChatAnswer(answer_markdown=abstention_answer(tool_trace), cited_receipt_ids=[], numbers_used=[],
                            chart_spec=None, insufficient_data=True)

    # Source validation (checked against SQLite at response time).
    valid, dropped = validate_sources(answer.cited_receipt_ids, tool_trace)
    flags["dropped_source_ids"] = dropped
    return _result(answer.answer_markdown, valid, tool_trace, resolve_chart(answer, tool_trace), insufficient, flags, started)


def _result(answer: str, sources: list[int], tool_trace: list[dict], chart: dict | None, insufficient: bool,
            flags: dict, started: float) -> dict:
    return {"answer_markdown": answer, "cited_receipt_ids": sources, "tool_trace": tool_trace, "chart": chart,
            "insufficient_data": insufficient, "validation": flags, "model": settings.openai_model,
            "latency_ms": round((time.perf_counter() - started) * 1000)}
