import uuid

from django.db import models

from apps.accounts.models import User


class PushSubscription(models.Model):
    """Web push (PLAN.md §9 Phase 1). user is nullable — a visitor can
    subscribe to notice alerts before ever signing in."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name="push_subscriptions")
    endpoint = models.URLField(max_length=1024, unique=True)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=255)
    locale = models.CharField(max_length=2, default="ne")
    created_at = models.DateTimeField(auto_now_add=True)
