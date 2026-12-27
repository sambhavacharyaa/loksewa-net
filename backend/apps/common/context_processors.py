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
        "go_whatsapp_url": reverse("go_redirect", kwargs={"channel": "whatsapp"}),
        "go_telegram_url": reverse("go_redirect", kwargs={"channel": "telegram"}),
        "popup_event_url": reverse("popup_event"),
    }

    # The popup system's whole config (all 3 popups + the global settings
    # row), cached 5 min per locale — see apps/popups/services.py. Fetched
    # once and reused for both the JSON blob popups.js reads and the
    # Organization JSON-LD's `sameAs` links below, rather than querying
    # Popup twice per request.
    from apps.common.seo import safe_json_ld
    from apps.popups.services import get_popup_config

    popup_config = get_popup_config()
    context["popup_config_json"] = safe_json_ld({**popup_config, "debug": settings.DEBUG})
    _popup_links = {p["type"]: p["link"] for p in popup_config["popups"]}
    # whatsapp_group_url/telegram_group_url: the Organization JSON-LD's
    # `sameAs` wants the real profile URL directly, not the click-tracked
    # /go/ redirect.
    context["whatsapp_group_url"] = _popup_links.get("whatsapp", "")
    context["telegram_group_url"] = _popup_links.get("telegram", "")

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
