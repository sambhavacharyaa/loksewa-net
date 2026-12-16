from django.contrib import admin
from django.utils import timezone

from .models import Notice, NoticeStatus, ReviewKind, ReviewQueueItem, ReviewStatus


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

    @admin.action(description="Approve selected review items (hides reported content)")
    def approve_items(self, request, queryset):
        from apps.community.models import Comment, ContentStatus, Post

        items = list(queryset.filter(status=ReviewStatus.PENDING))
        hidden = 0
        for item in items:
            if item.kind == ReviewKind.CONTENT_REPORT:
                # "Approve" on a content report means the report was
                # right — act on it here rather than leaving the admin
                # to separately go find and hide the same post/comment
                # by hand.
                target_kind = item.payload.get("target_kind")
                ref_id = item.payload.get("ref_id")
                model = {"post": Post, "comment": Comment}.get(target_kind)
                if model and ref_id:
                    hidden += model.objects.filter(id=ref_id).update(status=ContentStatus.HIDDEN)
            item.status = ReviewStatus.APPROVED
            item.reviewed_by = request.user
            item.reviewed_at = timezone.now()
            item.save(update_fields=["status", "reviewed_by", "reviewed_at"])
        message = f"Approved {len(items)} item(s)."
        if hidden:
            message += f" Hid {hidden} reported post/comment(s)."
        self.message_user(request, message)

    @admin.action(description="Reject/dismiss selected review items")
    def reject_items(self, request, queryset):
        count = queryset.filter(status=ReviewStatus.PENDING).update(
            status=ReviewStatus.REJECTED, reviewed_by=request.user
        )
        self.message_user(request, f"Rejected {count} item(s).")
