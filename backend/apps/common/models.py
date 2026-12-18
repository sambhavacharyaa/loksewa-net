from django.db import models


class JoinChannel(models.TextChoices):
    WHATSAPP = "whatsapp", "WhatsApp"
    TELEGRAM = "telegram", "Telegram"


class JoinClick(models.Model):
    """One row per channel per day, incremented atomically by `/go/<channel>/`
    — a counter, not a per-click log, so there's nothing personal to store
    (no IP, no user id) and the table stays small forever."""

    date = models.DateField()
    channel = models.CharField(max_length=16, choices=JoinChannel.choices)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["date", "channel"], name="unique_joinclick_date_channel")]
        ordering = ["-date"]

    def __str__(self):
        return f"{self.date} {self.channel}: {self.count}"


class CommunityPromptEvent(models.TextChoices):
    SESSION = "session", "Session started"
    SHOWN = "shown", "Overlay shown"
    DISMISSED = "dismissed", "Dismissed"
    JOINED_WHATSAPP = "joined_whatsapp", "Clicked WhatsApp from the overlay"
    JOINED_TELEGRAM = "joined_telegram", "Clicked Telegram from the overlay"
    ALREADY_JOINED = "already_joined", "Tapped “I've already joined”"
    SHOWN_A = "shown_A", "Shown via trigger A (next page)"
    SHOWN_B = "shown_B", "Shown via trigger B (engaged first page)"
    SHOWN_C = "shown_C", "Shown via trigger C (returning visitor)"
    SHOWN_D = "shown_D", "Shown via trigger D (after quiz)"
    SHOWN_E = "shown_E", "Shown via trigger E (exit intent)"


class CommunityPromptStat(models.Model):
    """One counter row per date+event, incremented atomically by
    `/community/event/` — same no-personal-data-stored shape as
    JoinClick, just for the overlay's own funnel (sessions seen ->
    shown -> dismissed/joined) rather than raw channel-link clicks."""

    date = models.DateField()
    event = models.CharField(max_length=32, choices=CommunityPromptEvent.choices)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["date", "event"], name="unique_communitypromptstat_date_event")]
        ordering = ["-date"]

    def __str__(self):
        return f"{self.date} {self.event}: {self.count}"
