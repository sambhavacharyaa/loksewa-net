import json
import re

from django.utils.html import strip_tags


def plain_excerpt(value: str, length: int = 160) -> str:
    """Plain-text excerpt for a meta description/OG description/JSON-LD
    body — strips markup, collapses newlines/runs of whitespace into
    single spaces, and cuts at a word boundary rather than mid-word."""
    text = re.sub(r"\s+", " ", strip_tags(value or "")).strip()
    if len(text) <= length:
        return text
    return text[: length].rsplit(" ", 1)[0] + "…"


def safe_json_ld(data: dict) -> str:
    """JSON-LD for a `<script type="application/ld+json">` block — plain
    `json.dumps`, with `</` defused so a post title/body that happens to
    contain a literal "</script>" can't break out of the script tag."""
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
