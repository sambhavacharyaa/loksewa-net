import uuid

from django.db import models

from apps.accounts.models import User
from apps.exams.models import SyllabusNode


class QuestionSource(models.TextChoices):
    PAST_PAPER = "past_paper", "Past paper"
    CURATED = "curated", "Curated"
    CROWD = "crowd", "Crowd"


class QuestionStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PUBLISHED = "published", "Published"
    RETIRED = "retired", "Retired"


class Question(models.Model):
    """`options` is a JSON array of {key, text_ne, text_en?} — same shape
    the original TypeScript QuestionOption type used, kept identical so a
    future client doesn't need to learn a new shape."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    syllabus_node = models.ForeignKey(SyllabusNode, on_delete=models.PROTECT, related_name="questions")
    stem_ne = models.TextField()
    stem_en = models.TextField(null=True, blank=True)
    options = models.JSONField()
    correct_option_key = models.CharField(max_length=1)  # "a" | "b" | "c" | "d"
    source = models.CharField(max_length=16, choices=QuestionSource.choices, default=QuestionSource.CURATED)
    status = models.CharField(max_length=16, choices=QuestionStatus.choices, default=QuestionStatus.DRAFT)
    exam_year = models.IntegerField(null=True, blank=True)
    source_ref = models.CharField(max_length=255, null=True, blank=True)  # e.g. Excel row ref
    verified_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["syllabus_node"])]

    def __str__(self):
        return self.stem_ne[:60]


class ExplanationLocale(models.TextChoices):
    NE = "ne", "Nepali"
    EN = "en", "English"


class ExplanationLevel(models.TextChoices):
    STANDARD = "standard", "Standard"
    SIMPLE = "simple", "Simple"


class Explanation(models.Model):
    """Every explanation a student will ever read is pre-generated — never
    produced on the request path (PLAN.md §6). locale x level = up to 4
    rows per question."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="explanations")
    locale = models.CharField(max_length=2, choices=ExplanationLocale.choices)
    level = models.CharField(max_length=16, choices=ExplanationLevel.choices)
    body = models.TextField()
    distractor_notes = models.JSONField(null=True, blank=True)  # [{option_key, why_wrong}]
    model = models.CharField(max_length=64, null=True, blank=True)  # e.g. "claude-opus-5-5"
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["question", "locale", "level"], name="explanation_question_locale_level_unique"
            ),
        ]
