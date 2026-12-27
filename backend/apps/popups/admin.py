from django.contrib import admin
from django.db.models import Sum
from django.utils import timezone

from .models import Popup, PopupDailyStat, PopupSettings


@admin.register(PopupSettings)
class PopupSettingsAdmin(admin.ModelAdmin):
    list_display = ("__str__", "enabled", "max_per_session", "global_cooldown_hours")

    def has_add_permission(self, request):
        return not PopupSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        # Singleton — skip the list page and go straight to the one row's
        # change form, creating it on first visit if it doesn't exist yet.
        from django.shortcuts import redirect

        obj = PopupSettings.load()
        return redirect("admin:popups_popupsettings_change", obj.pk)


@admin.register(Popup)
class PopupAdmin(admin.ModelAdmin):
    list_display = ("type", "enabled", "priority", "device_target", "version", "updated_at")
    list_editable = ("enabled", "priority")
    fieldsets = (
        (None, {"fields": ("type", "enabled", "priority", "device_target")}),
        ("Copy (Nepali)", {"fields": ("title_ne", "description_ne", "primary_button_ne", "maybe_later_ne")}),
        ("Copy (English)", {"fields": ("title_en", "description_en", "primary_button_en", "maybe_later_en")}),
        ("Link & logo", {"fields": ("link_url", "logo_override")}),
        (
            "Timing & frequency",
            {
                "fields": (
                    "delay_min_seconds",
                    "delay_max_seconds",
                    "snooze_days",
                    "max_dismissals",
                    "after_click_days",
                )
            },
        ),
        ("Scheduling", {"fields": ("start_at", "end_at", "include_only_paths")}),
        ("Versioning", {"fields": ("version", "updated_at")}),
    )
    readonly_fields = ("updated_at",)

    def has_add_permission(self, request):
        return False  # exactly three rows, created by the data migration

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PopupDailyStat)
class PopupDailyStatAdmin(admin.ModelAdmin):
    list_display = ("date", "popup", "impressions", "clicks", "dismissals", "installs_accepted", "installs_completed")
    list_filter = ("popup", "date")
    date_hierarchy = "date"
    actions = ["reset_stats"]
    change_list_template = "admin/popups/popupdailystat/change_list.html"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.action(description="Reset stats for selected rows (requires confirmation)")
    def reset_stats(self, request, queryset):
        count = queryset.count()
        queryset.delete()
        self.message_user(request, f"Deleted {count} stat row(s).")

    def changelist_view(self, request, extra_context=None):
        today = timezone.localdate()
        windows = {"last_7_days": 7, "last_30_days": 30, "all_time": None}
        summary = []
        for popup in Popup.objects.all().order_by("priority", "type"):
            row = {"popup": popup, "windows": {}}
            for label, days in windows.items():
                qs = PopupDailyStat.objects.filter(popup=popup)
                if days is not None:
                    qs = qs.filter(date__gte=today - timezone.timedelta(days=days))
                agg = qs.aggregate(
                    impressions=Sum("impressions"),
                    clicks=Sum("clicks"),
                    dismissals=Sum("dismissals"),
                    installs_accepted=Sum("installs_accepted"),
                    installs_completed=Sum("installs_completed"),
                )
                impressions = agg["impressions"] or 0
                clicks = agg["clicks"] or 0
                ctr = round((clicks / impressions) * 100, 1) if impressions else 0.0
                row["windows"][label] = {
                    "impressions": impressions,
                    "clicks": clicks,
                    "dismissals": agg["dismissals"] or 0,
                    "installs_accepted": agg["installs_accepted"] or 0,
                    "installs_completed": agg["installs_completed"] or 0,
                    "ctr": ctr,
                }
            summary.append(row)
        extra_context = extra_context or {}
        extra_context["popup_stats_summary"] = summary
        return super().changelist_view(request, extra_context=extra_context)
