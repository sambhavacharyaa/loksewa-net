from django.shortcuts import get_object_or_404, render
from django.utils.translation import get_language

from apps.common.i18n import t
from apps.common.seo import plain_excerpt, safe_json_ld

from .models import Notice, NoticeStatus


def notice_detail(request, slug):
    notice = get_object_or_404(Notice, slug=slug, status=NoticeStatus.PUBLISHED)

    locale = get_language() or "ne"
    title = notice.title_ne if locale == "ne" else (notice.title_en or notice.title_ne)
    # The real, full title still shows on the page itself (the <h1> and
    # JSON-LD headline) — this truncation is only for the <title>/OG/
    # Twitter tags, which `seo_audit` measures against SEO.md's length
    # budget. Government notice titles routinely run 150+ characters
    # (several clauses joined by commas), well past it.
    short_title = plain_excerpt(title, 60 if locale == "en" else 50)
    if locale == "ne":
        body = notice.body_ne
    else:
        # There's no `body_en` at all (see the model) — only an optional
        # AI-written summary. Most scraped notices never get one, so
        # falling back only as far as `summary_ne` (also usually unset)
        # left the English page with a genuinely empty description/OG/
        # JSON-LD body — found by `seo_audit` reporting 0 for exactly
        # this field. `body_ne` (always populated by the scraper) is Nepali
        # text on an English page, not ideal, but a real description beats
        # an empty one; `seo.defaultDescription` is the last resort for the
        # rare notice with no body at all.
        body = notice.summary_en or notice.summary_ne or notice.body_ne
    fallback = t(locale, "seo.defaultDescription")
    # Two different budgets for the same underlying text: JSON-LD's
    # `description` has always used 300 here (plenty of room for a search
    # result's own rich-result rendering), but the HTML meta/OG/Twitter
    # tags need the much tighter ~155-char budget `seo_audit` checks for —
    # reusing the 300-char version for both was itself a bug this round
    # introduced and caught before it shipped.
    jsonld_description = plain_excerpt(body, 300) if body else fallback
    meta_description = plain_excerpt(body, 155 if locale == "en" else 130) if body else fallback

    schema = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": title,
        "description": jsonld_description,
        "url": request.build_absolute_uri(request.path),
        "publisher": {"@type": "Organization", "name": "लोकसेवा नेटवर्क"},
    }
    if notice.published_at:
        schema["datePublished"] = notice.published_at.isoformat()
    schema["dateModified"] = notice.updated_at.isoformat()

    return render(
        request,
        "notices/notice_detail.html",
        {
            "notice": notice,
            "seo_title": short_title,
            "seo_description": meta_description,
            "structured_data_json": safe_json_ld(schema),
        },
    )
