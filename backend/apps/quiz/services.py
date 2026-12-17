import datetime

from django.db import transaction
from django.db.models import Count, F, Max, Q
from django.utils import timezone

from apps.accounts.models import User
from apps.questions.models import Explanation, Question, QuestionStatus

from .models import Attempt, AttemptAnswer, MockTest, MockTestQuestion, TopicMastery


def pick_random_questions(limit: int, syllabus_node_id=None):
    """Random published questions, optionally scoped to one syllabus node
    (topic practice) or across everything (daily/mixed quiz)."""
    qs = Question.objects.filter(status=QuestionStatus.PUBLISHED)
    if syllabus_node_id:
        qs = qs.filter(syllabus_node_id=syllabus_node_id)
    return list(qs.order_by("?")[:limit])


def create_attempt(user: User, syllabus_node_id, total_questions: int) -> Attempt:
    return Attempt.objects.create(user=user, syllabus_node_id=syllabus_node_id, total_questions=total_questions)


def to_public_question(q: Question) -> dict:
    """Strips the correct answer before a question ever reaches a
    template the browser can view-source — the quiz UI never receives it,
    same reasoning as the original build."""
    return {"id": str(q.id), "stem_ne": q.stem_ne, "stem_en": q.stem_en, "options": q.options}


@transaction.atomic
def submit_attempt(user: User, attempt_id, answers: list[dict], locale: str = "ne", ip_address: str | None = None) -> dict:
    """Scores an attempt and updates topic_mastery per question's own
    syllabus node (not the attempt's — a daily/mixed quiz has no single
    node, but each question still belongs to one)."""
    try:
        attempt = Attempt.objects.select_for_update().get(id=attempt_id, user=user)
    except Attempt.DoesNotExist:
        raise ValueError("Attempt not found")
    if attempt.finished_at is not None:
        raise ValueError("Attempt already submitted")

    question_ids = [a["question_id"] for a in answers]
    questions_by_id = {str(q.id): q for q in Question.objects.filter(id__in=question_ids)}

    explanations = {
        (str(e.question_id), e.level): e.body
        for e in Explanation.objects.filter(question_id__in=question_ids, locale=locale)
    }

    results = []
    score = 0
    for answer in answers:
        question = questions_by_id.get(str(answer["question_id"]))
        if not question:
            continue  # stale/deleted question — skip rather than crash the attempt

        is_correct = answer.get("chosen_option_key") == question.correct_option_key
        if is_correct:
            score += 1

        AttemptAnswer.objects.update_or_create(
            attempt=attempt,
            question=question,
            defaults={"chosen_option_key": answer.get("chosen_option_key"), "is_correct": is_correct},
        )

        mastery, _ = TopicMastery.objects.get_or_create(
            user=user, syllabus_node_id=question.syllabus_node_id, defaults={"correct": 0, "total": 0}
        )
        TopicMastery.objects.filter(pk=mastery.pk).update(
            correct=F("correct") + (1 if is_correct else 0), total=F("total") + 1, last_seen_at=timezone.now()
        )

        standard = explanations.get((str(question.id), "standard"))
        simple = explanations.get((str(question.id), "simple"))
        results.append(
            {
                "question_id": str(question.id),
                "chosen_option_key": answer.get("chosen_option_key"),
                "correct_option_key": question.correct_option_key,
                "is_correct": is_correct,
                "explanation": {"standard": standard, "simple": simple} if standard and simple else None,
            }
        )

    attempt.finished_at = timezone.now()
    attempt.score = score
    attempt.total_questions = len(results)
    if ip_address:
        attempt.ip_address = ip_address
    attempt.save()

    return {"score": score, "total": len(results), "results": results}


def get_current_streak(user: User) -> int:
    """Consecutive days (ending today or yesterday) with at least one
    finished attempt. Computed on the fly, not stored — one query, no
    extra state that can drift out of sync with `attempts`."""
    days = list(
        Attempt.objects.filter(user=user, finished_at__isnull=False)
        .annotate(day=F("finished_at__date"))
        .values_list("day", flat=True)
        .distinct()
        .order_by("-day")
    )
    if not days:
        return 0

    today = timezone.now().date()
    if days[0] not in (today, today - datetime.timedelta(days=1)):
        return 0

    streak = 1
    for i in range(1, len(days)):
        if (days[i - 1] - days[i]).days == 1:
            streak += 1
        else:
            break
    return streak


# --- Mock tests -----------------------------------------------------------

def create_mock_test(exam_id, title_ne: str, title_en: str, duration_minutes: int) -> MockTest:
    return MockTest.objects.create(
        exam_id=exam_id, title_ne=title_ne, title_en=title_en, duration_minutes=duration_minutes
    )


def add_questions_to_mock_test(mock_test: MockTest, question_ids: list[str]) -> None:
    if not question_ids:
        return
    current_max = (
        MockTestQuestion.objects.filter(mock_test=mock_test).aggregate(m=Max("sort_order"))["m"]
    )
    start = (current_max if current_max is not None else -1) + 1
    MockTestQuestion.objects.bulk_create(
        [
            MockTestQuestion(mock_test=mock_test, question_id=qid, sort_order=start + i)
            for i, qid in enumerate(question_ids)
        ],
        ignore_conflicts=True,
    )


def list_mock_tests():
    return (
        MockTest.objects.select_related("exam")
        .annotate(
            question_count=Count("mock_test_questions", distinct=True),
            attempt_count=Count("attempts", filter=Q(attempts__finished_at__isnull=False), distinct=True),
        )
        .order_by("-created_at")
    )


def get_mock_test_questions(mock_test: MockTest):
    return [
        mtq.question
        for mtq in MockTestQuestion.objects.filter(mock_test=mock_test).select_related("question").order_by("sort_order")
    ]


def start_mock_test_attempt(user: User, mock_test: MockTest, total_questions: int) -> Attempt:
    return Attempt.objects.create(user=user, mock_test=mock_test, total_questions=total_questions)


def get_mock_test_percentile(mock_test: MockTest, score: int) -> int:
    """Percentile rank against every other finisher — the share of other
    finishers this score beats or ties, excluding self from a lone-attempt
    edge case (a solo first attempt reads as 100th percentile, not an
    undefined 0/0)."""
    finished_scores = list(
        Attempt.objects.filter(mock_test=mock_test, finished_at__isnull=False).values_list("score", flat=True)
    )
    total = len(finished_scores)
    if total <= 1:
        return 100
    lower_or_equal = sum(1 for s in finished_scores if (s or 0) <= score)
    # Clamped defensively: the "-1" assumes `score` is the caller's own
    # finished attempt and therefore always counted once in
    # `lower_or_equal` — true for every real call site, but a caller that
    # ever passes a score lower than all finishers (not its own, or
    # called before its own row is visible) would otherwise get a
    # nonsensical negative percentile.
    return max(0, min(100, round(100 * (lower_or_equal - 1) / (total - 1))))


def get_section_breakdown(attempt: Attempt) -> list[dict]:
    """Per-section accuracy for one finished attempt — not lifetime
    mastery, just this attempt, grouped by each answered question's own
    chapter."""
    rows = (
        AttemptAnswer.objects.filter(attempt=attempt)
        .select_related("question__syllabus_node")
        .values("question__syllabus_node_id", "question__syllabus_node__title_ne", "question__syllabus_node__title_en", "is_correct")
    )
    by_node: dict[str, dict] = {}
    for row in rows:
        node_id = str(row["question__syllabus_node_id"])
        entry = by_node.setdefault(
            node_id,
            {
                "syllabus_node_id": node_id,
                "title_ne": row["question__syllabus_node__title_ne"],
                "title_en": row["question__syllabus_node__title_en"],
                "correct": 0,
                "total": 0,
            },
        )
        entry["total"] += 1
        if row["is_correct"]:
            entry["correct"] += 1
    return list(by_node.values())
