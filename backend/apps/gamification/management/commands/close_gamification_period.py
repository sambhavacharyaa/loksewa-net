from django.core.management.base import BaseCommand, CommandError

from apps.gamification.models import PeriodType
from apps.gamification.services import close_period


class Command(BaseCommand):
    help = (
        "Closes the just-ended weekly or monthly gamification period, creating a "
        "pending_review GamificationPeriod row for an admin to approve or reject. "
        "Safe to re-run — closing an already-closed period is a no-op. This is the "
        "manual fallback for the Celery-beat schedule (see PLAN.md: beat isn't "
        "running as a persistent service yet)."
    )

    def add_arguments(self, parser):
        parser.add_argument("period_type", choices=["weekly", "monthly"])

    def handle(self, *args, **options):
        period_type = PeriodType.WEEKLY if options["period_type"] == "weekly" else PeriodType.MONTHLY
        try:
            period = close_period(period_type)
        except Exception as exc:  # pragma: no cover - surfaced to the operator, not swallowed
            raise CommandError(str(exc))
        self.stdout.write(
            self.style.SUCCESS(f"{period.period_type} {period.period_key}: status={period.status} (id={period.id})")
        )
