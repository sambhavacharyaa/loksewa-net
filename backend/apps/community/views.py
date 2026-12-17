from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.http import Http404, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from apps.common.seo import plain_excerpt, robots_directive, safe_json_ld
from apps.exams.models import Exam

from . import services
from .models import Comment, Post


def post_detail(request, slug):
    post = services.get_post_by_slug(slug, user=request.user)
    if post is None:
        raise Http404
    comments = services.get_comments_for_post(post, user=request.user)

    schema = {
        "@context": "https://schema.org",
        "@type": "DiscussionForumPosting",
        "headline": post.title,
        "text": plain_excerpt(post.body, 2000),
        "datePublished": post.created_at.isoformat(),
        "dateModified": post.updated_at.isoformat(),
        "url": request.build_absolute_uri(request.path),
        "interactionStatistic": [
            {
                "@type": "InteractionCounter",
                "interactionType": "https://schema.org/LikeAction",
                "userInteractionCount": post.score or 0,
            },
            {
                "@type": "InteractionCounter",
                "interactionType": "https://schema.org/CommentAction",
                "userInteractionCount": post.comment_count or 0,
            },
        ],
    }
    if post.author.name:
        schema["author"] = {"@type": "Person", "name": post.author.name}

    return render(
        request,
        "community/post_detail.html",
        {"post": post, "comments": comments, "structured_data_json": safe_json_ld(schema)},
    )


@login_required
def new_post(request):
    exams = Exam.objects.all().order_by("title_ne")
    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        body = request.POST.get("body", "").strip()
        exam_id = request.POST.get("exam_id") or None
        tags = [t.strip() for t in request.POST.get("tags", "").split(",") if t.strip()][:8]
        image = request.FILES.get("image")
        locale = request.LANGUAGE_CODE[:2] if hasattr(request, "LANGUAGE_CODE") else "ne"
        if title and body:
            post = services.create_post(
                request.user, title, body, locale, exam_id=exam_id, image=image, tags=tags
            )
            return redirect("community:post_detail", slug=post.slug)
        messages.error(request, "Title and body are required.")
    return render(request, "community/new_post.html", {"exams": exams})


@login_required
def edit_post(request, slug):
    post = get_object_or_404(Post, slug=slug)
    if post.author_id != request.user.id:
        return HttpResponseForbidden()
    exams = Exam.objects.all().order_by("title_ne")
    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        body = request.POST.get("body", "").strip()
        exam_id = request.POST.get("exam_id") or None
        tags = [t.strip() for t in request.POST.get("tags", "").split(",") if t.strip()][:8]
        image = request.FILES.get("image")
        if title and body:
            services.update_post(post, title, body, exam_id=exam_id, image=image, tags=tags)
            return redirect("community:post_detail", slug=post.slug)
        messages.error(request, "Title and body are required.")
    return render(request, "community/new_post.html", {"exams": exams, "post": post})


@login_required
@require_http_methods(["POST"])
def delete_post(request, slug):
    post = get_object_or_404(Post, slug=slug)
    if post.author_id != request.user.id:
        return HttpResponseForbidden()
    services.delete_post(post)
    return redirect("home")


@login_required
@require_http_methods(["POST"])
def edit_comment(request, comment_id):
    comment = get_object_or_404(Comment, id=comment_id)
    if comment.author_id != request.user.id:
        return HttpResponseForbidden()
    body = request.POST.get("body", "").strip()
    if body:
        services.update_comment(comment, body)
    next_url = request.POST.get("next")
    return redirect(next_url) if next_url else redirect("community:post_detail", slug=comment.post.slug)


@login_required
@require_http_methods(["POST"])
def delete_comment(request, comment_id):
    comment = get_object_or_404(Comment, id=comment_id)
    if comment.author_id != request.user.id:
        return HttpResponseForbidden()
    services.delete_comment(comment)
    next_url = request.POST.get("next")
    return redirect(next_url) if next_url else redirect("community:post_detail", slug=comment.post.slug)


@login_required
@require_http_methods(["POST"])
def add_comment(request, slug):
    post = get_object_or_404(Post, slug=slug)
    body = request.POST.get("body", "").strip()
    parent_comment_id = request.POST.get("parent_comment_id") or None
    if body:
        services.create_comment(request.user, post, body, parent_comment_id=parent_comment_id)
    return redirect("community:post_detail", slug=post.slug)


@login_required
@require_http_methods(["POST"])
def vote_post(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    value = int(request.POST.get("value", "0"))
    new_value = services.vote_on_post(request.user, post, value)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        score = post.votes.aggregate(total=Sum("value"))["total"] or 0
        return JsonResponse({"liked": new_value == 1, "score": score})
    next_url = request.POST.get("next")
    return redirect(next_url) if next_url else redirect("community:post_detail", slug=post.slug)


@login_required
@require_http_methods(["POST"])
def vote_comment(request, comment_id):
    comment = get_object_or_404(Comment, id=comment_id)
    value = int(request.POST.get("value", "0"))
    new_value = services.vote_on_comment(request.user, comment, value)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        score = comment.votes.aggregate(total=Sum("value"))["total"] or 0
        return JsonResponse({"liked": new_value == 1, "score": score})
    next_url = request.POST.get("next")
    return redirect(next_url) if next_url else redirect("community:post_detail", slug=comment.post.slug)


@login_required
@require_http_methods(["POST"])
def toggle_favorite(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    is_favorited = services.toggle_favorite(request.user, post)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"favorited": is_favorited})
    next_url = request.POST.get("next")
    return redirect(next_url) if next_url else redirect("community:post_detail", slug=post.slug)


@login_required
def favorites(request):
    posts = services.list_favorites(request.user, limit=50)
    return render(request, "community/favorites.html", {"posts": posts})


@login_required
@require_http_methods(["POST"])
def report(request, kind, ref_id):
    if kind not in ("post", "comment", "notice"):
        return HttpResponseForbidden()
    services.report_content(request.user, kind, ref_id)
    messages.success(request, "रिपोर्ट पठाइयो।")
    return redirect(request.POST.get("next") or "home")


def leaderboard(request):
    from apps.gamification.services import get_hall_of_fame, get_leaderboard_view

    period = request.GET.get("period", "all")
    if period not in ("weekly", "monthly", "all"):
        period = "all"
    board = get_leaderboard_view(period=period, limit=20, current_user=request.user)
    hall_of_fame = get_hall_of_fame()
    # Thin-content guard: an "all" view with zero rows and nobody in the Hall
    # of Fame has nothing a search result would show — same real-content bar
    # as the "all" period gets checked for the sitemap entry in
    # `apps/common/views.py:sitemap_xml`. A query string (`?period=`) is
    # always a filtered variant of the one canonical URL regardless of
    # content, per the clean-canonical rule below.
    has_content = bool(get_leaderboard_view(period="all", limit=1)["rows"]) or hall_of_fame.exists()
    return render(
        request,
        "community/leaderboard.html",
        {
            "rows": board["rows"],
            "me": board["me"],
            "period": period,
            "hall_of_fame": hall_of_fame,
            "seo_robots": robots_directive(has_content=has_content, filtered=bool(request.GET)),
        },
    )


def search(request):
    query = request.GET.get("q", "").strip()
    posts = services.search_posts(query, user=request.user) if query else []
    return render(request, "community/search_results.html", {"query": query, "posts": posts})
