import uuid

from django.contrib.postgres.fields import ArrayField
from django.db import models

from apps.accounts.models import User


class NoticeStatus(models.TextChoices):
    PENDING_REVIEW = "pending_review", "Pending review"
    PUBLISHED = "published", "Published"
    REJECTED = "rejected", "Rejected"


class Notice(models.Model):
    """Scraped from psc.gov.np, never auto-published (PLAN.md §2 decision
    7). `source_id` — the site's own numeric notice id — is the real
    dedupe key; `source_url` (often a PDF link) isn't stable enough for
    that job."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_id = models.CharField(max_length=64, unique=True)
    source_url = models.URLField(max_length=1024)
    title_ne = models.TextField()
    title_en = models.TextField(null=True, blank=True)
    slug = models.SlugField(unique=True, max_length=255, allow_unicode=True)
    # Raw scraped text — kept for the admin review UI and as the input to
    # the AI summarize job, never shown to the public directly.
    body_ne = models.TextField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    exam_tags = ArrayField(models.CharField(max_length=32), default=list, blank=True)
    pdf_url = models.URLField(max_length=1024, null=True, blank=True)
    summary_ne = models.TextField(null=True, blank=True)
    summary_en = models.TextField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=NoticeStatus.choices, default=NoticeStatus.PENDING_REVIEW)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["status", "published_at"])]

    def __str__(self):
        return self.title_ne[:60]


class ReviewKind(models.TextChoices):
    NOTICE = "notice", "Notice"
    EXPLANATION_REPORT = "explanation_report", "Explanation report"
    QUESTION_SUBMISSION = "question_submission", "Question submission"
    CONTENT_REPORT = "content_report", "Content report"


class ReviewStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class ReviewQueueItem(models.Model):
    """One moderation surface for scraped notices, reported explanations,
    reported community content, and crowd-submitted questions (PLAN.md §5
    note) — a kind discriminator + a JSON payload shaped per kind, rather
    than a separate table per content type."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=32, choices=ReviewKind.choices)
    payload = models.JSONField()
    status = models.CharField(max_length=16, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["kind", "status"])]
