from django import template
from django.utils import timezone

from apps.common.i18n import t as t_lookup

register = template.Library()


@register.simple_tag(takes_context=True)
def t(context, key: str) -> str:
    locale = context.get("locale", "ne")
    return t_lookup(locale, key)


@register.simple_tag(takes_context=True)
def friendly_datetime(context, value):
    """Today/Yesterday for a post or comment timestamp, falling back to
    a plain date once it's further back — a raw "2026-12-18 09:41" isn't
    worth parsing at a glance while skimming a feed."""
    if not value:
        return ""
    locale = context.get("locale", "ne")
    local_value = timezone.localtime(value)
    delta_days = (timezone.localdate() - local_value.date()).days
    if delta_days == 0:
        return f"{t_lookup(locale, 'common.today')}, {local_value.strftime('%H:%M')}"
    if delta_days == 1:
        return f"{t_lookup(locale, 'common.yesterday')}, {local_value.strftime('%H:%M')}"
    return local_value.strftime("%Y-%m-%d")
