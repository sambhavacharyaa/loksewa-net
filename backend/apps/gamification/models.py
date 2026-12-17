import uuid

from django.db import models

from apps.accounts.models import User


class GamificationSettings(models.Model):
    """Singleton (always pk=1) holding every point value and anti-abuse
    threshold this app uses — admin-editable in Django admin instead of
    hardcoded, per the brief. `get_solo()` is the only way code should
    ever read these."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)

    quiz_completed_points = models.IntegerField(default=10)
    quiz_bonus_80_points = models.IntegerField(default=10)
    quiz_perfect_bonus_points = models.IntegerField(default=20)

    streak_daily_points = models.IntegerField(default=5)
    streak_7day_bonus_points = models.IntegerField(default=50)

    weekly_top1_points = models.IntegerField(default=100)
    weekly_top2_points = models.IntegerField(default=50)
    weekly_top3_points = models.IntegerField(default=25)

    solution_marked_enabled = models.BooleanField(default=False)
    solution_marked_points = models.IntegerField(default=15)

    # Anti-abuse
    default_min_seconds_to_score = models.IntegerField(
        default=5, help_text="Ignore a quiz completion faster than this many seconds (per-quiz override: MockTest.min_seconds_to_score)."
    )
    max_scored_quizzes_per_day = models.IntegerField(default=20)

    show_coming_soon_reward_tile = models.BooleanField(
        default=True, help_text="Show a dashed 'Coming soon' tile in the rewards store when there are fewer than 6 active rewards."
    )

    class Meta:
        verbose_name = "Gamification settings"
        verbose_name_plural = "Gamification settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls) -> "GamificationSettings":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return "Gamification settings"


class Level(models.Model):
    """5 levels by total lifetime points. `min_points` decides rank order
    (not a separate `sort_order` — there's no case where a level's
    threshold and its rank in the ladder should ever disagree)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name_ne = models.CharField(max_length=50)
    name_en = models.CharField(max_length=50)
    min_points = models.IntegerField(unique=True)

    class Meta:
        ordering = ["min_points"]

    def __str__(self):
        return f"{self.name_en} ({self.min_points}+)"


class Badge(models.Model):
    """The 6 badges from the brief. `slug` is the fixed identifier code
    awards against — admins can edit the display copy, but can't define
    wholly new auto-awarded badge types without a code change (same
    tradeoff this app already makes for Exam/SyllabusNode seed data)."""

    slug = models.SlugField(primary_key=True, max_length=40)
    name_ne = models.CharField(max_length=80)
    name_en = models.CharField(max_length=80)
    description_ne = models.CharField(max_length=255, blank=True)
    description_en = models.CharField(max_length=255, blank=True)
    icon = models.CharField(max_length=40, default="icon-star", help_text="Sprite icon id from base.html, e.g. icon-flame")

    def __str__(self):
        return self.name_en


class UserBadge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="badges")
    badge = models.ForeignKey(Badge, on_delete=models.CASCADE, related_name="holders")
    times_earned = models.IntegerField(default=1)
    first_earned_at = models.DateTimeField(auto_now_add=True)
    last_earned_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "badge"], name="user_badge_unique")]


class UserGamificationProfile(models.Model):
    """Per-user policy flags that don't belong on the core `User` model —
    opt-out-of-leaderboard and the admin ban toggle are both specific to
    this app, not identity."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True, related_name="gamification_profile")
    leaderboard_anonymous = models.BooleanField(default=False)
    banned_from_leaderboard = models.BooleanField(default=False)

    @classmethod
    def get_or_create_for(cls, user: User) -> "UserGamificationProfile":
        obj, _ = cls.objects.get_or_create(user=user)
        return obj

    def __str__(self):
        return f"{self.user} profile"


class RewardCategory(models.TextChoices):
    STUDY = "study", "Study"
    PROFILE = "profile", "Profile"
    PERKS = "perks", "Perks"


class Reward(models.Model):
    """One catalogue entry — e.g. 'Premium notes, 30 days', 'Custom
    flair'. `stock` null = unlimited; 0 = out of stock; redemption never
    decrements it automatically (an admin controls stock explicitly,
    same as everything else here being admin-gated rather than
    automatic). `category` is optional — an uncategorized reward still
    shows under "All" in the store, just not under a specific chip."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name_ne = models.CharField(max_length=120)
    name_en = models.CharField(max_length=120)
    description_ne = models.CharField(max_length=500, blank=True)
    description_en = models.CharField(max_length=500, blank=True)
    category = models.CharField(max_length=10, choices=RewardCategory.choices, blank=True)
    image = models.ImageField(upload_to="rewards/", null=True, blank=True, help_text="Optional — falls back to a category icon when empty.")
    points_cost = models.PositiveIntegerField()
    stock = models.PositiveIntegerField(null=True, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["points_cost"]

    def __str__(self):
        return self.name_en

    @property
    def icon(self) -> str:
        return {"study": "icon-notes", "profile": "icon-user", "perks": "icon-gift"}.get(self.category, "icon-star")


class RedemptionStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class RewardRedemption(models.Model):
    """A request, not a purchase — points are deducted (a negative
    Contribution row, kind="reward_redeemed") only when an admin approves
    it, per the brief's 'no automatic cash payouts, nothing happens until
    an admin approves it' rule."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reward_redemptions")
    reward = models.ForeignKey(Reward, on_delete=models.CASCADE, related_name="redemptions")
    points_cost_at_request = models.PositiveIntegerField()  # snapshot — a later catalogue price change shouldn't retroactively change this request
    status = models.CharField(max_length=10, choices=RedemptionStatus.choices, default=RedemptionStatus.PENDING)
    admin_note = models.CharField(max_length=500, blank=True)
    requested_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        ordering = ["-requested_at"]


class PeriodType(models.TextChoices):
    WEEKLY = "weekly", "Weekly"
    MONTHLY = "monthly", "Monthly"


class PeriodStatus(models.TextChoices):
    PENDING_REVIEW = "pending_review", "Pending review"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class GamificationPeriod(models.Model):
    """One row per closed week/month. Created as `pending_review` by the
    close job with a `snapshot` of the top 3 and any abuse flags — nobody
    is paid or shown in the Hall of Fame until an admin approves it
    (approving is what actually creates the +100/+50/+25 Contribution
    rows and the weekly_top3/monthly_champion badges). An approved row
    *is* the Hall of Fame entry — no separate table for that."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    period_type = models.CharField(max_length=10, choices=PeriodType.choices)
    period_key = models.CharField(max_length=16)  # "2026-W51" or "2026-12"
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    status = models.CharField(max_length=16, choices=PeriodStatus.choices, default=PeriodStatus.PENDING_REVIEW)
    snapshot = models.JSONField(default=dict)  # {"top": [{"user_id","name","username","points"}], "flags": [...]}
    admin_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        ordering = ["-starts_at"]
        constraints = [
            models.UniqueConstraint(fields=["period_type", "period_key"], name="gamification_period_unique"),
        ]

    def __str__(self):
        return f"{self.period_type} {self.period_key}"
