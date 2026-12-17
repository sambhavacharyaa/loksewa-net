import uuid

from django.db import models

from apps.accounts.models import User
from apps.exams.models import Exam, SyllabusNode
from apps.questions.models import Question


class MockTest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="mock_tests")
    title_ne = models.CharField(max_length=255)
    title_en = models.CharField(max_length=255)
    duration_minutes = models.IntegerField()
    # Per-quiz override for the gamification app's "ignore completions
    # faster than this" anti-abuse rule — null falls back to
    # GamificationSettings.default_min_seconds_to_score (a daily/topic
    # quiz has no MockTest at all, so it always uses that default).
    min_seconds_to_score = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title_en


class MockTestQuestion(models.Model):
    # A plain UUID PK + a UniqueConstraint on (mock_test, question) rather
    # than a true composite primary key — both FKs here are genuinely
    # required, so there's no repeat of the original votes-table bug
    # (PLAN.md §12), but this shape is also simply less surprising and
    # doesn't depend on Postgres's composite-PK NOT NULL coercion at all.
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mock_test = models.ForeignKey(MockTest, on_delete=models.CASCADE, related_name="mock_test_questions")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="+")
    sort_order = models.IntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["mock_test", "question"], name="mock_test_question_unique"),
        ]
        ordering = ["sort_order"]


class Attempt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="attempts")
    mock_test = models.ForeignKey(MockTest, on_delete=models.SET_NULL, null=True, blank=True, related_name="attempts")
    syllabus_node = models.ForeignKey(SyllabusNode, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    score = models.IntegerField(null=True, blank=True)
    total_questions = models.IntegerField(null=True, blank=True)
    # Captured at submit time, for the gamification app's "several accounts
    # from the same IP scoring in the same week" abuse report only — never
    # used to block a submission by itself.
    ip_address = models.GenericIPAddressField(null=True, blank=True)


class AttemptAnswer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="+")
    chosen_option_key = models.CharField(max_length=1, null=True, blank=True)
    is_correct = models.BooleanField()
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["attempt", "question"], name="attempt_answer_unique"),
        ]


class TopicMastery(models.Model):
    """Lifetime mastery, distinct from a single attempt's own section
    breakdown (that one's just a GROUP BY over AttemptAnswer, not stored).
    Updated via an atomic F() increment, never a read-then-write, so two
    concurrent submissions can't race each other into an undercount."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="topic_mastery")
    syllabus_node = models.ForeignKey(SyllabusNode, on_delete=models.CASCADE, related_name="+")
    correct = models.IntegerField(default=0)
    total = models.IntegerField(default=0)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "syllabus_node"], name="topic_mastery_unique"),
        ]
