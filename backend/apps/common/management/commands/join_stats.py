from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Sum
from django.utils import timezone

from apps.common.models import JoinChannel, JoinClick


class Command(BaseCommand):
    help = "Print raw WhatsApp/Telegram link clicks (/go/<channel>/) for the last 7 and 30 days."

    def handle(self, *args, **options):
        today = timezone.localdate()
        for label, days in (("Last 7 days", 7), ("Last 30 days", 30)):
            since = today - timedelta(days=days - 1)
            click_totals = {
                row["channel"]: row["total"]
                for row in JoinClick.objects.filter(date__gte=since).values("channel").annotate(total=Sum("count"))
            }
            whatsapp_clicks = click_totals.get(JoinChannel.WHATSAPP, 0)
            telegram_clicks = click_totals.get(JoinChannel.TELEGRAM, 0)

            self.stdout.write(self.style.SUCCESS(label))
            self.stdout.write(
                f"  Clicks: whatsapp={whatsapp_clicks} telegram={telegram_clicks} "
                f"(total={whatsapp_clicks + telegram_clicks})"
            )
        self.stdout.write(self.style.SUCCESS("Popup impressions/dismissals/installs: see /admin/popups/popupdailystat/"))
