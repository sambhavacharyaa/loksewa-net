from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from apps.common.seo import robots_directive
from apps.exams.models import Exam, SyllabusNode
from apps.questions.models import Explanation, QuestionStatus

from . import services
from .models import Attempt, MockTest


def index(request):
    exam_groups = []
    for exam in Exam.objects.all().order_by("title_ne"):
        nodes = (
            SyllabusNode.objects.filter(exam=exam)
            .annotate(
                question_count=Count(
                    "questions", filter=Q(questions__status=QuestionStatus.PUBLISHED), distinct=True
                )
            )
            .order_by("sort_order")
        )
        topics = [n for n in nodes if n.question_count > 0]
        exam_groups.append({"exam": exam, "topics": topics})
    mock_tests = services.list_mock_tests()[:5]
    has_content = any(g["topics"] for g in exam_groups)
    return render(
        request,
        "quiz/index.html",
        {
            "exam_groups": exam_groups,
            "mock_tests": mock_tests,
            "seo_robots": robots_directive(has_content=has_content),
        },
    )


@login_required
def daily_quiz(request):
    questions = services.pick_random_questions(10)
    if not questions:
        return render(request, "quiz/empty.html")
    attempt = services.create_attempt(request.user, None, len(questions))
    return render(
        request,
        "quiz/take.html",
        {"attempt": attempt, "questions": questions, "title_ne": "आजको क्विज", "title_en": "Daily quiz"},
    )


@login_required
def topic_quiz(request, syllabus_node_id):
    node = get_object_or_404(SyllabusNode, id=syllabus_node_id)
    questions = services.pick_random_questions(10, syllabus_node_id=node.id)
    if not questions:
        return render(request, "quiz/empty.html")
    attempt = services.create_attempt(request.user, node.id, len(questions))
    return render(
        request,
        "quiz/take.html",
        {"attempt": attempt, "questions": questions, "title_ne": node.title_ne, "title_en": node.title_en},
    )


def mock_list(request):
    mock_tests = services.list_mock_tests()
    return render(
        request,
        "quiz/mock_list.html",
        {"mock_tests": mock_tests, "seo_robots": robots_directive(has_content=mock_tests.exists())},
    )


@login_required
def mock_detail(request, mock_test_id):
    mock_test = get_object_or_404(MockTest, id=mock_test_id)
    questions = services.get_mock_test_questions(mock_test)
    if not questions:
        return render(request, "quiz/empty.html")
    attempt = services.start_mock_test_attempt(request.user, mock_test, len(questions))
    return render(
        request,
        "quiz/take.html",
        {
            "attempt": attempt,
            "questions": questions,
            "title_ne": mock_test.title_ne,
            "title_en": mock_test.title_en,
            "mock_test": mock_test,
        },
    )


@login_required
@require_http_methods(["POST"])
def submit(request, attempt_id):
    answers = []
    for key, value in request.POST.items():
        if key.startswith("q_"):
            answers.append({"question_id": key[2:], "chosen_option_key": value})

    locale = request.LANGUAGE_CODE[:2] if hasattr(request, "LANGUAGE_CODE") else "ne"
    try:
        services.submit_attempt(
            request.user, attempt_id, answers, locale=locale, ip_address=request.META.get("REMOTE_ADDR")
        )
    except ValueError:
        pass  # already submitted / not found — fall through to the (already scored) result page

    # Separate app, separate concern: scoring an attempt always succeeds or
    # no-ops above; awarding points is the gamification app's own job, and
    # idempotent either way (DB-constrained), so it's safe to always call.
    from apps.gamification import services as gamification_services

    gamification_services.award_for_attempt(attempt_id)

    return redirect("quiz:result", attempt_id=attempt_id)


@login_required
def result(request, attempt_id):
    attempt = get_object_or_404(Attempt, id=attempt_id, user=request.user)
    locale = request.LANGUAGE_CODE[:2] if hasattr(request, "LANGUAGE_CODE") else "ne"

    answers = attempt.answers.select_related("question").order_by("answered_at")
    explanations = {
        (str(e.question_id), e.level): e.body
        for e in Explanation.objects.filter(
            question_id__in=[a.question_id for a in answers], locale=locale
        )
    }

    rows = []
    for a in answers:
        rows.append(
            {
                "question": a.question,
                "chosen_option_key": a.chosen_option_key,
                "is_correct": a.is_correct,
                "standard": explanations.get((str(a.question_id), "standard")),
                "simple": explanations.get((str(a.question_id), "simple")),
            }
        )

    percentile = None
    section_breakdown = None
    if attempt.mock_test_id:
        percentile = services.get_mock_test_percentile(attempt.mock_test, attempt.score or 0)
        section_breakdown = services.get_section_breakdown(attempt)

    from apps.gamification.services import get_points_awarded_for_attempt

    return render(
        request,
        "quiz/result.html",
        {
            "attempt": attempt,
            "rows": rows,
            "percentile": percentile,
            "section_breakdown": section_breakdown,
            "points_awarded": get_points_awarded_for_attempt(attempt_id),
        },
    )
