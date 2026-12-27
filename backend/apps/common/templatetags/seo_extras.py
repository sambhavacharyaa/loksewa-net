from urllib.parse import quote

from django import template
from django.conf import settings
from django.utils.html import format_html_join

from apps.common.seo import plain_excerpt

register = template.Library()

LOCALES = ("ne", "en")


@register.filter
def meta_excerpt(value, length=160):
    """Plain-text excerpt for a `<meta name="description">`/OG description
    — see `apps.common.seo.plain_excerpt`."""
    return plain_excerpt(value, length)


@register.simple_tag(takes_context=True)
def hreflang_links(context):
    """Alternate-language `<link>` tags for the current page. Only
    emitted for pages under `i18n_patterns` (path starts with `/ne/` or
    `/en/`) — `accounts/`, `admin/`, `push/` etc. have no per-locale twin
    to point to, and pointing hreflang at a page that 404s in the other
    locale would be worse than not declaring it at all."""
    request = context["request"]
    segments = request.path.split("/", 2)
    if len(segments) < 2 or segments[1] not in LOCALES:
        return ""
    # Notes content only exists in Nepali — `/en/notes/...` is a 301 to
    # the `/ne/...` page, not a real twin, so there's no second locale to
    # declare an alternate for.
    if len(segments) > 2 and (segments[2] == "notes" or segments[2].startswith("notes/")):
        return ""
    # `quote()` for the same reason `canonical_url` needs it (see
    # `context_processors.shell_context`): `request.path` is raw Unicode,
    # but the sitemap's `reverse()`-built URL for this same page is
    # percent-encoded, and the two need to agree on one literal string.
    rest = quote(segments[2], safe="/") if len(segments) > 2 else ""
    base = settings.SITE_URL.rstrip("/")
    rows = [(locale, f"{base}/{locale}/{rest}") for locale in LOCALES]
    # Nepali is this project's default/source-of-truth locale (PLAN.md §12).
    rows.append(("x-default", f"{base}/ne/{rest}"))
    return format_html_join("\n  ", '<link rel="alternate" hreflang="{}" href="{}" />', rows)
