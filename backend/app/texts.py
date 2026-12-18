"""Fixed sentences for the backend (questions, read-backs, safety lines, errors) come from the same
ta.json / en.json files the screens use (section "bot"), never from the LLM.

    T("bot.ask.notSure", "ta")                      -> text
    T("bot.ask.doseLine", "en", per_tank=4.5, ...)  -> "{{per_tank}}" filled like i18next
    TP("bot.ask.q.crop")                            -> (ta, en) pair, read fresh on each use
"""
import json, re
from functools import lru_cache
from pathlib import Path
from .config import ROOT

DIR = ROOT / "frontend" / "src" / "i18n"
_VAR = re.compile(r"\{\{\s*(\w+)\s*\}\}")


@lru_cache(maxsize=4)
def _load(lang: str, mtime: float) -> dict:
    return json.loads((DIR / f"{lang}.json").read_text(encoding="utf-8"))


def _tree(lang: str) -> dict:
    lang = "ta" if lang == "ta" else "en"
    p = DIR / f"{lang}.json"
    return _load(lang, p.stat().st_mtime)


class MissingText(KeyError):
    pass


def T(key: str, lang: str, **vars) -> str:
    node = _tree(lang)
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            raise MissingText(f"{key} ({lang})")
        node = node[part]
    if not isinstance(node, str):
        raise MissingText(f"{key} is not text")
    return _VAR.sub(lambda m: str(vars[m.group(1)]) if m.group(1) in vars else m.group(0), node)


class TP:
    """A (ta, en) pair looked up when used, so old code like pair[0] / pair[1] keeps working."""

    def __init__(self, key: str):
        self.key = key

    def __getitem__(self, i):
        return T(self.key, "ta" if i == 0 else "en")

    def __iter__(self):
        return iter((self[0], self[1]))
