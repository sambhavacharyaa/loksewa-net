import json

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, F, Q
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.views.decorators.http import require_POST

from apps.community.models import ContentStatus, Post
from apps.community.services import get_user_total_points, list_posts
from apps.exams.models import Exam
from apps.gamification.services import get_hall_of_fame, get_leaderboard_view
from apps.notices.models import Notice, NoticeStatus
from apps.questions.models import Question, QuestionStatus
from apps.quiz.models import MockTest
from apps.quiz.services import get_current_streak

from .models import CommunityPromptEvent, CommunityPromptStat, JoinClick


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
    "/community/event/",
]

_GO_TARGETS = {
    "whatsapp": lambda: settings.WHATSAPP_GROUP_URL,
    "telegram": lambda: settings.TELEGRAM_GROUP_URL,
}


def go_redirect(request, channel):
    """Every WhatsApp/Telegram button on the site — the community banner,
    the footer/sidebar social icons — points here instead of straight at
    the group URL, so a click can be counted without storing anything
    personal, and the redirect target is always one of the two settings
    above, never something a caller can control (no open-redirect)."""
    if channel not in _GO_TARGETS:
        raise Http404
    today = timezone.localdate()
    click, created = JoinClick.objects.get_or_create(date=today, channel=channel, defaults={"count": 1})
    if not created:
        JoinClick.objects.filter(pk=click.pk).update(count=F("count") + 1)
    response = redirect(_GO_TARGETS[channel]())
    response["X-Robots-Tag"] = "noindex"
    return response


_COMMUNITY_EVENT_WHITELIST = {choice.value for choice in CommunityPromptEvent}
_COMMUNITY_EVENT_RATE_LIMIT_PER_MINUTE = 30


@require_POST
def community_event(request):
    """A tiny analytics beacon for the community-join overlay's own
    funnel (sessions seen -> shown -> dismissed/joined), POSTed via
    `fetch(..., {keepalive: true})` from community-prompt.js. Real CSRF
    (not exempt, unlike /push/'s subscribe endpoint) since this always
    runs from a page that already has the csrftoken cookie set — no
    reason to weaken it just because the call is a background beacon.

    Rate-limited per IP via the cache (not persisted — this is a
    transient counter with a short TTL, not a stored record), separate
    from the stat rows themselves, which carry no IP/user/cookie id at
    all, same privacy shape as JoinClick."""
    ip = request.META.get("REMOTE_ADDR") or "unknown"
    cache_key = f"community_event_rl:{ip}"
    calls = cache.get(cache_key, 0)
    if calls >= _COMMUNITY_EVENT_RATE_LIMIT_PER_MINUTE:
        return HttpResponse(status=429)
    cache.set(cache_key, calls + 1, timeout=60)

    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return HttpResponseBadRequest("invalid JSON")

    event = payload.get("event")
    if event not in _COMMUNITY_EVENT_WHITELIST:
        return HttpResponseBadRequest("unknown event")

    today = timezone.localdate()
    stat, created = CommunityPromptStat.objects.get_or_create(date=today, event=event, defaults={"count": 1})
    if not created:
        CommunityPromptStat.objects.filter(pk=stat.pk).update(count=F("count") + 1)

    response = JsonResponse({"ok": True})
    response["X-Robots-Tag"] = "noindex"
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

    `notes` isn't listed: it's a permanent "coming soon" placeholder with
    no model behind it at all (see `notes()` above and its template's own
    `noindex, follow`), not a page with real content that happens to be
    empty right now. `quiz:index`, `quiz:mock_list` and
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

    add("home", "daily", "1.0")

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
        alternates = [{"hreflang": locale, "href": base + path} for locale, path in group["paths"].items()]
        alternates.append({"hreflang": "x-default", "href": base + group["paths"]["ne"]})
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
