from urllib.parse import quote

from django.conf import settings
from django.urls import reverse
from django.utils.translation import get_language


def shell_context(request):
    """Available in every template — the shell (header, sidebars, bottom
    nav) needs this on nearly every page, so it's provided globally
    rather than passed explicitly from every single view."""
    context = {
        "locale": get_language() or "ne",
        # Public key — safe in a page's HTML by design, it's what a
        # browser needs to encrypt push payloads against. The private
        # key never leaves settings/the worker process.
        "vapid_public_key": settings.VAPID_PUBLIC_KEY,
        # The canonical tag on every page — deliberately path-only (no
        # query string), so a search page's `?q=` variations and similar
        # all point back at one clean URL rather than each being its own
        # canonical. `quote()` because `request.path` is the decoded,
        # raw-Unicode form (needed for routing) — a Devanagari post/notice
        # slug would otherwise render a canonical/og:url that's a
        # different literal string than the same page's own sitemap
        # entry, which `reverse()` always percent-encodes per the sitemap
        # protocol's own RFC-3986 requirement. `hreflang_links` below
        # does the same for the same reason.
        "canonical_url": f"{settings.SITE_URL}{quote(request.path, safe='/')}",
        # Single source of truth for both URLs — the footer/sidebar social
        # icons and the community join banner all read from here, never a
        # hardcoded link, so one settings change updates every usage.
        # `go_*` is the click-tracked redirect (what a visitor clicks);
        # the plain URL is for the Organization JSON-LD `sameAs`, which
        # should name the real profile directly rather than a redirect.
        "whatsapp_group_url": settings.WHATSAPP_GROUP_URL,
        "telegram_group_url": settings.TELEGRAM_GROUP_URL,
        "go_whatsapp_url": reverse("go_redirect", kwargs={"channel": "whatsapp"}),
        "go_telegram_url": reverse("go_redirect", kwargs={"channel": "telegram"}),
        "community_event_url": reverse("community_event"),
        "community_prompt_enabled": settings.COMMUNITY_PROMPT_ENABLED,
        "community_prompt_next_page_seconds": settings.COMMUNITY_PROMPT_NEXT_PAGE_SECONDS,
        "community_prompt_first_visit_seconds": settings.COMMUNITY_PROMPT_FIRST_VISIT_SECONDS,
        "community_prompt_scroll_percent": settings.COMMUNITY_PROMPT_SCROLL_PERCENT,
        "community_prompt_returning_seconds": settings.COMMUNITY_PROMPT_RETURNING_SECONDS,
        "community_prompt_post_quiz_seconds": settings.COMMUNITY_PROMPT_POST_QUIZ_SECONDS,
        "community_prompt_snooze_days": settings.COMMUNITY_PROMPT_SNOOZE_DAYS,
        "community_member_count_text": settings.COMMUNITY_MEMBER_COUNT_TEXT,
        # Gates community-prompt.js's ?community_prompt=1/reset test
        # helpers — rendered only in DEBUG, so the query params alone
        # can't do anything on a production (DEBUG=False) deployment
        # even if someone tries them.
        "community_prompt_debug_helpers": settings.DEBUG,
    }

    from apps.gamification.services import get_leaderboard_view

    context["sidebar_leaders"] = get_leaderboard_view(period="all", limit=5)["rows"]

    if request.user.is_authenticated:
        from apps.community.services import get_user_total_points, list_favorites
        from apps.gamification.services import get_level_for_points
        from apps.quiz.services import get_current_streak

        points = get_user_total_points(request.user)
        context["sidebar_streak"] = get_current_streak(request.user)
        context["sidebar_points"] = points
        context["sidebar_level"] = get_level_for_points(points)
        context["sidebar_favorites"] = list_favorites(request.user, limit=5)

        if request.user.needs_profile_completion:
            from apps.exams.models import Exam

            context["profile_completion_exams"] = Exam.objects.all().order_by("title_ne")
    else:
        # Needed by the global sign-in modal (base.html), which has to
        # work from any page, not just the dedicated sign-in page.
        from apps.accounts.services import build_google_oauth_url

        context["google_url"] = build_google_oauth_url(request)

    return context
