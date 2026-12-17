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


def robots_directive(*, has_content: bool, filtered: bool = False) -> str:
    """`<meta name="robots">` value for a content-list page that can be
    genuinely empty (nothing published yet) or viewed through a
    query-string filter/sort (`?period=`, `?sort=`, ...) that isn't worth
    a separate indexed entry. Both cases stay `follow`: a thin or
    filtered view's links are still worth crawling, only the view itself
    isn't worth ranking on its own."""
    return "index, follow" if (has_content and not filtered) else "noindex, follow"
