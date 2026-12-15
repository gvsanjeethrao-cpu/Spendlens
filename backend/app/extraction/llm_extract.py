"""Multimodal LLM extraction: one `client.responses.parse()` call with the Pydantic schema (Week 5)."""
from app.config import get_client, settings
from app.extraction.ocr_stage import cached_ocr_for_example
from app.prompts.extraction import EXAMPLE_IDS, EXAMPLES_DIR, developer_prompt, example_image_b64, example_output, ocr_block
from app.structure.schema import ReceiptExtraction


def _user_content(images_b64: list[str], ocr_text: str | None, example_id: str | None = None,
                  detail: str = "auto") -> list[dict]:
    """Course format: text + image parts in one user message."""
    tag = f'<user_input id="{example_id}">' if example_id else "<user_input>"
    text = f"{tag}\nExtract the receipt in the attached image."
    if ocr_text is not None:
        text += f"\n{ocr_text}"
    content = [{"type": "input_text", "text": text}]
    for b64_png_data in images_b64:
        content.append({"type": "input_image", "image_url": f"data:image/png;base64,{b64_png_data}", "detail": detail})
    content.append({"type": "input_text", "text": "</user_input>"})
    return content


def example_messages(categories: list[str], include_ocr: bool, use_trocr: bool) -> list[dict]:
    """Few-shot pairs whose inputs match the real request: image (+ OCR from the same pipeline)."""
    messages = []
    # Token budget: the examples are most of the request. Their OCR text + JSON carry the format lesson,
    # so their images are sent at low detail (~85 tokens each) and the count is configurable.
    for n, ex_id in enumerate(EXAMPLE_IDS[: settings.extraction_examples], start=1):
        ocr_text = None
        if include_ocr:
            ocr = cached_ocr_for_example(EXAMPLES_DIR / f"{ex_id}.png", use_trocr=use_trocr)
            ocr_text = ocr_block(ocr["tesseract_text"], [r["trocr_text"] for r in ocr["trocr"]], ocr["tesseract_available"])
        messages.append({"role": "user", "content": _user_content([example_image_b64(ex_id)], ocr_text, f"example-{n}",
                                                                  detail=settings.example_image_detail)})
        messages.append({"role": "assistant", "content": example_output(ex_id, categories)})
    return messages


def extract_receipt(images_b64: list[str], ocr_text: str | None, categories: list[str], *,
                    use_examples: bool = True, use_trocr: bool = True) -> ReceiptExtraction:
    """ocr_text=None means 'multimodal LLM only' (no OCR text in the request or in the examples)."""
    input_list = [{"role": "developer", "content": developer_prompt(categories)}]
    if use_examples:
        input_list += example_messages(categories, include_ocr=ocr_text is not None, use_trocr=use_trocr)
    input_list.append({"role": "user", "content": _user_content(images_b64, ocr_text)})

    response = get_client().responses.parse(
        model=settings.openai_model,
        reasoning={"effort": settings.openai_reasoning_effort},
        input=input_list,
        text_format=ReceiptExtraction,
        prompt_cache_key=f"{settings.prompt_cache_key}-extract",
    )
    extraction = response.output_parsed
    if extraction is None:
        raise RuntimeError("The model did not return a parsable ReceiptExtraction (possibly a refusal).")
    return extraction
