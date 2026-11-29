from django.contrib import admin

from .models import Notice, ReviewQueueItem


@admin.register(Notice)
class NoticeAdmin(admin.ModelAdmin):
    list_display = ("title_ne", "status", "published_at", "created_at")
    list_filter = ("status",)
    search_fields = ("title_ne", "title_en", "source_id")


@admin.register(ReviewQueueItem)
class ReviewQueueItemAdmin(admin.ModelAdmin):
    list_display = ("kind", "status", "created_at")
    list_filter = ("kind", "status")
