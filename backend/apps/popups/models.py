from django.core.exceptions import ValidationError
from django.db import models


class PopupType(models.TextChoices):
    PWA = "pwa", "PWA install"
    TELEGRAM = "telegram", "Telegram"
    WHATSAPP = "whatsapp", "WhatsApp"


class DeviceTarget(models.TextChoices):
    ALL = "all", "All devices"
    MOBILE = "mobile", "Mobile only"
    DESKTOP = "desktop", "Desktop only"


class PopupSettings(models.Model):
    """Singleton (always pk=1) holding the cross-popup rules — the
    per-popup specifics (timing, copy, link) live on `Popup` itself."""

    enabled = models.BooleanField(default=True)
    max_per_session = models.PositiveSmallIntegerField(default=1)
    global_cooldown_hours = models.PositiveIntegerField(
        default=24, help_text="Minimum hours between any two popups shown to the same visitor."
    )
    excluded_paths = models.TextField(
        blank=True,
        default="",
        help_text="One path (or glob with *) per line, e.g. /ne/accounts/sign-in/. Checked in addition to the "
        "built-in exclusions (quiz/mock-test in progress, sign-in, rewards redeem).",
    )
    exclude_in_app_browsers = models.BooleanField(
        default=True, help_text="Don't show any popup inside Facebook/Instagram's in-app browser."
    )

    class Meta:
        verbose_name = "Popup settings"
        verbose_name_plural = "Popup settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        pass  # a singleton row is never deleted

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def excluded_path_list(self):
        return [line.strip() for line in self.excluded_paths.splitlines() if line.strip()]

    def __str__(self):
        return "Popup settings"


def _validate_telegram_url(value):
    if value and not (value.startswith("https://t.me/") or value.startswith("https://telegram.me/")):
        raise ValidationError("Telegram link must start with https://t.me/ or https://telegram.me/")


def _validate_whatsapp_url(value):
    if value and not (
        value.startswith("https://whatsapp.com/channel/") or value.startswith("https://chat.whatsapp.com/")
    ):
        raise ValidationError(
            "WhatsApp link must start with https://whatsapp.com/channel/ or https://chat.whatsapp.com/"
        )


class Popup(models.Model):
    """Exactly three rows ever exist (one per `PopupType`), created by a
    data migration — this isn't a generic "create any popup" admin
    screen, just the editable config for the three fixed slots."""

    type = models.CharField(max_length=16, choices=PopupType.choices, unique=True)
    enabled = models.BooleanField(default=True)
    priority = models.PositiveSmallIntegerField(
        default=0, help_text="Lower number = higher priority. Ties broken by type order (pwa, telegram, whatsapp)."
    )

    title_ne = models.CharField(max_length=255, blank=True, default="")
    title_en = models.CharField(max_length=255, blank=True, default="")
    description_ne = models.CharField(max_length=500, blank=True, default="")
    description_en = models.CharField(max_length=500, blank=True, default="")
    primary_button_ne = models.CharField(max_length=100, blank=True, default="")
    primary_button_en = models.CharField(max_length=100, blank=True, default="")
    maybe_later_ne = models.CharField(max_length=100, blank=True, default="")
    maybe_later_en = models.CharField(max_length=100, blank=True, default="")

    link_url = models.URLField(
        blank=True, default="", help_text="Telegram/WhatsApp only — the /go/<channel>/ redirect reads this."
    )
    logo_override = models.ImageField(upload_to="popups/", blank=True, null=True)

    delay_min_seconds = models.PositiveSmallIntegerField(default=15)
    delay_max_seconds = models.PositiveSmallIntegerField(default=30)
    snooze_days = models.PositiveSmallIntegerField(default=3)
    max_dismissals = models.PositiveSmallIntegerField(default=3)
    after_click_days = models.PositiveSmallIntegerField(default=180)

    device_target = models.CharField(max_length=10, choices=DeviceTarget.choices, default=DeviceTarget.ALL)
    start_at = models.DateTimeField(blank=True, null=True)
    end_at = models.DateTimeField(blank=True, null=True)
    include_only_paths = models.TextField(
        blank=True, default="", help_text="One path (or glob with *) per line. Blank = shown on every eligible page."
    )

    version = models.PositiveIntegerField(
        default=1, help_text="Bump to re-show this popup to everyone who already dismissed/snoozed it."
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["priority", "type"]

    def clean(self):
        errors = {}
        if self.delay_min_seconds < 10:
            errors["delay_min_seconds"] = "Must be at least 10 seconds."
        if self.delay_max_seconds < self.delay_min_seconds:
            errors["delay_max_seconds"] = "Must be >= delay_min_seconds."
        if self.type == PopupType.TELEGRAM:
            try:
                _validate_telegram_url(self.link_url)
            except ValidationError as exc:
                errors["link_url"] = exc.message
        elif self.type == PopupType.WHATSAPP:
            try:
                _validate_whatsapp_url(self.link_url)
            except ValidationError as exc:
                errors["link_url"] = exc.message
        if errors:
            raise ValidationError(errors)

    def include_only_path_list(self):
        return [line.strip() for line in self.include_only_paths.splitlines() if line.strip()]

    def __str__(self):
        return self.get_type_display()


class PopupDailyStat(models.Model):
    """One counter row per popup per day — same no-personal-data shape as
    the rest of the site's analytics (JoinClick, the old
    CommunityPromptStat): atomic F() increments, no per-user rows."""

    popup = models.ForeignKey(Popup, on_delete=models.CASCADE, related_name="daily_stats")
    date = models.DateField()
    impressions = models.PositiveIntegerField(default=0)
    clicks = models.PositiveIntegerField(default=0)
    dismissals = models.PositiveIntegerField(default=0)
    installs_accepted = models.PositiveIntegerField(default=0)
    installs_completed = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["popup", "date"], name="unique_popupdailystat_popup_date")]
        ordering = ["-date"]

    def __str__(self):
        return f"{self.date} {self.popup.type}"
