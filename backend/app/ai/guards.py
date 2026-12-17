"""Safety rules enforced in code (section 11). The LLM may only state numbers that appear in tool results or the user's words."""
import re

NUM = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?")
ALWAYS_OK = {"0", "1", "1551", "14447"}


def norm(n: str) -> str:
    n = n.replace(",", "")
    try:
        f = float(n)
    except ValueError:
        return n
    return str(int(f)) if f == int(f) else str(round(f, 2))


def numbers_in(text: str) -> set[str]:
    return {norm(m) for m in NUM.findall(text or "")}


def collect(obj, out: set):
    """All numbers anywhere inside tool results (dicts/lists/strings)."""
    if isinstance(obj, bool) or obj is None:
        return out
    if isinstance(obj, (int, float)):
        out.add(norm(str(obj)))
        if isinstance(obj, float):
            out.add(norm(str(round(obj))))
            out.add(norm(str(round(obj, 1))))
    elif isinstance(obj, str):
        out |= numbers_in(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            collect(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            collect(v, out)
    return out


def allowed_numbers(tool_results, user_texts) -> set[str]:
    s = set(ALWAYS_OK)
    collect(tool_results, s)
    for t in user_texts:
        s |= numbers_in(t)
    return s


def bad_numbers(sentence: str, allowed: set[str]) -> set[str]:
    return {n for n in numbers_in(sentence) if n not in allowed}


BANNED = [re.compile(p, re.I) for p in (r"\bcap(s|ful)?\b", r"மூடி(யால்|யில்)?\s*(அள|ஊற்)")]


def unsafe_phrases(sentence: str) -> bool:
    """'Use the bottle cap' style measuring advice is never allowed (rule 5)."""
    low = sentence.lower()
    if "measuring cup" in low or "அளவுக் கோப்பை" in sentence:
        return False
    return any(p.search(sentence) for p in BANNED)
