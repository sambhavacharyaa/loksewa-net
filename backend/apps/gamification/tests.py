import datetime
import uuid

from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.community.models import Contribution
from apps.exams.models import Exam, SyllabusNode
from apps.quiz.models import Attempt

from . import services
from .models import Badge, GamificationPeriod, GamificationSettings, PeriodStatus, PeriodType, UserBadge


def _seed_badges():
    # The real badge rows are created by `manage.py seed_gamification` in
    # every real environment, but the test database starts empty, and
    # `award_badge` is deliberately a silent no-op for an unseeded slug —
    # so these tests need their own copies.
    for slug in ("first_quiz", "perfect_score", "streak_7", "streak_30", "weekly_top3", "monthly_champion"):
        Badge.objects.get_or_create(slug=slug, defaults={"name_ne": slug, "name_en": slug})


def _make_user(email, *, eligible=True) -> User:
    user = User.objects.create_user(email=email, name="Test User")
    if eligible:
        user.username = email.split("@")[0]
        user.email_verified_at = timezone.now()
        user.save()
    return user


def _make_attempt(user, score, total, *, seconds_ago_started=120, finished_at=None, mock_test=None):
    finished_at = finished_at or timezone.now()
    attempt = Attempt.objects.create(
        user=user, mock_test=mock_test, score=score, total_questions=total, finished_at=finished_at
    )
    Attempt.objects.filter(pk=attempt.pk).update(started_at=finished_at - datetime.timedelta(seconds=seconds_ago_started))
    attempt.refresh_from_db()
    return attempt


class EligibilityAndAwardingTests(TestCase):
    def setUp(self):
        _seed_badges()
        self.user = _make_user("student@example.com")

    def test_ineligible_user_earns_nothing(self):
        ineligible = _make_user("noname@example.com", eligible=False)
        attempt = _make_attempt(ineligible, 8, 10)
        services.award_for_attempt(attempt.id)
        self.assertEqual(Contribution.objects.filter(user=ineligible).count(), 0)

    def test_completed_quiz_awards_base_points(self):
        attempt = _make_attempt(self.user, 5, 10)
        services.award_for_attempt(attempt.id)
        settings_row = GamificationSettings.get_solo()
        self.assertTrue(
            Contribution.objects.filter(
                user=self.user, kind="quiz_completed", ref_key=str(attempt.id), points=settings_row.quiz_completed_points
            ).exists()
        )
        # Below 80% — no bonus rows.
        self.assertFalse(Contribution.objects.filter(user=self.user, kind="quiz_bonus_80").exists())

    def test_80_percent_awards_bonus(self):
        attempt = _make_attempt(self.user, 8, 10)
        services.award_for_attempt(attempt.id)
        self.assertTrue(Contribution.objects.filter(user=self.user, kind="quiz_bonus_80", ref_key=str(attempt.id)).exists())

    def test_perfect_score_awards_both_bonuses_and_badge(self):
        attempt = _make_attempt(self.user, 10, 10)
        services.award_for_attempt(attempt.id)
        self.assertTrue(Contribution.objects.filter(user=self.user, kind="quiz_bonus_80", ref_key=str(attempt.id)).exists())
        self.assertTrue(Contribution.objects.filter(user=self.user, kind="quiz_perfect", ref_key=str(attempt.id)).exists())
        self.assertTrue(UserBadge.objects.filter(user=self.user, badge_id="perfect_score").exists())

    def test_first_quiz_badge_awarded_once(self):
        attempt = _make_attempt(self.user, 5, 10)
        services.award_for_attempt(attempt.id)
        self.assertEqual(UserBadge.objects.filter(user=self.user, badge_id="first_quiz").count(), 1)
        attempt2 = _make_attempt(self.user, 5, 10)
        services.award_for_attempt(attempt2.id)
        # Still exactly one row — get_or_create, not a second badge.
        self.assertEqual(UserBadge.objects.filter(user=self.user, badge_id="first_quiz").count(), 1)

    def test_awarding_is_idempotent(self):
        attempt = _make_attempt(self.user, 10, 10)
        services.award_for_attempt(attempt.id)
        total_after_first = Contribution.objects.filter(user=self.user).count()
        points_after_first = services.get_points_awarded_for_attempt(attempt.id)

        # Calling it again for the exact same attempt must not create new rows.
        services.award_for_attempt(attempt.id)
        services.award_for_attempt(attempt.id)

        self.assertEqual(Contribution.objects.filter(user=self.user).count(), total_after_first)
        self.assertEqual(services.get_points_awarded_for_attempt(attempt.id), points_after_first)

    def test_too_fast_attempt_earns_nothing(self):
        settings_row = GamificationSettings.get_solo()
        attempt = _make_attempt(self.user, 10, 10, seconds_ago_started=settings_row.default_min_seconds_to_score - 1)
        services.award_for_attempt(attempt.id)
        self.assertEqual(Contribution.objects.filter(user=self.user).count(), 0)

    def test_per_quiz_min_seconds_override(self):
        exam = Exam.objects.create(slug="t", title_ne="t", title_en="t")
        mock_test = exam.mock_tests.create(title_ne="m", title_en="m", duration_minutes=30, min_seconds_to_score=100)
        attempt = _make_attempt(self.user, 10, 10, seconds_ago_started=50, mock_test=mock_test)
        services.award_for_attempt(attempt.id)
        self.assertEqual(Contribution.objects.filter(user=self.user).count(), 0)

    def test_rate_limit_blocks_further_awards_same_day(self):
        settings_row = GamificationSettings.get_solo()
        settings_row.max_scored_quizzes_per_day = 2
        settings_row.save()

        now = timezone.now()
        for _ in range(2):
            attempt = _make_attempt(self.user, 10, 10, finished_at=now)
            services.award_for_attempt(attempt.id)

        blocked_attempt = _make_attempt(self.user, 10, 10, finished_at=now)
        services.award_for_attempt(blocked_attempt.id)

        self.assertFalse(Contribution.objects.filter(ref_key=str(blocked_attempt.id)).exists())


class StreakTests(TestCase):
    def setUp(self):
        _seed_badges()
        self.user = _make_user("streaker@example.com")

    def _attempt_on(self, day: datetime.date):
        finished_at = datetime.datetime.combine(day, datetime.time(12, 0), tzinfo=datetime.timezone.utc)
        return _make_attempt(self.user, 5, 10, finished_at=finished_at)

    def test_streak_daily_points_awarded_once_per_day(self):
        today = timezone.now().date()
        attempt1 = self._attempt_on(today)
        services.award_for_attempt(attempt1.id)
        attempt2 = self._attempt_on(today)
        services.award_for_attempt(attempt2.id)

        self.assertEqual(Contribution.objects.filter(user=self.user, kind="streak_daily").count(), 1)

    def test_seven_day_streak_awards_bonus_and_badge(self):
        today = timezone.now().date()
        for i in range(7):
            day = today - datetime.timedelta(days=6 - i)
            attempt = self._attempt_on(day)
            services.award_for_attempt(attempt.id)

        self.assertTrue(Contribution.objects.filter(user=self.user, kind="streak_7day_bonus").exists())
        self.assertTrue(UserBadge.objects.filter(user=self.user, badge_id="streak_7").exists())


class PeriodCloseTests(TestCase):
    """Uses a fixed reference instant (a Monday) rather than `timezone.now()
    + 1 day` — the latter would put the computed week window in the wrong
    place whenever a test happens to run on a Sunday, since "+1 day" can
    cross into a different ISO week. `created_at` is backdated the same
    way `Attempt.started_at` is above (`auto_now_add` ignores a value
    passed to `create()`, so it has to go through `.update()` instead)."""

    REFERENCE = datetime.datetime(2026, 1, 12, 9, 0, tzinfo=datetime.timezone.utc)  # a Monday
    INSIDE_PRIOR_WEEK = datetime.datetime(2026, 1, 8, 12, 0, tzinfo=datetime.timezone.utc)

    def setUp(self):
        _seed_badges()
        self.winner = _make_user("winner@example.com")
        self.runner_up = _make_user("runner@example.com")

    def _contribution_in_prior_week(self, user, points):
        c = Contribution.objects.create(user=user, points=points, kind="quiz_completed", ref_key=str(uuid.uuid4()))
        Contribution.objects.filter(pk=c.pk).update(created_at=self.INSIDE_PRIOR_WEEK)
        return c

    def test_close_period_snapshots_top_scorers(self):
        self._contribution_in_prior_week(self.winner, 100)
        self._contribution_in_prior_week(self.runner_up, 50)

        period = services.close_period(PeriodType.WEEKLY, reference=self.REFERENCE)

        self.assertEqual(period.status, PeriodStatus.PENDING_REVIEW)
        self.assertEqual(period.snapshot["top"][0]["user_id"], str(self.winner.id))

    def test_closing_twice_is_idempotent(self):
        period1 = services.close_period(PeriodType.WEEKLY, reference=self.REFERENCE)
        period2 = services.close_period(PeriodType.WEEKLY, reference=self.REFERENCE)
        self.assertEqual(period1.id, period2.id)
        self.assertEqual(GamificationPeriod.objects.count(), 1)

    def test_approving_weekly_period_pays_top3_and_badge(self):
        self._contribution_in_prior_week(self.winner, 100)
        period = services.close_period(PeriodType.WEEKLY, reference=self.REFERENCE)

        admin = _make_user("admin@example.com")
        services.approve_period(period, admin)

        settings_row = GamificationSettings.get_solo()
        self.assertTrue(
            Contribution.objects.filter(
                user=self.winner, kind="weekly_top1", points=settings_row.weekly_top1_points
            ).exists()
        )
        self.assertTrue(UserBadge.objects.filter(user=self.winner, badge_id="weekly_top3").exists())
        period.refresh_from_db()
        self.assertEqual(period.status, PeriodStatus.APPROVED)

    def test_cannot_approve_twice(self):
        period = services.close_period(PeriodType.WEEKLY, reference=self.REFERENCE)
        admin = _make_user("admin2@example.com")
        services.approve_period(period, admin)
        with self.assertRaises(ValueError):
            services.approve_period(period, admin)

    def test_rejecting_pays_nothing(self):
        self._contribution_in_prior_week(self.winner, 100)
        period = services.close_period(PeriodType.WEEKLY, reference=self.REFERENCE)
        admin = _make_user("admin3@example.com")
        services.reject_period(period, admin, note="suspicious")
        self.assertFalse(Contribution.objects.filter(kind="weekly_top1").exists())
