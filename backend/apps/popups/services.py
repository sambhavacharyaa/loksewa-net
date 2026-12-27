from django.core.cache import cache
from django.utils.translation import get_language

from apps.common.i18n import t

from .models import Popup, PopupSettings

CACHE_TTL_SECONDS = 300
_CONFIG_CACHE_KEY_FMT = "popups:config:v1:{locale}"

# Obvious, well-known bot UA substrings — not a serious bot-detection
# system, just enough to keep crawlers out of the impression/click counts
# (the same pragmatic bar as the rest of the site's analytics).
_BOT_UA_RE_PARTS = (
    "bot",
    "crawl",
    "spider",
    "slurp",
    "bingpreview",
    "facebookexternalhit",
    "whatsapp",
    "telegrambot",
    "pingdom",
    "uptimerobot",
    "headlesschrome",
)


def is_bot_user_agent(user_agent: str) -> bool:
    ua = (user_agent or "").lower()
    return any(part in ua for part in _BOT_UA_RE_PARTS)


def invalidate_popup_config_cache():
    cache.delete(_CONFIG_CACHE_KEY_FMT.format(locale="ne"))
    cache.delete(_CONFIG_CACHE_KEY_FMT.format(locale="en"))


def _localized(popup: Popup, field: str, locale: str) -> str:
    value = getattr(popup, f"{field}_{locale}", "") or getattr(popup, f"{field}_ne", "")
    return value


def _popup_payload(popup: Popup, locale: str) -> dict:
    return {
        "type": popup.type,
        "enabled": popup.enabled,
        "priority": popup.priority,
        "title": _localized(popup, "title", locale),
        "description": _localized(popup, "description", locale),
        "primaryButton": _localized(popup, "primary_button", locale),
        "maybeLater": _localized(popup, "maybe_later", locale),
        "link": popup.link_url,
        "logoUrl": popup.logo_override.url if popup.logo_override else "",
        "delayMinSeconds": popup.delay_min_seconds,
        "delayMaxSeconds": popup.delay_max_seconds,
        "snoozeDays": popup.snooze_days,
        "maxDismissals": popup.max_dismissals,
        "afterClickDays": popup.after_click_days,
        "device": popup.device_target,
        "startAt": popup.start_at.isoformat() if popup.start_at else None,
        "endAt": popup.end_at.isoformat() if popup.end_at else None,
        "includeOnlyPaths": popup.include_only_path_list(),
        "version": popup.version,
    }


def get_popup_config(locale: str | None = None) -> dict:
    """The JSON blob embedded in every page — cached 5 minutes per locale,
    invalidated immediately on any Popup/PopupSettings save (see
    apps/popups/signals.py), so an admin edit doesn't wait out the TTL."""
    locale = locale or get_language() or "ne"
    if locale not in ("ne", "en"):
        locale = "ne"
    cache_key = _CONFIG_CACHE_KEY_FMT.format(locale=locale)
    config = cache.get(cache_key)
    if config is not None:
        return config

    settings_row = PopupSettings.load()
    popups = list(Popup.objects.all().order_by("priority", "type"))
    config = {
        "enabled": settings_row.enabled,
        "maxPerSession": settings_row.max_per_session,
        "globalCooldownHours": settings_row.global_cooldown_hours,
        "excludedPaths": settings_row.excluded_path_list(),
        "excludeInAppBrowsers": settings_row.exclude_in_app_browsers,
        "popups": [_popup_payload(p, locale) for p in popups],
        # Static copy popups.js needs but that doesn't belong to any one
        # Popup row: the close button's aria-label, and the two-step
        # "Add to Home Screen" instructions shown instead of a real
        # install button on iOS Safari (which has no beforeinstallprompt).
        "closeLabel": t(locale, "common.close"),
        "iosShareLabel": t(locale, "popup.ios.step1"),
        "iosHomeScreenLabel": t(locale, "popup.ios.step2"),
    }
    cache.set(cache_key, config, CACHE_TTL_SECONDS)
    return config
