import json

from celery import shared_task
from django.conf import settings
from pywebpush import WebPushException, webpush

from .models import PushSubscription


@shared_task
def notify_new_notice(notice_id: str) -> None:
    """Fired by NoticeAdmin's "approve & publish" action — never on the
    request path. A dead endpoint (gone browser, uninstalled PWA) is
    deleted rather than retried forever."""
    from apps.notices.models import Notice

    try:
        notice = Notice.objects.get(id=notice_id)
    except Notice.DoesNotExist:
        return

    for sub in PushSubscription.objects.all():
        title = notice.title_ne if sub.locale == "ne" else (notice.title_en or notice.title_ne)
        payload = json.dumps({"title": title, "url": f"/{sub.locale}/notices/{notice.slug}/"})
        try:
            webpush(
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": settings.VAPID_SUBJECT},
            )
        except WebPushException as exc:
            if exc.response is not None and exc.response.status_code in (404, 410):
                sub.delete()
