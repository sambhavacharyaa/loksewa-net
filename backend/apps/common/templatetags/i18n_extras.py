from django import template

from apps.common.i18n import t as t_lookup

register = template.Library()


@register.simple_tag(takes_context=True)
def t(context, key: str) -> str:
    locale = context.get("locale", "ne")
    return t_lookup(locale, key)
