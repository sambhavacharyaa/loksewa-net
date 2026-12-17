import uuid

from django.contrib.postgres.fields import ArrayField
from django.db import models

from apps.accounts.models import User
from apps.exams.models import Exam


class ContentStatus(models.TextChoices):
    """visible/hidden rather than hard delete — a moderated post or
    comment stays for audit instead of vanishing (PLAN.md §9 Phase 4)."""

    VISIBLE = "visible", "Visible"
    HIDDEN = "hidden", "Hidden"


class Post(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name="posts")
    exam = models.ForeignKey(Exam, on_delete=models.SET_NULL, null=True, blank=True, related_name="posts")
    slug = models.SlugField(unique=True, max_length=255, allow_unicode=True)
    title = models.CharField(max_length=512)
    body = models.TextField()
    image = models.ImageField(upload_to="posts/%Y/%m/", null=True, blank=True)
    tags = ArrayField(models.CharField(max_length=40), default=list, blank=True)
    locale = models.CharField(max_length=2, default="ne")
    status = models.CharField(max_length=8, choices=ContentStatus.choices, default=ContentStatus.VISIBLE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["exam", "created_at"])]

    def __str__(self):
        return self.title


class Comment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name="comments")
    parent_comment = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="replies")
    body = models.TextField()
    status = models.CharField(max_length=8, choices=ContentStatus.choices, default=ContentStatus.VISIBLE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["post"])]


class PostVote(models.Model):
    """value is 1, -1 or 0 (no active vote) — a toggle-off updates to 0
    rather than deleting the row, and `awarded` has to survive that
    toggle: without it, repeatedly toggling a vote off and back on would
    re-award the contribution point every time. A real bug found by
    actually testing the toggle sequence in the original build, not by
    inspection (PLAN.md §9 Phase 4) — kept here from the start instead of
    being rediscovered."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="post_votes")
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="votes")
    value = models.SmallIntegerField()
    awarded = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "post"], name="post_vote_unique"),
        ]


class CommentVote(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="comment_votes")
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE, related_name="votes")
    value = models.SmallIntegerField()
    awarded = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "comment"], name="comment_vote_unique"),
        ]


class Favorite(models.Model):
    """A user starring a post for their own quick-access list — no
    `value`/toggle-off semantics like the votes above, since starring
    isn't a public signal and doesn't earn points: the row simply exists
    or doesn't."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="favorites")
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="favorited_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "post"], name="favorite_unique"),
        ]
        indexes = [models.Index(fields=["user", "created_at"])]


class Contribution(models.Model):
    """One row per point-earning event — summed for the leaderboard, not
    a running counter, so a bad event can be audited or reversed by
    deleting its own row rather than un-doing an aggregate.

    `ref_key` is a free-form string rather than a UUID (it used to be
    `ref_id = UUIDField`) so the same column can anchor idempotency for
    event kinds that have no single row to point at — a quiz attempt id
    still fits, but a streak bonus anchors on an ISO date
    ("2026-12-17") and a weekly/monthly payout anchors on a period key
    ("2026-W51", "2026-12"). The (user, kind, ref_key) uniqueness below
    is what actually makes awards idempotent — "don't award this twice"
    is enforced by the database, not trusted to calling code."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="contributions")
    points = models.IntegerField()
    kind = models.CharField(max_length=32)  # e.g. "post_created", "post_upvoted", "quiz_completed"
    ref_key = models.CharField(max_length=64, null=True, blank=True)
    note = models.CharField(max_length=255, null=True, blank=True)  # required for kind="manual_adjustment"
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "created_at"])]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "kind", "ref_key"],
                condition=models.Q(ref_key__isnull=False),
                name="contribution_idempotent",
            ),
        ]
