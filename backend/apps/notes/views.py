import json

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import get_language
from django.views.decorators.http import require_POST

from apps.common.seo import plain_excerpt, robots_directive, safe_json_ld
from apps.exams.models import Exam

from .models import Chapter, ChapterProgress, ChapterStatus, MistakeReport, Paper
from .services import (
    MIN_SECONDS_BETWEEN_START_AND_SUBMIT,
    PASSING_SCORE,
    extract_toc,
    issue_quiz_start_token,
    search_chapters,
    submit_chapter_quiz,
)

_MISTAKE_REPORT_RATE_LIMIT_PER_HOUR = 5


def _redirect_to_ne(request):
    """Notes content only exists in Nepali — `/en/notes/...` 301s to the
    same path under `/ne/`, rather than existing as a real (thin,
    duplicate) English page.

    Also resets the `django_language` cookie to "ne" on the way out. Without
    this, a visitor who switches language while on a Notes page ends up with
    a cookie/URL mismatch (cookie says "en", but they're bounced back to
    `/ne/...`) — and Django's `set_language` view trusts the cookie, not the
    URL, to resolve the "current" language when translating a `next` URL. On
    the next switch attempt elsewhere (e.g. Rewards), it silently fails to
    translate `/ne/rewards/` (since it thinks the current language is "en")
    and redirects back to the same `/ne/` URL, leaving the switcher looking
    broken everywhere, not just on Notes.
    """
    if get_language() != "ne":
        response = redirect(f"/ne{request.path[len(f'/{get_language()}'):]}", permanent=True)
        response.set_cookie(
            settings.LANGUAGE_COOKIE_NAME,
            "ne",
            max_age=settings.LANGUAGE_COOKIE_AGE,
            path=settings.LANGUAGE_COOKIE_PATH,
            domain=settings.LANGUAGE_COOKIE_DOMAIN,
            secure=settings.LANGUAGE_COOKIE_SECURE,
            httponly=settings.LANGUAGE_COOKIE_HTTPONLY,
            samesite=settings.LANGUAGE_COOKIE_SAMESITE,
        )
        return response
    return None


def notes_list(request):
    redirect_response = _redirect_to_ne(request)
    if redirect_response:
        return redirect_response

    query = request.GET.get("q", "").strip()
    if query:
        results = search_chapters(query)
        return render(
            request,
            "notes/list.html",
            {
                "query": query,
                "results": results,
                "levels": None,
                "seo_robots": robots_directive(has_content=True, filtered=True),
            },
        )

    levels = (
        Exam.objects.filter(notes_papers__chapters__status=ChapterStatus.PUBLISHED)
        .distinct()
        .annotate(
            published_chapter_count=Count(
                "notes_papers__chapters", filter=Q(notes_papers__chapters__status=ChapterStatus.PUBLISHED), distinct=True
            )
        )
        .order_by("title_ne")
    )
    has_content = levels.exists()
    structured_data = safe_json_ld(
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "होमपेज", "item": settings.SITE_URL + "/ne/"},
                {"@type": "ListItem", "position": 2, "name": "नोट्स", "item": settings.SITE_URL + request.path},
            ],
        }
    )
    return render(
        request,
        "notes/list.html",
        {
            "query": "",
            "results": None,
            "levels": levels,
            "seo_robots": robots_directive(has_content=has_content),
            "structured_data_json": structured_data,
        },
    )


def notes_level(request, level_slug):
    redirect_response = _redirect_to_ne(request)
    if redirect_response:
        return redirect_response

    exam = get_object_or_404(Exam, slug=level_slug)
    papers = (
        Paper.objects.filter(exam=exam)
        .prefetch_related("chapters")
        .order_by("order")
    )
    papers_with_chapters = []
    total_published = 0
    for paper in papers:
        published_chapters = [c for c in paper.chapters.all() if c.status == ChapterStatus.PUBLISHED]
        published_chapters.sort(key=lambda c: c.order)
        total_published += len(published_chapters)
        papers_with_chapters.append((paper, published_chapters))

    if total_published == 0:
        raise Http404("No published chapters for this level yet")

    structured_data = safe_json_ld(
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "होमपेज", "item": settings.SITE_URL + "/ne/"},
                {"@type": "ListItem", "position": 2, "name": "नोट्स", "item": settings.SITE_URL + reverse("notes")},
                {"@type": "ListItem", "position": 3, "name": exam.title_ne, "item": settings.SITE_URL + request.path},
            ],
        }
    )
    return render(
        request,
        "notes/level.html",
        {
            "exam": exam,
            "papers_with_chapters": papers_with_chapters,
            "seo_robots": robots_directive(has_content=True),
            "structured_data_json": structured_data,
        },
    )


def _get_published_chapter_or_404(level_slug, chapter_slug):
    chapter = get_object_or_404(
        Chapter.objects.select_related("paper", "paper__exam"), paper__exam__slug=level_slug, slug=chapter_slug
    )
    if chapter.status != ChapterStatus.PUBLISHED:
        raise Http404("Not published")
    return chapter


def notes_chapter(request, level_slug, chapter_slug):
    redirect_response = _redirect_to_ne(request)
    if redirect_response:
        return redirect_response

    chapter = _get_published_chapter_or_404(level_slug, chapter_slug)
    exam = chapter.paper.exam

    siblings = list(
        Chapter.objects.filter(paper__exam=exam, status=ChapterStatus.PUBLISHED)
        .select_related("paper")
        .order_by("paper__order", "order")
    )
    index = next((i for i, c in enumerate(siblings) if c.id == chapter.id), None)
    prev_chapter = siblings[index - 1] if index is not None and index > 0 else None
    next_chapter = siblings[index + 1] if index is not None and index < len(siblings) - 1 else None

    toc = extract_toc(chapter.body_html)
    quiz_start_token = issue_quiz_start_token(chapter.id)

    already_completed = False
    if request.user.is_authenticated:
        already_completed = ChapterProgress.objects.filter(user=request.user, chapter=chapter).exists()

    structured_data = safe_json_ld(
        {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": chapter.title_ne,
            "description": chapter.meta_description or plain_excerpt(chapter.body_html),
            "inLanguage": "ne",
            "dateModified": chapter.content_updated_at.isoformat() if chapter.content_updated_at else None,
            "mainEntityOfPage": settings.SITE_URL + request.path,
        }
    )
    breadcrumb_json = safe_json_ld(
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "होमपेज", "item": settings.SITE_URL + "/ne/"},
                {"@type": "ListItem", "position": 2, "name": "नोट्स", "item": settings.SITE_URL + reverse("notes")},
                {
                    "@type": "ListItem",
                    "position": 3,
                    "name": exam.title_ne,
                    "item": settings.SITE_URL + reverse("notes_level", kwargs={"level_slug": exam.slug}),
                },
                {"@type": "ListItem", "position": 4, "name": chapter.title_ne, "item": settings.SITE_URL + request.path},
            ],
        }
    )
    return render(
        request,
        "notes/chapter.html",
        {
            "chapter": chapter,
            "exam": exam,
            "toc": toc,
            "prev_chapter": prev_chapter,
            "next_chapter": next_chapter,
            "mcqs": list(chapter.mcqs.all()),
            "mcqs_json": json.dumps(
                [
                    {
                        "id": str(m.id),
                        "question_ne": m.question_ne,
                        "options": m.options,
                        "correct_option_key": m.correct_option_key,
                        "explanation_ne": m.explanation_ne,
                    }
                    for m in chapter.mcqs.all()
                ],
                ensure_ascii=False,
            ).replace("</", "<\\/"),
            "quiz_start_token": quiz_start_token,
            "already_completed": already_completed,
            "min_seconds": MIN_SECONDS_BETWEEN_START_AND_SUBMIT,
            "passing_score": PASSING_SCORE,
            "seo_robots": robots_directive(has_content=True),
            "structured_data_json": structured_data,
            "breadcrumb_json": breadcrumb_json,
        },
    )


@require_POST
def notes_quiz_submit(request, level_slug, chapter_slug):
    chapter = _get_published_chapter_or_404(level_slug, chapter_slug)
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return HttpResponseBadRequest("invalid JSON")

    answers = payload.get("answers") or {}
    token = payload.get("token") or ""
    if not isinstance(answers, dict):
        return HttpResponseBadRequest("invalid answers")

    result = submit_chapter_quiz(request.user if request.user.is_authenticated else None, chapter, answers, token)
    return JsonResponse(result)


@require_POST
def notes_mark_read(request, level_slug, chapter_slug):
    if not request.user.is_authenticated:
        return HttpResponse(status=401)
    chapter = _get_published_chapter_or_404(level_slug, chapter_slug)
    ChapterProgress.objects.get_or_create(user=request.user, chapter=chapter)
    return JsonResponse({"ok": True})


@require_POST
def notes_mistake_report(request, level_slug, chapter_slug):
    chapter = _get_published_chapter_or_404(level_slug, chapter_slug)

    # Honeypot: a field real users never see or fill; a non-empty value
    # here means a bot filled every input blindly.
    if request.POST.get("website"):
        return JsonResponse({"ok": True})

    ip = request.META.get("REMOTE_ADDR") or "unknown"
    cache_key = f"notes_mistake_report_rl:{ip}"
    calls = cache.get(cache_key, 0)
    if calls >= _MISTAKE_REPORT_RATE_LIMIT_PER_HOUR:
        return HttpResponse(status=429)
    cache.set(cache_key, calls + 1, timeout=3600)

    message = (request.POST.get("message") or "").strip()
    if not message:
        return HttpResponseBadRequest("message required")
    contact = (request.POST.get("contact") or "").strip() or None

    MistakeReport.objects.create(chapter=chapter, message=message[:4000], contact=contact)
    return JsonResponse({"ok": True})
