from django.conf import settings
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import translation

from apps.community.models import ContentStatus, Post
from apps.community.services import get_user_total_points, list_posts
from apps.exams.models import Exam
from apps.notices.models import Notice, NoticeStatus
from apps.questions.models import Question, QuestionStatus
from apps.quiz.services import get_current_streak


def home(request):
    published_notices = Notice.objects.filter(status=NoticeStatus.PUBLISHED).order_by("-published_at")[:5]
    has_questions = Question.objects.filter(status=QuestionStatus.PUBLISHED).exists()
    recent_posts = list_posts(limit=10, user=request.user)
    exams = Exam.objects.annotate(
        question_count=Count(
            "syllabus_nodes__questions",
            filter=Q(syllabus_nodes__questions__status=QuestionStatus.PUBLISHED),
            distinct=True,
        )
    ).order_by("title_ne")

    streak = 0
    points = 0
    if request.user.is_authenticated:
        streak = get_current_streak(request.user)
        points = get_user_total_points(request.user)

    return render(
        request,
        "home.html",
        {
            "notices": published_notices,
            "has_questions": has_questions,
            "posts": recent_posts,
            "exams": exams,
            "streak": streak,
            "points": points,
        },
    )


def notes(request):
    return render(request, "notes.html")


def service_worker(request):
    """Served at the site root (`/sw.js`), not under `/static/`, even
    though the file itself lives in `static/`: a service worker's default
    scope is the directory it's served from, and `/static/` would never
    cover the app pages it needs to find in `clients.matchAll()` when a
    notification is clicked."""
    with open(settings.BASE_DIR / "static" / "sw.js") as f:
        return HttpResponse(f.read(), content_type="application/javascript")


# Login-required/action/admin paths have no indexable content for a bot to
# see anyway — disallowed here purely as crawl-budget hygiene, not as the
# mechanism that keeps anything out of the index (that's each page's own
# `<meta name="robots">`, which needs the page to actually be crawled to
# be seen and honored in the first place).
_ROBOTS_DISALLOW = [
    "/admin/",
    "/accounts/",
    "/push/",
]
_ROBOTS_DISALLOW_PER_LOCALE = [
    "community/new/",
    "community/favorites/",
    "community/post/*/comment/",
    "community/post/*/vote/",
    "community/post/*/favorite/",
    "community/comment/*/vote/",
    "community/report/",
    "quiz/daily/",
    "quiz/topic/",
    "quiz/mocks/*/",
    "quiz/attempt/",
    "quiz/result/",
]


def robots_txt(request):
    lines = ["User-agent: *"]
    lines += [f"Disallow: {path}" for path in _ROBOTS_DISALLOW]
    for locale in ("ne", "en"):
        lines += [f"Disallow: /{locale}/{path}" for path in _ROBOTS_DISALLOW_PER_LOCALE]
    lines.append("")
    lines.append(f"Sitemap: {settings.SITE_URL}{reverse('sitemap')}")
    return HttpResponse("\n".join(lines), content_type="text/plain")


def sitemap_xml(request):
    """Hand-rolled rather than `django.contrib.sitemaps`, which wants the
    Sites framework for building absolute URLs — this project already has
    `SITE_URL` for exactly that (used for magic-link emails too), so
    pulling in Sites just to re-derive what's already configured would be
    a second source of truth for the same value."""
    base = settings.SITE_URL
    urls = []

    def add(path_name, changefreq, priority, lastmod=None, kwargs=None):
        for locale in ("ne", "en"):
            with translation.override(locale):
                path = reverse(path_name, kwargs=kwargs)
            urls.append(
                {
                    "loc": base + path,
                    "lastmod": lastmod,
                    "changefreq": changefreq,
                    "priority": priority,
                }
            )

    add("home", "daily", "1.0")
    add("quiz:index", "weekly", "0.8")
    add("quiz:mock_list", "weekly", "0.6")
    add("notes", "monthly", "0.4")
    add("community:leaderboard", "daily", "0.5")

    for notice in Notice.objects.filter(status=NoticeStatus.PUBLISHED).order_by("-published_at"):
        add("notices:detail", "monthly", "0.7", lastmod=notice.updated_at, kwargs={"slug": notice.slug})

    for post in Post.objects.filter(status=ContentStatus.VISIBLE).order_by("-created_at"):
        add("community:post_detail", "weekly", "0.6", lastmod=post.updated_at, kwargs={"slug": post.slug})

    return render(request, "sitemap.xml", {"urls": urls}, content_type="application/xml")
