import json

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import PushSubscription


@csrf_exempt
@require_http_methods(["POST"])
def subscribe(request):
    try:
        body = json.loads(request.body)
        endpoint = body["endpoint"]
        p256dh = body["keys"]["p256dh"]
        auth = body["keys"]["auth"]
        locale = body.get("locale", "ne")
    except (KeyError, ValueError, TypeError):
        return JsonResponse({"error": "Invalid subscription"}, status=400)
    if locale not in ("ne", "en"):
        locale = "ne"

    PushSubscription.objects.update_or_create(
        endpoint=endpoint,
        defaults={
            "p256dh": p256dh,
            "auth": auth,
            "locale": locale,
            "user": request.user if request.user.is_authenticated else None,
        },
    )
    return JsonResponse({"ok": True})


@csrf_exempt
@require_http_methods(["POST"])
def unsubscribe(request):
    try:
        endpoint = json.loads(request.body)["endpoint"]
    except (KeyError, ValueError, TypeError):
        return JsonResponse({"error": "Invalid request"}, status=400)

    PushSubscription.objects.filter(endpoint=endpoint).delete()
    return JsonResponse({"ok": True})
