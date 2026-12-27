import json
from urllib.parse import urlparse

from django.core.cache import cache
from django.db.models import F
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Popup, PopupDailyStat
from .services import is_bot_user_agent

_EVENT_TO_FIELD = {
    "impression": "impressions",
    "dismiss": "dismissals",
    "install_accepted": "installs_accepted",
    "install_completed": "installs_completed",
}
_RATE_LIMIT_PER_MINUTE = 60


def _is_same_origin(request) -> bool:
    """`navigator.sendBeacon` can't attach a custom header, so this
    endpoint can't carry an X-CSRFToken — same-origin is checked from
    Origin/Referer instead, which a cross-site page can't forge (the
    browser sets these, not page JS)."""
    host = request.get_host()
    for header in ("HTTP_ORIGIN", "HTTP_REFERER"):
        value = request.META.get(header)
        if value:
            return urlparse(value).netloc == host
    # Same-origin requests from a real browser always send at least one
    # of these for a POST — no Origin and no Referer means either a very
    # old/unusual client or something not worth trusting either way.
    return False


@csrf_exempt  # see _is_same_origin — sendBeacon has no way to send a CSRF header
@require_POST
def popup_event(request):
    ip = request.META.get("REMOTE_ADDR") or "unknown"
    cache_key = f"popup_event_rl:{ip}"
    calls = cache.get(cache_key, 0)
    if calls >= _RATE_LIMIT_PER_MINUTE:
        return HttpResponse(status=429)
    cache.set(cache_key, calls + 1, timeout=60)

    if not _is_same_origin(request):
        return HttpResponseBadRequest("bad origin")

    if is_bot_user_agent(request.META.get("HTTP_USER_AGENT", "")):
        return JsonResponse({"ok": True})  # silently ignored, no reason to tell a bot it was spotted

    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return HttpResponseBadRequest("invalid JSON")

    popup_type = payload.get("type")
    event = payload.get("event")
    field = _EVENT_TO_FIELD.get(event)
    if not field:
        return HttpResponseBadRequest("unknown event")

    popup = Popup.objects.filter(type=popup_type, enabled=True).first()
    if popup is None:
        return JsonResponse({"ok": True})  # unknown/disabled popup — ignored, not an error

    today = timezone.localdate()
    stat, created = PopupDailyStat.objects.get_or_create(popup=popup, date=today, defaults={field: 1})
    if not created:
        PopupDailyStat.objects.filter(pk=stat.pk).update(**{field: F(field) + 1})

    response = JsonResponse({"ok": True})
    response["X-Robots-Tag"] = "noindex"
    return response
