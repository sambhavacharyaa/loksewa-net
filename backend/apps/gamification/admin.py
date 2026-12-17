from django.contrib import admin

from . import services
from .models import (
    Badge,
    GamificationPeriod,
    GamificationSettings,
    Level,
    PeriodStatus,
    RedemptionStatus,
    Reward,
    RewardRedemption,
    UserBadge,
    UserGamificationProfile,
)


@admin.register(GamificationSettings)
class GamificationSettingsAdmin(admin.ModelAdmin):
    """A singleton — no add/delete, only ever one row to edit. Every
    point value and anti-abuse threshold in the whole system lives here,
    per the brief's "all values editable in site settings" requirement."""

    def has_add_permission(self, request):
        return not GamificationSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        from django.shortcuts import redirect

        obj = GamificationSettings.get_solo()
        return redirect("admin:gamification_gamificationsettings_change", obj.pk)


@admin.register(Level)
class LevelAdmin(admin.ModelAdmin):
    list_display = ("name_en", "name_ne", "min_points")
    ordering = ["min_points"]


@admin.register(Badge)
class BadgeAdmin(admin.ModelAdmin):
    list_display = ("slug", "name_en", "name_ne", "icon")


@admin.register(UserBadge)
class UserBadgeAdmin(admin.ModelAdmin):
    list_display = ("user", "badge", "times_earned", "first_earned_at", "last_earned_at")
    list_filter = ("badge",)
    search_fields = ("user__email", "user__username", "user__name")
    autocomplete_fields = ["user"]


@admin.register(UserGamificationProfile)
class UserGamificationProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "leaderboard_anonymous", "banned_from_leaderboard")
    list_filter = ("leaderboard_anonymous", "banned_from_leaderboard")
    search_fields = ("user__email", "user__username", "user__name")
    autocomplete_fields = ["user"]


@admin.register(Reward)
class RewardAdmin(admin.ModelAdmin):
    list_display = ("name_en", "category", "points_cost", "stock", "active")
    list_filter = ("active", "category")
    search_fields = ("name_en", "name_ne")


@admin.register(RewardRedemption)
class RewardRedemptionAdmin(admin.ModelAdmin):
    list_display = ("user", "reward", "points_cost_at_request", "status", "requested_at")
    list_filter = ("status",)
    search_fields = ("user__email", "user__username", "user__name")
    autocomplete_fields = ["user"]
    actions = ["approve_redemptions", "reject_redemptions"]
    readonly_fields = ("points_cost_at_request", "requested_at", "reviewed_at", "reviewed_by")

    @admin.action(description="Approve selected redemptions (deducts points now)")
    def approve_redemptions(self, request, queryset):
        approved, failed = 0, 0
        for redemption in queryset.filter(status=RedemptionStatus.PENDING):
            try:
                services.approve_redemption(redemption, request.user)
                approved += 1
            except ValueError as exc:
                failed += 1
                self.message_user(request, f"{redemption.user}: {exc}", level="WARNING")
        self.message_user(request, f"Approved {approved} redemption(s); {failed} skipped.")

    @admin.action(description="Reject selected redemptions")
    def reject_redemptions(self, request, queryset):
        rejected = 0
        for redemption in queryset.filter(status=RedemptionStatus.PENDING):
            services.reject_redemption(redemption, request.user, note="Rejected via admin bulk action")
            rejected += 1
        self.message_user(request, f"Rejected {rejected} redemption(s).")


@admin.register(GamificationPeriod)
class GamificationPeriodAdmin(admin.ModelAdmin):
    list_display = ("period_type", "period_key", "status", "starts_at", "ends_at")
    list_filter = ("period_type", "status")
    readonly_fields = ("period_type", "period_key", "starts_at", "ends_at", "snapshot", "reviewed_at", "reviewed_by")
    actions = ["approve_periods", "reject_periods"]

    @admin.action(description="Approve selected periods (pays winners, awards badges)")
    def approve_periods(self, request, queryset):
        approved, failed = 0, 0
        for period in queryset.filter(status=PeriodStatus.PENDING_REVIEW):
            try:
                services.approve_period(period, request.user)
                approved += 1
            except ValueError as exc:
                failed += 1
                self.message_user(request, f"{period}: {exc}", level="WARNING")
        self.message_user(request, f"Approved {approved} period(s); {failed} skipped.")

    @admin.action(description="Reject selected periods (nothing paid)")
    def reject_periods(self, request, queryset):
        rejected = 0
        for period in queryset.filter(status=PeriodStatus.PENDING_REVIEW):
            services.reject_period(period, request.user, note="Rejected via admin bulk action")
            rejected += 1
        self.message_user(request, f"Rejected {rejected} period(s).")
