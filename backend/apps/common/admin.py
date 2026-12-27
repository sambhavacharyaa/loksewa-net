from django.contrib import admin

from .models import JoinClick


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
