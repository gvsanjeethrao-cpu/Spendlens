"""Receipt text is untrusted data. Neutralize instruction-like content before it reaches any prompt."""
import re

_INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) (instructions|prompts?)",
    r"disregard (all |any )?(previous|prior|above)",
    r"\b(system|developer|assistant)\s*:",
    r"you are now",
    r"new instructions?",
    r"report the total as",
    r"forget (everything|all)",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.I)


def neutralize(text: str | None) -> str:
    """Escape XML-like tags (so data cannot close our wrappers) and mask instruction-like phrases."""
    if not text:
        return ""
    t = text.replace("<", "‹").replace(">", "›")
    return _INJECTION_RE.sub(lambda m: f"[removed instruction-like text: {m.group(0)[:20]!r}]", t)


def contains_injection(text: str | None) -> bool:
    return bool(text and _INJECTION_RE.search(text))
