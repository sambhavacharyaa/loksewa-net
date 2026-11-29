from django.db.models import Count, Q
from django.shortcuts import render

from apps.community.services import get_user_total_points, list_posts
from apps.exams.models import Exam
from apps.notices.models import Notice, NoticeStatus
from apps.questions.models import Question, QuestionStatus
from apps.quiz.services import get_current_streak


def home(request):
    published_notices = Notice.objects.filter(status=NoticeStatus.PUBLISHED).order_by("-published_at")[:5]
    has_questions = Question.objects.filter(status=QuestionStatus.PUBLISHED).exists()
    recent_posts = list_posts(limit=10, user=request.user)
    exams = Exam.objects.annotate(
        question_count=Count(
            "syllabus_nodes__questions",
            filter=Q(syllabus_nodes__questions__status=QuestionStatus.PUBLISHED),
            distinct=True,
        )
    ).order_by("title_ne")

    streak = 0
    points = 0
    if request.user.is_authenticated:
        streak = get_current_streak(request.user)
        points = get_user_total_points(request.user)

    return render(
        request,
        "home.html",
        {
            "notices": published_notices,
            "has_questions": has_questions,
            "posts": recent_posts,
            "exams": exams,
            "streak": streak,
            "points": points,
        },
    )


def notes(request):
    return render(request, "notes.html")
