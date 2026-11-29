from django.contrib import admin
from django.utils import timezone

from .models import Notice, NoticeStatus, ReviewQueueItem, ReviewStatus


@admin.register(Notice)
class NoticeAdmin(admin.ModelAdmin):
    list_display = ("title_ne", "status", "published_at", "created_at")
    list_filter = ("status",)
    search_fields = ("title_ne", "title_en", "source_id")
    actions = ["approve_and_publish", "reject_notices"]

    @admin.action(description="Approve & publish selected notices")
    def approve_and_publish(self, request, queryset):
        to_publish = queryset.exclude(status=NoticeStatus.PUBLISHED)
        count = to_publish.count()
        for notice in to_publish:
            notice.status = NoticeStatus.PUBLISHED
            if notice.published_at is None:
                notice.published_at = timezone.now()
            notice.save()
            from apps.notifications.tasks import notify_new_notice

            notify_new_notice.delay(str(notice.id))
        self.message_user(request, f"Published {count} notice(s) and queued push notifications.")

    @admin.action(description="Reject selected notices")
    def reject_notices(self, request, queryset):
        count = queryset.update(status=NoticeStatus.REJECTED)
        self.message_user(request, f"Rejected {count} notice(s).")


@admin.register(ReviewQueueItem)
class ReviewQueueItemAdmin(admin.ModelAdmin):
    list_display = ("kind", "status", "created_at", "reviewed_by")
    list_filter = ("kind", "status")
    actions = ["approve_items", "reject_items"]

    @admin.action(description="Approve selected review items")
    def approve_items(self, request, queryset):
        count = queryset.filter(status=ReviewStatus.PENDING).update(
            status=ReviewStatus.APPROVED, reviewed_by=request.user
        )
        self.message_user(request, f"Approved {count} item(s).")

    @admin.action(description="Reject/dismiss selected review items")
    def reject_items(self, request, queryset):
        count = queryset.filter(status=ReviewStatus.PENDING).update(
            status=ReviewStatus.REJECTED, reviewed_by=request.user
        )
        self.message_user(request, f"Rejected {count} item(s).")
