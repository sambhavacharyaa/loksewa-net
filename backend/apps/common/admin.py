from django.contrib import admin

from .models import CommunityPromptStat, JoinClick


@admin.register(JoinClick)
class JoinClickAdmin(admin.ModelAdmin):
    list_display = ("date", "channel", "count")
    list_filter = ("channel", "date")
    date_hierarchy = "date"
    ordering = ["-date"]

    def has_add_permission(self, request):
        return False  # only ever written by the /go/<channel>/ redirect view

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(CommunityPromptStat)
class CommunityPromptStatAdmin(admin.ModelAdmin):
    list_display = ("date", "event", "count")
    list_filter = ("event", "date")
    date_hierarchy = "date"
    ordering = ["-date"]

    def has_add_permission(self, request):
        return False  # only ever written by the /community/event/ beacon view

    def has_change_permission(self, request, obj=None):
        return False
