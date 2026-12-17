from celery import shared_task

from .models import PeriodType
from .services import close_period


@shared_task
def close_weekly_period() -> str:
    period = close_period(PeriodType.WEEKLY)
    return str(period.id)


@shared_task
def close_monthly_period() -> str:
    period = close_period(PeriodType.MONTHLY)
    return str(period.id)
