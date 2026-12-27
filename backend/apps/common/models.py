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
