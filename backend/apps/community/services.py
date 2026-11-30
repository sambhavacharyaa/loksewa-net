from django.conf import settings
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q, Sum
from django.utils import timezone

from apps.accounts.models import User
from apps.common.slugify import slugify

from .models import Comment, CommentVote, ContentStatus, Contribution, Favorite, Post, PostVote

AWARD_UPVOTES_REQUIRED = 5  # distinct net-positive upvotes before a post/comment earns its author points


def _unique_slug(title: str) -> str:
    base = slugify(title) or "post"
    slug = base
    n = 2
    while Post.objects.filter(slug=slug).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


def create_post(author: User, title: str, body: str, locale: str, exam_id=None, image=None, tags=None) -> Post:
    return Post.objects.create(
        author=author,
        exam_id=exam_id,
        slug=_unique_slug(title),
        title=title,
        body=body,
        locale=locale,
        image=image,
        tags=tags or [],
    )


def create_comment(author: User, post: Post, body: str, parent_comment_id=None) -> Comment:
    return Comment.objects.create(author=author, post=post, body=body, parent_comment_id=parent_comment_id)


@transaction.atomic
def _cast_vote(vote_model, target_pk_field: str, user: User, target, value: int):
    """Shared toggle logic for post/comment votes. `value` is the vote the
    user is clicking: 1 or -1. Clicking the same value again toggles it off
    (back to 0); clicking the opposite value flips it. The `awarded` flag,
    once True, is never reset — so a later downvote-brigade can't claw back
    points already earned (the anti-farming fix carried over from the
    original build)."""
    lookup = {"user": user, target_pk_field: target}
    vote, _created = vote_model.objects.select_for_update().get_or_create(defaults={"value": 0}, **lookup)

    new_value = 0 if vote.value == value else value
    vote.value = new_value
    vote.save(update_fields=["value"])

    if not vote.awarded:
        net_upvotes = (
            vote_model.objects.filter(**{target_pk_field: target}, value=1).count()
        )
        if net_upvotes >= AWARD_UPVOTES_REQUIRED:
            vote.awarded = True
            vote.save(update_fields=["awarded"])
            author_id = getattr(target, "author_id")
            Contribution.objects.create(
                user_id=author_id,
                points=10,
                kind=vote_model.__name__.lower(),
                ref_id=target.pk,
            )

    return new_value


def vote_on_post(user: User, post: Post, value: int) -> int:
    return _cast_vote(PostVote, "post", user, post, value)


def vote_on_comment(user: User, comment: Comment, value: int) -> int:
    return _cast_vote(CommentVote, "comment", user, comment, value)


def report_content(user: User, kind: str, ref_id) -> None:
    from apps.notices.models import ReviewKind, ReviewQueueItem

    ReviewQueueItem.objects.create(
        kind=ReviewKind.CONTENT_REPORT,
        payload={"reported_by": str(user.id), "target_kind": kind, "ref_id": str(ref_id)},
    )


def _liked_by(vote_model, target_pk_field: str, user: User | None):
    """`Exists` annotation for whether `user` has an active like (value=1)
    on each row — used to render the like button already filled in,
    instead of only ever showing it unpressed."""
    if user is None or not user.is_authenticated:
        return None
    return Exists(vote_model.objects.filter(**{target_pk_field: OuterRef("pk"), "user": user, "value": 1}))


def _favorited_by(user: User | None):
    """Same idea as `_liked_by`, for the star/favorite toggle — a plain
    row-exists check, not a vote value."""
    if user is None or not user.is_authenticated:
        return None
    return Exists(Favorite.objects.filter(post=OuterRef("pk"), user=user))


def _annotate_post_qs(qs, user: User | None):
    qs = qs.annotate(score=Sum("votes__value"), comment_count=Count("comments", distinct=True))
    liked = _liked_by(PostVote, "post", user)
    if liked is not None:
        qs = qs.annotate(liked=liked)
    favorited = _favorited_by(user)
    if favorited is not None:
        qs = qs.annotate(favorited=favorited)
    return qs


def list_posts(exam_id=None, limit: int = 20, user: User | None = None):
    qs = Post.objects.filter(status=ContentStatus.VISIBLE).select_related("author", "exam")
    if exam_id:
        qs = qs.filter(exam_id=exam_id)
    qs = _annotate_post_qs(qs, user)
    return qs.order_by("-created_at")[:limit]


def search_posts(query: str, limit: int = 20, user: User | None = None):
    qs = (
        Post.objects.filter(status=ContentStatus.VISIBLE)
        .filter(Q(title__icontains=query) | Q(body__icontains=query))
        .select_related("author", "exam")
    )
    qs = _annotate_post_qs(qs, user)
    return qs.order_by("-created_at")[:limit]


def get_post_by_slug(slug: str, user: User | None = None) -> Post | None:
    qs = Post.objects.filter(slug=slug, status=ContentStatus.VISIBLE).select_related("author", "exam")
    qs = _annotate_post_qs(qs, user)
    return qs.first()


def toggle_favorite(user: User, post: Post) -> bool:
    """Returns the new state: True if the post is now favorited, False if
    this call removed an existing favorite."""
    fav, created = Favorite.objects.get_or_create(user=user, post=post)
    if not created:
        fav.delete()
        return False
    return True


def list_posts_by_author(author: User, limit: int = 20, viewer: User | None = None):
    """A user's own posts — `author` is whose profile this is, `viewer`
    is whoever's looking (for the like/favorite-state annotations, same
    as every other post listing here), and the two are often different
    people, unlike `list_favorites`."""
    qs = Post.objects.filter(author=author, status=ContentStatus.VISIBLE).select_related("author", "exam")
    qs = _annotate_post_qs(qs, viewer)
    return qs.order_by("-created_at")[:limit]


def list_favorites(user: User, limit: int = 20):
    qs = Post.objects.filter(status=ContentStatus.VISIBLE, favorited_by__user=user).select_related(
        "author", "exam"
    )
    qs = _annotate_post_qs(qs, user)
    return qs.order_by("-favorited_by__created_at")[:limit]


def get_comments_for_post(post: Post, user: User | None = None):
    qs = (
        Comment.objects.filter(post=post, status=ContentStatus.VISIBLE)
        .select_related("author")
        .annotate(score=Sum("votes__value"))
    )
    liked = _liked_by(CommentVote, "comment", user)
    if liked is not None:
        qs = qs.annotate(liked=liked)
    return qs.order_by("created_at")


def get_user_total_points(user: User) -> int:
    return Contribution.objects.filter(user=user).aggregate(total=Sum("points"))["total"] or 0


def get_leaderboard(limit: int = 20):
    rows = list(
        Contribution.objects.values("user_id", "user__name", "user__username", "user__avatar", "user__image")
        .annotate(total_points=Sum("points"))
        .order_by("-total_points")[:limit]
    )
    for row in rows:
        # `.values()` gives the raw ImageField path, not a resolved URL —
        # same uploaded-avatar-wins-over-OAuth-picture rule as
        # `User.avatar_url`, just reimplemented for a dict row instead of
        # a model instance.
        avatar_path = row.pop("user__avatar")
        row["avatar_url"] = (settings.MEDIA_URL + avatar_path) if avatar_path else row["user__image"]
    return rows
