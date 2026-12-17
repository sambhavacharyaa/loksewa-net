import datetime

from django.db.models import F, Sum
from django.utils import timezone

from apps.accounts.models import User
from apps.community import services as community_services
from apps.community.models import Contribution
from apps.quiz.models import Attempt

from .models import (
    Badge,
    GamificationPeriod,
    GamificationSettings,
    Level,
    PeriodStatus,
    PeriodType,
    RedemptionStatus,
    Reward,
    RewardRedemption,
    UserBadge,
    UserGamificationProfile,
)

# --- Eligibility / anti-abuse ----------------------------------------------


def is_eligible_to_score(user: User) -> bool:
    """This app has no Discourse trust levels, so "verified email, trust
    level 1+" maps onto the nearest real equivalent here: a verified
    email address and a completed profile (name + username) — the same
    gate the account-completion overlay already enforces elsewhere."""
    return bool(user.email_verified_at and user.username)


def _today_scored_count(user: User, today: datetime.date) -> int:
    return Contribution.objects.filter(user=user, kind="quiz_completed", created_at__date=today).count()


def rate_limit_exceeded(user: User, today: datetime.date | None = None) -> bool:
    settings_row = GamificationSettings.get_solo()
    today = today or timezone.now().date()
    return _today_scored_count(user, today) >= settings_row.max_scored_quizzes_per_day


def _min_seconds_for(attempt: Attempt, settings_row: GamificationSettings) -> int:
    if attempt.mock_test_id and attempt.mock_test.min_seconds_to_score is not None:
        return attempt.mock_test.min_seconds_to_score
    return settings_row.default_min_seconds_to_score


# --- Badges -----------------------------------------------------------------


def award_badge(user: User, slug: str) -> UserBadge | None:
    """Idempotent per the `UserBadge` unique(user, badge) constraint — a
    badge already held just gets its `times_earned` bumped rather than a
    duplicate row. A slug with no matching seeded `Badge` row is a no-op,
    not an error (keeps this callable defensively from award logic
    without a second existence check at every call site)."""
    badge = Badge.objects.filter(slug=slug).first()
    if not badge:
        return None
    obj, created = UserBadge.objects.get_or_create(user=user, badge=badge)
    if not created:
        UserBadge.objects.filter(pk=obj.pk).update(times_earned=F("times_earned") + 1, last_earned_at=timezone.now())
    return obj


# --- Quiz point awarding -----------------------------------------------------


def award_for_attempt(attempt_id) -> None:
    """Called once per submit, but safe to call any number of times for
    the same attempt — every Contribution it might create is keyed by
    `ref_key=str(attempt.id)` (or a date, for streak rows) under the
    (user, kind, ref_key) DB constraint, so a repeat call simply awards
    nothing new."""
    try:
        attempt = Attempt.objects.select_related("user", "mock_test").get(id=attempt_id)
    except Attempt.DoesNotExist:
        return
    if attempt.finished_at is None or attempt.total_questions in (None, 0):
        return
    if not is_eligible_to_score(attempt.user):
        return

    settings_row = GamificationSettings.get_solo()

    elapsed = (attempt.finished_at - attempt.started_at).total_seconds()
    if elapsed < _min_seconds_for(attempt, settings_row):
        return  # too fast to be a real attempt — never scored, not even partially

    today = attempt.finished_at.date()
    if _today_scored_count(attempt.user, today) >= settings_row.max_scored_quizzes_per_day:
        return

    user = attempt.user
    ref_key = str(attempt.id)
    pct = attempt.score / attempt.total_questions

    is_first_quiz = not Contribution.objects.filter(user=user, kind="quiz_completed").exists()

    Contribution.objects.get_or_create(
        user=user, kind="quiz_completed", ref_key=ref_key, defaults={"points": settings_row.quiz_completed_points}
    )
    if is_first_quiz:
        award_badge(user, "first_quiz")

    # The two bonuses stack: a perfect score is also an 80%+ score, and
    # the brief lists them as two separate bonuses rather than an
    # either/or ladder.
    if pct >= 0.8:
        Contribution.objects.get_or_create(
            user=user, kind="quiz_bonus_80", ref_key=ref_key, defaults={"points": settings_row.quiz_bonus_80_points}
        )
    if pct >= 1.0:
        Contribution.objects.get_or_create(
            user=user,
            kind="quiz_perfect",
            ref_key=ref_key,
            defaults={"points": settings_row.quiz_perfect_bonus_points},
        )
        award_badge(user, "perfect_score")

    _award_streak(user, today, settings_row)


def get_points_awarded_for_attempt(attempt_id) -> int:
    """For the "+N points" toast on the result page — only the rows this
    specific attempt earned (quiz_completed/bonus/perfect all key their
    `ref_key` on the attempt id); a same-day streak bonus is keyed on the
    date instead, so it's deliberately not folded into this number."""
    return (
        Contribution.objects.filter(
            ref_key=str(attempt_id), kind__in=["quiz_completed", "quiz_bonus_80", "quiz_perfect"]
        ).aggregate(total=Sum("points"))["total"]
        or 0
    )


def _award_streak(user: User, today: datetime.date, settings_row: GamificationSettings) -> None:
    from apps.quiz.services import get_current_streak  # local import: quiz app owns this calculation

    streak = get_current_streak(user)
    if streak < 1:
        return

    date_key = today.isoformat()
    Contribution.objects.get_or_create(
        user=user, kind="streak_daily", ref_key=date_key, defaults={"points": settings_row.streak_daily_points}
    )

    if streak % 7 == 0:
        Contribution.objects.get_or_create(
            user=user,
            kind="streak_7day_bonus",
            ref_key=date_key,
            defaults={"points": settings_row.streak_7day_bonus_points},
        )
    if streak >= 7:
        award_badge(user, "streak_7")
    if streak >= 30:
        award_badge(user, "streak_30")


def award_solution_marked(user: User, comment_id) -> None:
    """Optional, off by default — gated on GamificationSettings so an
    admin can turn it on without a deploy, per the brief."""
    settings_row = GamificationSettings.get_solo()
    if not settings_row.solution_marked_enabled:
        return
    if not is_eligible_to_score(user):
        return
    Contribution.objects.get_or_create(
        user=user,
        kind="solution_marked",
        ref_key=str(comment_id),
        defaults={"points": settings_row.solution_marked_points},
    )


# --- Levels -------------------------------------------------------------


def get_level_for_points(points: int) -> Level | None:
    return Level.objects.filter(min_points__lte=points).order_by("-min_points").first()


# --- Leaderboard ----------------------------------------------------------


def _week_bounds(reference: datetime.date) -> tuple[datetime.datetime, str]:
    monday = reference - datetime.timedelta(days=reference.weekday())
    starts_at = datetime.datetime.combine(monday, datetime.time.min, tzinfo=datetime.timezone.utc)
    iso_year, iso_week, _ = monday.isocalendar()
    return starts_at, f"{iso_year}-W{iso_week:02d}"


def _month_bounds(reference: datetime.date) -> tuple[datetime.datetime, str]:
    first = reference.replace(day=1)
    starts_at = datetime.datetime.combine(first, datetime.time.min, tzinfo=datetime.timezone.utc)
    return starts_at, f"{first.year}-{first.month:02d}"


def _current_period_since(period: str, now: datetime.datetime | None = None):
    now = now or timezone.now()
    if period == "weekly":
        starts_at, _ = _week_bounds(now.date())
        return starts_at
    if period == "monthly":
        starts_at, _ = _month_bounds(now.date())
        return starts_at
    return None  # "all"


def get_leaderboard_view(period: str = "all", limit: int = 20, current_user: User | None = None) -> dict:
    """The public, policy-aware leaderboard: banned users excluded
    entirely (their points still count for everyone else's rank), opted-
    out users shown as "Anonymous" instead of excluded. `period` is one
    of "weekly", "monthly", "all" and always means the *current*,
    still-open window — the closed-and-reviewed snapshot lives on
    `GamificationPeriod` / the Hall of Fame instead."""
    since = _current_period_since(period)

    # A generous but bounded candidate slice rather than the whole table —
    # ranking beyond this is handled by `count_users_with_more_points`
    # instead of materializing every contributor.
    candidates = community_services.get_leaderboard(limit=500, since=since)
    user_ids = [row["user_id"] for row in candidates]
    profiles = {p.user_id: p for p in UserGamificationProfile.objects.filter(user_id__in=user_ids)}

    banned_ids = {uid for uid, p in profiles.items() if p.banned_from_leaderboard}
    visible = [row for row in candidates if row["user_id"] not in banned_ids]

    me_entry = None
    for rank, row in enumerate(visible, start=1):
        row["rank"] = rank
        profile = profiles.get(row["user_id"])
        is_me = bool(current_user and current_user.is_authenticated and row["user_id"] == current_user.id)
        row["is_me"] = is_me
        if profile and profile.leaderboard_anonymous and not is_me:
            row["user__name"] = "Anonymous"
            row["user__username"] = None
            row["avatar_url"] = None
        if is_me:
            me_entry = row

    display_rows = visible[:limit]
    me_in_display = me_entry is not None and me_entry["rank"] <= limit

    if current_user and current_user.is_authenticated and me_entry is None:
        my_points = community_services.get_user_total_points(current_user, since=since)
        if my_points > 0:
            higher = community_services.count_users_with_more_points(my_points, since=since, exclude_user_ids=banned_ids)
            me_entry = {
                "user_id": current_user.id,
                "user__name": current_user.name,
                "user__username": current_user.username,
                "avatar_url": current_user.avatar_url,
                "total_points": my_points,
                "rank": higher + 1,
                "is_me": True,
            }

    # "me" is only returned separately (to pin at the bottom) when it isn't
    # already one of the visible rows above.
    return {"rows": display_rows, "me": None if me_in_display else me_entry, "period": period}


def get_hall_of_fame(limit: int = 10):
    return GamificationPeriod.objects.filter(status=PeriodStatus.APPROVED).order_by("-starts_at")[:limit]


# --- Weekly / monthly close -------------------------------------------------


def _flag_same_ip_scorers(since, until) -> list[dict]:
    """Several distinct users scoring from the same IP in this window —
    reported for a human to look at, never auto-blocked."""
    rows = (
        Attempt.objects.filter(finished_at__gte=since, finished_at__lt=until, ip_address__isnull=False)
        .values("ip_address")
        .distinct()
    )
    flags = []
    for row in rows:
        ip = row["ip_address"]
        user_ids = list(
            Attempt.objects.filter(
                ip_address=ip, finished_at__gte=since, finished_at__lt=until
            ).values_list("user_id", flat=True).distinct()
        )
        if len(user_ids) > 1:
            flags.append({"type": "shared_ip", "ip_address": ip, "user_ids": [str(u) for u in user_ids]})
    return flags


def _flag_suspiciously_fast_perfects(since, until) -> list[dict]:
    settings_row = GamificationSettings.get_solo()
    flags = []
    perfects = Attempt.objects.filter(
        finished_at__gte=since, finished_at__lt=until, score=F("total_questions"), total_questions__gt=0
    ).select_related("mock_test", "user")
    for attempt in perfects:
        min_seconds = _min_seconds_for(attempt, settings_row)
        elapsed = (attempt.finished_at - attempt.started_at).total_seconds()
        if elapsed < min_seconds * 2:
            flags.append(
                {
                    "type": "fast_perfect",
                    "user_id": str(attempt.user_id),
                    "attempt_id": str(attempt.id),
                    "elapsed_seconds": elapsed,
                }
            )
    return flags


def close_period(period_type: str, reference: datetime.datetime | None = None) -> GamificationPeriod:
    """Closes the period that just *ended* relative to `reference`
    (default: now) — e.g. called just after a new week starts, it closes
    the week before. Idempotent: calling it again for the same period
    returns the existing row untouched rather than creating a second
    one, so a cron firing twice (or a manual re-run) can't double up."""
    reference = reference or timezone.now()
    if period_type == PeriodType.WEEKLY:
        this_week_start, _ = _week_bounds(reference.date())
        until = this_week_start
        since = until - datetime.timedelta(days=7)
        _, period_key = _week_bounds(since.date())
    else:
        this_month_start, _ = _month_bounds(reference.date())
        until = this_month_start
        last_month_end = until - datetime.timedelta(days=1)
        since, period_key = _month_bounds(last_month_end.date())

    existing = GamificationPeriod.objects.filter(period_type=period_type, period_key=period_key).first()
    if existing:
        return existing

    top = community_services.get_leaderboard(limit=3, since=since, until=until)
    flags = _flag_same_ip_scorers(since, until) + _flag_suspiciously_fast_perfects(since, until)

    snapshot = {
        "top": [
            {
                "user_id": str(row["user_id"]),
                "name": row["user__name"],
                "username": row["user__username"],
                "points": row["total_points"],
            }
            for row in top
        ],
        "flags": flags,
    }

    return GamificationPeriod.objects.create(
        period_type=period_type,
        period_key=period_key,
        starts_at=since,
        ends_at=until,
        snapshot=snapshot,
    )


_WEEKLY_PAYOUTS_SETTING = ["weekly_top1_points", "weekly_top2_points", "weekly_top3_points"]


def approve_period(period: GamificationPeriod, admin_user: User, note: str = "") -> None:
    if period.status != PeriodStatus.PENDING_REVIEW:
        raise ValueError("Period already reviewed")

    settings_row = GamificationSettings.get_solo()
    ref_key = f"{period.period_type}:{period.period_key}"
    top = period.snapshot.get("top", [])

    if period.period_type == PeriodType.WEEKLY:
        for idx, entry in enumerate(top[:3]):
            points = getattr(settings_row, _WEEKLY_PAYOUTS_SETTING[idx])
            Contribution.objects.get_or_create(
                user_id=entry["user_id"],
                kind=f"weekly_top{idx + 1}",
                ref_key=ref_key,
                defaults={"points": points},
            )
            try:
                user = User.objects.get(id=entry["user_id"])
            except User.DoesNotExist:
                continue
            award_badge(user, "weekly_top3")
    else:
        if top:
            try:
                champion = User.objects.get(id=top[0]["user_id"])
            except User.DoesNotExist:
                champion = None
            if champion:
                award_badge(champion, "monthly_champion")

    period.status = PeriodStatus.APPROVED
    period.reviewed_by = admin_user
    period.reviewed_at = timezone.now()
    period.admin_note = note
    period.save(update_fields=["status", "reviewed_by", "reviewed_at", "admin_note"])


def reject_period(period: GamificationPeriod, admin_user: User, note: str = "") -> None:
    if period.status != PeriodStatus.PENDING_REVIEW:
        raise ValueError("Period already reviewed")
    period.status = PeriodStatus.REJECTED
    period.reviewed_by = admin_user
    period.reviewed_at = timezone.now()
    period.admin_note = note
    period.save(update_fields=["status", "reviewed_by", "reviewed_at", "admin_note"])


# --- Rewards ----------------------------------------------------------------


def request_redemption(user: User, reward_id) -> RewardRedemption:
    reward = Reward.objects.get(id=reward_id, active=True)
    balance = community_services.get_user_total_points(user)
    if balance < reward.points_cost:
        raise ValueError("Not enough points")
    if reward.stock is not None and reward.stock <= 0:
        raise ValueError("Out of stock")
    return RewardRedemption.objects.create(user=user, reward=reward, points_cost_at_request=reward.points_cost)


def approve_redemption(redemption: RewardRedemption, admin_user: User, note: str = "") -> None:
    if redemption.status != RedemptionStatus.PENDING:
        raise ValueError("Redemption already reviewed")
    balance = community_services.get_user_total_points(redemption.user)
    if balance < redemption.points_cost_at_request:
        raise ValueError("User no longer has enough points")

    Contribution.objects.create(
        user=redemption.user,
        points=-redemption.points_cost_at_request,
        kind="reward_redeemed",
        ref_key=str(redemption.id),
        note=f"Redeemed: {redemption.reward.name_en}",
    )
    if redemption.reward.stock is not None:
        Reward.objects.filter(pk=redemption.reward_id, stock__gt=0).update(stock=F("stock") - 1)

    redemption.status = RedemptionStatus.APPROVED
    redemption.reviewed_by = admin_user
    redemption.reviewed_at = timezone.now()
    redemption.admin_note = note
    redemption.save(update_fields=["status", "reviewed_by", "reviewed_at", "admin_note"])


def reject_redemption(redemption: RewardRedemption, admin_user: User, note: str = "") -> None:
    if redemption.status != RedemptionStatus.PENDING:
        raise ValueError("Redemption already reviewed")
    redemption.status = RedemptionStatus.REJECTED
    redemption.reviewed_by = admin_user
    redemption.reviewed_at = timezone.now()
    redemption.admin_note = note
    redemption.save(update_fields=["status", "reviewed_by", "reviewed_at", "admin_note"])
