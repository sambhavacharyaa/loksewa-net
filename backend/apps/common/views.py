from django.conf import settings
from django.db.models import Count, F, Q
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.http import url_has_allowed_host_and_scheme

from apps.community.models import ContentStatus, Post
from apps.community.services import get_user_total_points, list_posts
from apps.exams.models import Exam
from apps.gamification.services import get_hall_of_fame, get_leaderboard_view
from apps.notices.models import Notice, NoticeStatus
from apps.questions.models import Question, QuestionStatus
from apps.quiz.models import MockTest
from apps.quiz.services import get_current_streak

from .models import JoinClick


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


def service_worker(request):
    """Served at the site root (`/sw.js`), not under `/static/`, even
    though the file itself lives in `static/`: a service worker's default
    scope is the directory it's served from, and `/static/` would never
    cover the app pages it needs to find in `clients.matchAll()` when a
    notification is clicked."""
    with open(settings.BASE_DIR / "static" / "sw.js") as f:
        return HttpResponse(f.read(), content_type="application/javascript")


def manifest_json(request):
    with open(settings.BASE_DIR / "static" / "manifest.json") as f:
        return HttpResponse(f.read(), content_type="application/manifest+json")


# Login-required/action/admin paths have no indexable content for a bot to
# see anyway — disallowed here purely as crawl-budget hygiene, not as the
# mechanism that keeps anything out of the index (that's each page's own
# `<meta name="robots">`, which needs the page to actually be crawled to
# be seen and honored in the first place).
#
# `/accounts/` itself is deliberately NOT a blanket disallow (it used to be,
# see SEO.md's own note on this): that also caught `/accounts/u/<username>/`,
# the public profile page, which carries its own `noindex, follow` — but a
# page Google can't crawl can still turn up as a bare, snippet-less URL
# if something links to it, instead of being cleanly suppressed, which
# only actually crawling it and reading the meta tag prevents. Listing the
# real private/action paths individually leaves `/accounts/u/` reachable.
_ROBOTS_DISALLOW = [
    "/admin/",
    "/accounts/sign-in/",
    "/accounts/google/",
    "/accounts/magic-link/",
    "/accounts/sign-out/",
    "/accounts/you/",
    "/push/",
    "/go/",
    "/popups/",
]

def go_redirect(request, channel):
    """Every WhatsApp/Telegram button on the site - the popup system, the
    footer/sidebar social icons - points here instead of straight at the
    group URL, so a click can be counted without storing anything
    personal. The redirect target is read from the matching Popup row
    (one source of truth, editable in admin), never something a caller
    can control (no open-redirect)."""
    from apps.popups.models import Popup, PopupDailyStat, PopupType

    if channel not in (PopupType.WHATSAPP, PopupType.TELEGRAM):
        raise Http404
    popup = Popup.objects.filter(type=channel).first()
    if popup is None or not popup.link_url:
        raise Http404
    today = timezone.localdate()
    click, created = JoinClick.objects.get_or_create(date=today, channel=channel, defaults={"count": 1})
    if not created:
        JoinClick.objects.filter(pk=click.pk).update(count=F("count") + 1)
    # The popup system's own click count, for its admin stats view —
    # tracked here rather than from a client-side beacon, so a click
    # that opens a new tab and abandons this one is never missed (see
    # PERFORMANCE/TRACKING notes: clicks are counted once, server-side).
    stat, stat_created = PopupDailyStat.objects.get_or_create(popup=popup, date=today, defaults={"clicks": 1})
    if not stat_created:
        PopupDailyStat.objects.filter(pk=stat.pk).update(clicks=F("clicks") + 1)
    response = redirect(popup.link_url)
    response["X-Robots-Tag"] = "noindex"
    return response


def set_language_view(request):
    """Replaces django.conf.urls.i18n's set_language view (same URL name,
    so `{% url 'set_language' %}` in templates needed no changes).

    Django's built-in view decides the *current* language of `next` by
    calling `resolve()` on it, which only works if the request's own
    active language (derived from the session/cookie, since this URL has
    no locale prefix of its own) happens to still match `next`'s actual
    `/ne/` or `/en/` prefix. Any page that changes the cookie without the
    visitor explicitly asking to switch (e.g. Notes redirecting to `/ne/`
    because its content is Nepali-only) desyncs the two, and from then on
    the built-in view silently redirects back to the same URL instead of
    switching — reported twice now as "I can't switch languages anymore"
    even on pages that have nothing to do with Notes.

    This version never asks what the *current* language is: it reads the
    target language straight off `next` itself (the literal URL of the
    page the switch button was clicked on, always accurate) and just
    swaps that prefix, so a stale cookie/session can't break it."""
    lang_code = request.POST.get("language") or request.GET.get("language")
    next_url = request.POST.get("next") or request.GET.get("next") or "/"
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = "/"

    valid_codes = dict(settings.LANGUAGES)
    if lang_code not in valid_codes:
        return redirect(next_url)

    path = next_url
    for code in valid_codes:
        if path == f"/{code}" or path.startswith(f"/{code}/"):
            path = path[len(code) + 1 :] or "/"
            break
    new_url = f"/{lang_code}{path}"

    response = redirect(new_url)
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME,
        lang_code,
        max_age=settings.LANGUAGE_COOKIE_AGE,
        path=settings.LANGUAGE_COOKIE_PATH,
        domain=settings.LANGUAGE_COOKIE_DOMAIN,
        secure=settings.LANGUAGE_COOKIE_SECURE,
        httponly=settings.LANGUAGE_COOKIE_HTTPONLY,
        samesite=settings.LANGUAGE_COOKIE_SAMESITE,
    )
    return response


_ROBOTS_DISALLOW_PER_LOCALE = [
    "community/new/",
    "community/favorites/",
    "community/post/*/edit/",
    "community/post/*/delete/",
    "community/post/*/comment/",
    "community/post/*/vote/",
    "community/post/*/favorite/",
    "community/comment/*/edit/",
    "community/comment/*/delete/",
    "community/comment/*/vote/",
    "community/report/",
    "quiz/daily/",
    "quiz/topic/",
    "quiz/mocks/*/",
    "quiz/attempt/",
    "quiz/result/",
    # Blocks the whole rewards tree as a prefix match, including
    # `rewards/<uuid>/redeem/` — no separate entry needed for that.
    "rewards/",
    # The notes list/level/chapter pages themselves stay crawlable — only
    # their POST-only action endpoints are blocked here.
    "notes/*/*/quiz/submit/",
    "notes/*/*/mark-read/",
    "notes/*/*/report/",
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
    a second source of truth for the same value.

    Every entry is added once per locale with a reciprocal `<xhtml:link
    rel="alternate">` to its sibling and to `x-default` (Nepali — this
    project's source-of-truth locale, same as the `hreflang_links`
    templatetag) — the sitemap's own equivalent of the per-page hreflang
    tags, not a second, independent mechanism.

    `notes:*` entries are ne-only (added via `add_ne_only`, not `add`):
    the English notes URLs are a 301 to their `/ne/` twin, not a real
    second page, so there's nothing to reciprocally alternate with —
    same reasoning as `hreflang_links`'s own notes exception.
    `quiz:index`, `quiz:mock_list` and
    `community:leaderboard` ARE conditional — real pages that can
    currently have nothing in them (confirmed against the live dev DB
    while building this: zero leaderboard/Hall-of-Fame rows today) stay
    out of the sitemap until there's something on them to rank, exactly
    mirroring each one's own `seo_robots` thin-content check in its view,
    not a separate judgment call made twice."""
    base = settings.SITE_URL
    groups = []

    def add(path_name, changefreq, priority, lastmod=None, kwargs=None):
        paths = {}
        for locale in ("ne", "en"):
            with translation.override(locale):
                paths[locale] = reverse(path_name, kwargs=kwargs)
        groups.append({"paths": paths, "changefreq": changefreq, "priority": priority, "lastmod": lastmod})

    def add_ne_only(path_name, changefreq, priority, lastmod=None, kwargs=None):
        with translation.override("ne"):
            path = reverse(path_name, kwargs=kwargs)
        groups.append({"paths": {"ne": path}, "changefreq": changefreq, "priority": priority, "lastmod": lastmod})

    add("home", "daily", "1.0")

    from apps.notes.models import Chapter as NotesChapter
    from apps.notes.models import ChapterStatus as NotesChapterStatus

    published_chapters = NotesChapter.objects.filter(status=NotesChapterStatus.PUBLISHED).select_related(
        "paper", "paper__exam"
    )
    if published_chapters.exists():
        add_ne_only("notes", "weekly", "0.7")
        for exam_slug in published_chapters.values_list("paper__exam__slug", flat=True).distinct():
            add_ne_only("notes_level", "weekly", "0.6", kwargs={"level_slug": exam_slug})
        for chapter in published_chapters:
            add_ne_only(
                "notes_chapter",
                "monthly",
                "0.7",
                lastmod=chapter.content_updated_at,
                kwargs={"level_slug": chapter.paper.exam.slug, "chapter_slug": chapter.slug},
            )

    if Question.objects.filter(status=QuestionStatus.PUBLISHED).exists():
        add("quiz:index", "weekly", "0.8")

    if MockTest.objects.exists():
        add("quiz:mock_list", "weekly", "0.6")

    if get_leaderboard_view(period="all", limit=1)["rows"] or get_hall_of_fame().exists():
        add("community:leaderboard", "daily", "0.5")

    for notice in Notice.objects.filter(status=NoticeStatus.PUBLISHED).order_by("-published_at"):
        add("notices:detail", "monthly", "0.7", lastmod=notice.updated_at, kwargs={"slug": notice.slug})

    for post in Post.objects.filter(status=ContentStatus.VISIBLE).order_by("-created_at"):
        add("community:post_detail", "weekly", "0.6", lastmod=post.updated_at, kwargs={"slug": post.slug})

    urls = []
    for group in groups:
        if len(group["paths"]) > 1:
            alternates = [{"hreflang": locale, "href": base + path} for locale, path in group["paths"].items()]
            alternates.append({"hreflang": "x-default", "href": base + group["paths"]["ne"]})
        else:
            # ne-only entry (notes): no reciprocal twin, so no alternates —
            # matches `hreflang_links`'s own notes exception.
            alternates = []
        for path in group["paths"].values():
            urls.append(
                {
                    "loc": base + path,
                    "lastmod": group["lastmod"],
                    "changefreq": group["changefreq"],
                    "priority": group["priority"],
                    "alternates": alternates,
                }
            )

    return render(request, "sitemap.xml", {"urls": urls}, content_type="application/xml")


def quiz_fx_dev(request):
    """Dev-only tuning page for the quiz sound/haptics module — only
    registered in urls.py when settings.DEBUG, so it 404s in production
    rather than needing a second guard here."""
    return render(request, "dev/quiz_fx.html")
