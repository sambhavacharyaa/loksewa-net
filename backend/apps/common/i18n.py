import json
from functools import lru_cache
from pathlib import Path

from django.conf import settings

MESSAGES_DIR = settings.BASE_DIR / "messages"


@lru_cache(maxsize=2)
def _load(locale: str) -> dict:
    path = MESSAGES_DIR / f"{locale}.json"
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def t(locale: str, key: str) -> str:
    """Dotted-path lookup against messages/{locale}.json — the exact
    content from the original Next.js build's next-intl dictionaries,
    reused rather than re-translated through a gettext/.po toolchain this
    project has no other need for."""
    data = _load(locale if locale in ("ne", "en") else "ne")
    node = data
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return key  # visible fallback — a missing key is obvious, not blank
        node = node[part]
    return node if isinstance(node, str) else key
