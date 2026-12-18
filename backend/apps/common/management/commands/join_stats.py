from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Sum
from django.utils import timezone

from apps.common.models import CommunityPromptEvent, JoinChannel, JoinClick

_TRIGGER_EVENTS = [
    CommunityPromptEvent.SHOWN_A,
    CommunityPromptEvent.SHOWN_B,
    CommunityPromptEvent.SHOWN_C,
    CommunityPromptEvent.SHOWN_D,
    CommunityPromptEvent.SHOWN_E,
]


class Command(BaseCommand):
    help = (
        "Print the community-join funnel (sessions, overlay reach, dismissals, "
        "click-through) and raw WhatsApp/Telegram link clicks for the last 7 and 30 days."
    )

    def handle(self, *args, **options):
        # Imported lazily so a fresh checkout without migrations applied
        # yet doesn't fail at module import time just from `--help`.
        from apps.common.models import CommunityPromptStat

        today = timezone.localdate()
        for label, days in (("Last 7 days", 7), ("Last 30 days", 30)):
            since = today - timedelta(days=days - 1)

            event_totals = {
                row["event"]: row["total"]
                for row in CommunityPromptStat.objects.filter(date__gte=since)
                .values("event")
                .annotate(total=Sum("count"))
            }
            click_totals = {
                row["channel"]: row["total"]
                for row in JoinClick.objects.filter(date__gte=since).values("channel").annotate(total=Sum("count"))
            }

            sessions = event_totals.get("session", 0)
            shown = event_totals.get("shown", 0)
            dismissed = event_totals.get("dismissed", 0)
            already_joined = event_totals.get("already_joined", 0)
            whatsapp_clicks = click_totals.get(JoinChannel.WHATSAPP, 0)
            telegram_clicks = click_totals.get(JoinChannel.TELEGRAM, 0)
            total_clicks = whatsapp_clicks + telegram_clicks

            reach = (shown / sessions * 100) if sessions else 0
            click_through = (total_clicks / shown * 100) if shown else 0

            self.stdout.write(self.style.SUCCESS(label))
            self.stdout.write(f"  Sessions: {sessions}")
            self.stdout.write(f"  Shown: {shown} (REACH {reach:.1f}%)")
            self.stdout.write(f"  Dismissed: {dismissed}")
            self.stdout.write(f"  Already joined: {already_joined}")
            self.stdout.write(f"  Clicks: whatsapp={whatsapp_clicks} telegram={telegram_clicks} (total={total_clicks})")
            self.stdout.write(f"  Click-through: {click_through:.1f}% ({total_clicks}/{shown})")
            trigger_line = " ".join(
                f"{event.value[-1]}={event_totals.get(event.value, 0)}" for event in _TRIGGER_EVENTS
            )
            self.stdout.write(f"  By trigger: {trigger_line}")
