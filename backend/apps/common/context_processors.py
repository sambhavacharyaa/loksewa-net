from django.utils.translation import get_language


def shell_context(request):
    """Available in every template — the shell (header, sidebars, bottom
    nav) needs this on nearly every page, so it's provided globally
    rather than passed explicitly from every single view."""
    context = {"locale": get_language() or "ne"}

    from apps.community.services import get_leaderboard

    context["sidebar_leaders"] = list(get_leaderboard(limit=5))

    if request.user.is_authenticated:
        from apps.community.services import get_user_total_points
        from apps.quiz.services import get_current_streak

        context["sidebar_streak"] = get_current_streak(request.user)
        context["sidebar_points"] = get_user_total_points(request.user)

    return context
