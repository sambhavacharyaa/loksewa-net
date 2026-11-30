from django.shortcuts import get_object_or_404, render
from django.utils.translation import get_language

from apps.common.seo import plain_excerpt, safe_json_ld

from .models import Notice, NoticeStatus


def notice_detail(request, slug):
    notice = get_object_or_404(Notice, slug=slug, status=NoticeStatus.PUBLISHED)

    locale = get_language() or "ne"
    title = notice.title_ne if locale == "ne" else (notice.title_en or notice.title_ne)
    body = notice.body_ne if locale == "ne" else (notice.summary_en or notice.summary_ne)

    schema = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": title,
        "description": plain_excerpt(body, 300),
        "url": request.build_absolute_uri(request.path),
        "publisher": {"@type": "Organization", "name": "लोकसेवा नेटवर्क"},
    }
    if notice.published_at:
        schema["datePublished"] = notice.published_at.isoformat()
    schema["dateModified"] = notice.updated_at.isoformat()

    return render(
        request,
        "notices/notice_detail.html",
        {"notice": notice, "structured_data_json": safe_json_ld(schema)},
    )
