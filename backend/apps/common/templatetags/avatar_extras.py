from django import template
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def render_avatar(name: str | None, avatar_url: str | None, size: str = "2.375rem", font_size: str = "") -> str:
    """One avatar circle, used everywhere a user's picture shows up —
    an uploaded/OAuth image if there is one, otherwise the same
    initial-letter fallback the app has always used. Takes plain
    strings rather than a User instance so it works equally from a
    real model instance (`user.avatar_url`) or a `.values()` dict row
    (`row["avatar_url"]`, built in Python since a dict row has no
    properties of its own)."""
    style = f"width:{size};height:{size}"
    if font_size:
        style += f";font-size:{font_size}"
    if avatar_url:
        return format_html(
            '<img src="{}" alt="" class="avatar" style="{};object-fit:cover" />', avatar_url, style
        )
    initial = (name or "?")[0].upper()
    return format_html('<span class="avatar" style="{}">{}</span>', style, initial)
