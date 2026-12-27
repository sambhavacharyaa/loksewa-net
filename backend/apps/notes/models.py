import uuid

from django.db import models

from apps.accounts.models import User
from apps.exams.models import Exam


class Paper(models.Model):
    """A numbered paper within a level (e.g. Kharidar Paper I) — the tier
    the original Next.js data never modeled explicitly; `apps.exams.Exam`
    already covers "Level", so this is the one genuinely new concept
    `Chapter` needs underneath it."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="notes_papers")
    slug = models.SlugField(max_length=32)  # e.g. "paper-1" — stable for the level page's ?paper= tab
    name_ne = models.CharField(max_length=255)
    name_en = models.CharField(max_length=255, null=True, blank=True)
    exam_marks = models.CharField(max_length=255, null=True, blank=True)  # free text — marks schemes vary per paper
    service_group_note = models.CharField(
        max_length=255, null=True, blank=True, help_text="e.g. a note that this paper is specific to one service group."
    )
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ["order"]
        constraints = [models.UniqueConstraint(fields=["exam", "slug"], name="notes_paper_exam_slug_unique")]

    def __str__(self):
        return f"{self.exam.slug}/{self.slug}"


class ChapterStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    IN_REVIEW = "in_review", "In review"
    PUBLISHED = "published", "Published"


class Chapter(models.Model):
    """`body_html` is rendered + sanitized from `body_md` on save (see
    `apps.notes.services.render_body`) — never rendered on the request
    path, same reasoning as `Explanation` being pre-generated rather than
    computed live (PLAN.md §6)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="chapters")
    slug = models.SlugField(max_length=100)
    title_ne = models.CharField(max_length=255)
    title_en = models.CharField(max_length=255, null=True, blank=True)
    syllabus_unit = models.CharField(max_length=255, null=True, blank=True)
    body_md = models.TextField(null=True, blank=True)
    body_html = models.TextField(null=True, blank=True)
    meta_description = models.CharField(max_length=255, null=True, blank=True)
    sources = models.JSONField(null=True, blank=True)  # list[str] — shown as a plain reading list, not linked claims
    reading_time_minutes = models.IntegerField(default=1)
    status = models.CharField(max_length=16, choices=ChapterStatus.choices, default=ChapterStatus.DRAFT)
    # Deliberately NOT auto_now — "Last updated" should track the content
    # actually changing, not every admin save (e.g. a status flip).
    content_updated_at = models.DateTimeField(null=True, blank=True)
    order = models.IntegerField(default=0)
    pdf = models.FileField(upload_to="notes/pdfs/", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order"]
        constraints = [models.UniqueConstraint(fields=["paper", "slug"], name="notes_chapter_paper_slug_unique")]

    def __str__(self):
        return self.title_ne

    @property
    def exam(self) -> Exam:
        return self.paper.exam

    def has_mcqs(self) -> bool:
        return self.mcqs.exists()

    def is_publishable(self) -> tuple[bool, list[str]]:
        """What the admin's bulk-publish action checks — returns (ok, reasons)
        so a rejected row can say exactly why, per the brief."""
        reasons = []
        if not self.title_ne:
            reasons.append("missing title")
        if not self.meta_description:
            reasons.append("missing meta description")
        if not self.body_md:
            reasons.append("missing body")
        if not self.has_mcqs():
            reasons.append("no MCQs")
        return (not reasons, reasons)


class ChapterMCQ(models.Model):
    """One of a chapter's practice MCQs. `options` mirrors
    `apps.questions.Question.options`'s JSON-array-of-{key,text} shape for
    consistency, but intentionally not the same model: this is a single
    ne-only practice question tied to a notes chapter, not a bank entry
    tied to a `SyllabusNode` with per-locale/per-level explanation rows."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chapter = models.ForeignKey(Chapter, on_delete=models.CASCADE, related_name="mcqs")
    question_ne = models.TextField()
    options = models.JSONField()  # [{"key": "a", "text_ne": "..."}, ...]
    correct_option_key = models.CharField(max_length=1)
    explanation_ne = models.TextField(null=True, blank=True)
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.question_ne[:60]


class ChapterQuizResult(models.Model):
    """One row per (user, chapter) — not per attempt. `best_score` is
    updated via `Greatest()` under `select_for_update()` so two concurrent
    submissions can't race each other into an undercount (same reasoning
    as `TopicMastery`'s atomic F() update). Points are a *separate*
    concern, awarded through the existing `Contribution` ledger — this
    row only tracks progress/display, it isn't itself the idempotency
    guarantee (that's the ledger's own unique constraint)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="chapter_quiz_results")
    chapter = models.ForeignKey(Chapter, on_delete=models.CASCADE, related_name="quiz_results")
    best_score = models.IntegerField(default=0)
    last_score = models.IntegerField(default=0)
    attempts_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "chapter"], name="notes_chapter_quiz_result_unique")]


class ChapterProgress(models.Model):
    """"Marked as read" for a logged-in user — an anonymous visitor gets
    the same affordance via localStorage only, no row here."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="chapter_progress")
    chapter = models.ForeignKey(Chapter, on_delete=models.CASCADE, related_name="progress_rows")
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "chapter"], name="notes_chapter_progress_unique")]


class MistakeReportStatus(models.TextChoices):
    NEW = "new", "New"
    RESOLVED = "resolved", "Resolved"


class MistakeReport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chapter = models.ForeignKey(Chapter, on_delete=models.CASCADE, related_name="mistake_reports")
    message = models.TextField()
    contact = models.CharField(max_length=255, null=True, blank=True)
    status = models.CharField(max_length=16, choices=MistakeReportStatus.choices, default=MistakeReportStatus.NEW)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
