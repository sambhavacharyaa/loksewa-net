from django.utils.translation import get_language


def shell_context(request):
    """Available in every template — the shell (header, bottom nav) needs
    `locale` on nearly every page, so it's provided globally rather than
    passed explicitly from every single view."""
    return {"locale": get_language() or "ne"}
