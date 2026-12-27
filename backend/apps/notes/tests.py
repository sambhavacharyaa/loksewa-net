import time
import uuid
from io import StringIO

from django.core import signing
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.community.models import Contribution
from apps.exams.models import Exam

from .models import Chapter, ChapterMCQ, ChapterProgress, ChapterQuizResult, ChapterStatus, Paper
from .services import (
    CHAPTER_QUIZ_POINTS,
    MIN_SECONDS_BETWEEN_START_AND_SUBMIT,
    PASSING_SCORE,
    _QUIZ_TOKEN_SALT,
    extract_toc,
    issue_quiz_start_token,
    parse_front_matter,
    render_body,
    submit_chapter_quiz,
)


def _make_user(username, *, verified=True):
    user = User.objects.create_user(email=f"{username}@example.com", name=username)
    user.username = username
    if verified:
        user.email_verified_at = timezone.now()
    user.save()
    return user


def _make_chapter(n_mcqs=10, correct_key="a"):
    exam = Exam.objects.create(slug="kharidar-test", title_ne="खरिदार", title_en="Kharidar")
    paper = Paper.objects.create(exam=exam, slug="paper-1", name_ne="पत्र १", name_en="Paper 1", order=1)
    chapter = Chapter.objects.create(
        paper=paper,
        slug="test-chapter",
        title_ne="परीक्षण च्याप्टर",
        body_md="# test",
        body_html="<h2 id=\"x\">test</h2>",
        meta_description="test",
        status=ChapterStatus.PUBLISHED,
    )
    for i in range(n_mcqs):
        ChapterMCQ.objects.create(
            chapter=chapter,
            question_ne=f"Q{i}",
            options=[{"key": "a", "text_ne": "A"}, {"key": "b", "text_ne": "B"}],
            correct_option_key=correct_key,
            order=i,
        )
    return chapter


def _issue_backdated_token(chapter_id, seconds_ago):
    return signing.dumps({"chapter_id": str(chapter_id), "issued_at": time.time() - seconds_ago}, salt=_QUIZ_TOKEN_SALT)


def _all_correct_answers(chapter, key="a"):
    return {str(mcq.id): key for mcq in chapter.mcqs.all()}


class RenderBodyTests(TestCase):
    def test_strips_front_matter_and_comments_renders_markdown(self):
        raw = (
            "---\nmeta_description: \"d\"\n---\n"
            "<!-- draft note -->\n"
            "## शीर्षक\n\nसामग्री **बोल्ड**।\n"
        )
        html = render_body(raw)
        self.assertIn("<h2", html)
        self.assertIn("<strong>बोल्ड</strong>", html)
        self.assertNotIn("draft note", html)
        self.assertNotIn("meta_description", html)

    def test_sanitizes_script_tags(self):
        html = render_body("## हेडिङ\n\n<script>alert(1)</script>\n\nठीक।")
        self.assertNotIn("<script", html)

    def test_details_with_markdown_attr_renders_nested_markdown(self):
        raw = "<details markdown=\"1\"><summary>स</summary>\n\n- एक\n- दुई\n\n</details>"
        html = render_body(raw)
        self.assertIn("<li>एक</li>", html)


class FrontMatterTests(TestCase):
    def test_parses_scalar_and_list(self):
        raw = '---\nmeta_description: "विवरण"\nsources:\n  - "स्रोत १"\n  - "स्रोत २"\n---\nbody'
        data = parse_front_matter(raw)
        self.assertEqual(data["meta_description"], "विवरण")
        self.assertEqual(data["sources"], ["स्रोत १", "स्रोत २"])


class TocTests(TestCase):
    def test_extracts_headings_in_order(self):
        html = '<h2 id="a">एक</h2><p>x</p><h3 id="b">दुई <em>तीन</em></h3>'
        toc = extract_toc(html)
        self.assertEqual(toc, [{"id": "a", "text": "एक", "level": 2}, {"id": "b", "text": "दुई तीन", "level": 3}])


class QuizTokenTests(TestCase):
    def test_token_round_trips_elapsed_seconds(self):
        from .services import verify_quiz_elapsed_seconds

        chapter = _make_chapter(n_mcqs=1)
        token = issue_quiz_start_token(chapter.id)
        time.sleep(1.1)
        elapsed = verify_quiz_elapsed_seconds(token, chapter.id)
        self.assertIsNotNone(elapsed)
        self.assertGreaterEqual(elapsed, 1.0)

    def test_wrong_chapter_id_rejected(self):
        from .services import verify_quiz_elapsed_seconds

        chapter = _make_chapter(n_mcqs=1)
        token = issue_quiz_start_token(chapter.id)
        self.assertIsNone(verify_quiz_elapsed_seconds(token, uuid.uuid4()))

    def test_garbage_token_rejected(self):
        from .services import verify_quiz_elapsed_seconds

        chapter = _make_chapter(n_mcqs=1)
        self.assertIsNone(verify_quiz_elapsed_seconds("not-a-real-token", chapter.id))
        self.assertIsNone(verify_quiz_elapsed_seconds("", chapter.id))


class SubmitChapterQuizTests(TestCase):
    def test_fail_then_pass_awards_points_only_on_pass(self):
        chapter = _make_chapter(n_mcqs=10, correct_key="a")
        user = _make_user("failthenpass")
        token = _issue_backdated_token(chapter.id, MIN_SECONDS_BETWEEN_START_AND_SUBMIT + 5)

        # Fail: only 2 of 10 correct.
        answers = _all_correct_answers(chapter, key="b")
        for mcq_id in list(answers)[:2]:
            answers[mcq_id] = "a"
        result = submit_chapter_quiz(user, chapter, answers, token)
        self.assertFalse(result["passed"])
        self.assertEqual(result["awarded_points"], 0)
        self.assertFalse(Contribution.objects.filter(user=user, kind="chapter_quiz_completed").exists())
        qr = ChapterQuizResult.objects.get(user=user, chapter=chapter)
        self.assertEqual(qr.attempts_count, 1)
        self.assertEqual(qr.best_score, 2)

        # Pass: all correct, fresh token.
        token2 = _issue_backdated_token(chapter.id, MIN_SECONDS_BETWEEN_START_AND_SUBMIT + 5)
        result2 = submit_chapter_quiz(user, chapter, _all_correct_answers(chapter), token2)
        self.assertTrue(result2["passed"])
        self.assertEqual(result2["awarded_points"], CHAPTER_QUIZ_POINTS)
        contribution = Contribution.objects.get(user=user, kind="chapter_quiz_completed", ref_key=str(chapter.id))
        self.assertEqual(contribution.points, CHAPTER_QUIZ_POINTS)
        qr.refresh_from_db()
        self.assertEqual(qr.attempts_count, 2)
        self.assertEqual(qr.best_score, 10)

    def test_pass_then_retake_never_reawards(self):
        chapter = _make_chapter(n_mcqs=10, correct_key="a")
        user = _make_user("passretake")
        token = _issue_backdated_token(chapter.id, MIN_SECONDS_BETWEEN_START_AND_SUBMIT + 5)
        submit_chapter_quiz(user, chapter, _all_correct_answers(chapter), token)
        self.assertEqual(Contribution.objects.filter(user=user, kind="chapter_quiz_completed").count(), 1)

        token2 = _issue_backdated_token(chapter.id, MIN_SECONDS_BETWEEN_START_AND_SUBMIT + 5)
        result = submit_chapter_quiz(user, chapter, _all_correct_answers(chapter), token2)
        self.assertEqual(result["awarded_points"], 0)
        self.assertEqual(Contribution.objects.filter(user=user, kind="chapter_quiz_completed").count(), 1)

    def test_too_fast_submit_stores_result_but_no_points(self):
        chapter = _make_chapter(n_mcqs=10, correct_key="a")
        user = _make_user("toofast")
        token = _issue_backdated_token(chapter.id, MIN_SECONDS_BETWEEN_START_AND_SUBMIT - 20)
        result = submit_chapter_quiz(user, chapter, _all_correct_answers(chapter), token)
        self.assertTrue(result["too_fast"])
        self.assertTrue(result["passed"])
        self.assertEqual(result["awarded_points"], 0)
        self.assertFalse(Contribution.objects.filter(user=user, kind="chapter_quiz_completed").exists())
        self.assertTrue(ChapterQuizResult.objects.filter(user=user, chapter=chapter).exists())

    def test_missing_token_treated_as_too_fast_but_still_scores(self):
        chapter = _make_chapter(n_mcqs=10, correct_key="a")
        user = _make_user("notoken")
        result = submit_chapter_quiz(user, chapter, _all_correct_answers(chapter), "")
        self.assertTrue(result["too_fast"])
        self.assertEqual(result["score"], 10)
        self.assertEqual(result["awarded_points"], 0)

    def test_double_submit_awards_once(self):
        chapter = _make_chapter(n_mcqs=10, correct_key="a")
        user = _make_user("doublesubmit")
        token = _issue_backdated_token(chapter.id, MIN_SECONDS_BETWEEN_START_AND_SUBMIT + 5)
        answers = _all_correct_answers(chapter)
        submit_chapter_quiz(user, chapter, answers, token)
        submit_chapter_quiz(user, chapter, answers, token)
        self.assertEqual(Contribution.objects.filter(user=user, kind="chapter_quiz_completed").count(), 1)
        qr = ChapterQuizResult.objects.get(user=user, chapter=chapter)
        self.assertEqual(qr.attempts_count, 2)

    def test_anonymous_submit_scores_but_persists_nothing(self):
        chapter = _make_chapter(n_mcqs=10, correct_key="a")
        result = submit_chapter_quiz(None, chapter, _all_correct_answers(chapter), issue_quiz_start_token(chapter.id))
        self.assertEqual(result["score"], 10)
        self.assertEqual(result["awarded_points"], 0)
        self.assertFalse(ChapterQuizResult.objects.exists())
        self.assertFalse(Contribution.objects.exists())

    def test_unverified_user_not_eligible_for_points(self):
        chapter = _make_chapter(n_mcqs=10, correct_key="a")
        user = _make_user("unverified", verified=False)
        token = _issue_backdated_token(chapter.id, MIN_SECONDS_BETWEEN_START_AND_SUBMIT + 5)
        result = submit_chapter_quiz(user, chapter, _all_correct_answers(chapter), token)
        self.assertEqual(result["awarded_points"], 0)
        self.assertFalse(Contribution.objects.filter(user=user).exists())
        # The attempt itself is still recorded.
        self.assertTrue(ChapterQuizResult.objects.filter(user=user, chapter=chapter).exists())


class SubmitChapterQuizConcurrencyTests(TransactionTestCase):
    def test_concurrent_submits_award_points_exactly_once(self):
        import threading

        chapter = _make_chapter(n_mcqs=10, correct_key="a")
        user = _make_user("concurrent")
        answers = _all_correct_answers(chapter)
        tokens = [_issue_backdated_token(chapter.id, MIN_SECONDS_BETWEEN_START_AND_SUBMIT + 5) for _ in range(5)]

        def run(token):
            from django.db import connections

            try:
                submit_chapter_quiz(user, chapter, answers, token)
            finally:
                connections.close_all()

        threads = [threading.Thread(target=run, args=(t,)) for t in tokens]
        for th in threads:
            th.start()
        for th in threads:
            th.join()

        self.assertEqual(Contribution.objects.filter(user=user, kind="chapter_quiz_completed").count(), 1)
        qr = ChapterQuizResult.objects.get(user=user, chapter=chapter)
        self.assertEqual(qr.attempts_count, 5)


class ChapterViewTests(TestCase):
    def setUp(self):
        self.chapter = _make_chapter(n_mcqs=10, correct_key="a")

    def _url(self, name="notes_chapter", locale="ne", **extra):
        from django.urls import reverse
        from django.utils import translation

        kwargs = {"level_slug": self.chapter.paper.exam.slug, "chapter_slug": self.chapter.slug}
        kwargs.update(extra)
        with translation.override(locale):
            return reverse(name, kwargs=kwargs)

    def test_chapter_page_renders_200(self):
        response = self.client.get(self._url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.chapter.title_ne)

    def test_en_prefix_redirects_permanently_to_ne(self):
        response = self.client.get(self._url(locale="en"))
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], self._url(locale="ne"))

    def test_draft_chapter_404s(self):
        self.chapter.status = ChapterStatus.DRAFT
        self.chapter.save(update_fields=["status"])
        response = self.client.get(self._url())
        self.assertEqual(response.status_code, 404)

    def test_quiz_fx_module_loads_only_when_the_chapter_has_mcqs(self):
        response = self.client.get(self._url())
        html = response.content.decode()
        self.assertIn("data-quizfx-root", html)
        self.assertIn("js/quiz-fx.js", html)

    def test_quiz_submit_endpoint_awards_points_for_authenticated_user(self):
        user = _make_user("viewsubmit")
        self.client.force_login(user)
        token = _issue_backdated_token(self.chapter.id, MIN_SECONDS_BETWEEN_START_AND_SUBMIT + 5)
        answers = {str(m.id): "a" for m in self.chapter.mcqs.all()}
        response = self.client.post(
            self._url("notes_quiz_submit"),
            data={"answers": answers, "token": token},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["passed"])
        self.assertEqual(data["awarded_points"], CHAPTER_QUIZ_POINTS)

    def test_mark_read_requires_login(self):
        response = self.client.post(self._url("notes_mark_read"))
        self.assertEqual(response.status_code, 401)

    def test_mark_read_creates_progress_row(self):
        user = _make_user("markread")
        self.client.force_login(user)
        response = self.client.post(self._url("notes_mark_read"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(ChapterProgress.objects.filter(user=user, chapter=self.chapter).exists())

    def test_mistake_report_honeypot_silently_drops(self):
        response = self.client.post(
            self._url("notes_mistake_report"), data={"message": "typo", "website": "http://spam.example"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.chapter.mistake_reports.exists())

    def test_mistake_report_creates_row(self):
        response = self.client.post(self._url("notes_mistake_report"), data={"message": "typo on paragraph 2"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.chapter.mistake_reports.count(), 1)


class NotesListAndLevelViewTests(TestCase):
    def test_list_page_renders_when_empty(self):
        response = self.client.get("/ne/notes/")
        self.assertEqual(response.status_code, 200)

    def test_level_page_404s_when_no_published_chapters(self):
        exam = Exam.objects.create(slug="empty-level", title_ne="खाली", title_en="Empty")
        response = self.client.get(f"/ne/notes/{exam.slug}/")
        self.assertEqual(response.status_code, 404)

    def test_level_page_200s_with_published_chapter(self):
        chapter = _make_chapter()
        response = self.client.get(f"/ne/notes/{chapter.paper.exam.slug}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, chapter.title_ne)

    def test_search_finds_published_chapter(self):
        chapter = _make_chapter()
        response = self.client.get("/ne/notes/", {"q": chapter.title_ne[:4]})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, chapter.title_ne)


class ChapterPublishableTests(TestCase):
    def test_not_publishable_without_mcqs_or_body(self):
        exam = Exam.objects.create(slug="pub-test", title_ne="x", title_en="x")
        paper = Paper.objects.create(exam=exam, slug="paper-1", name_ne="x", name_en="x")
        chapter = Chapter.objects.create(paper=paper, slug="c1", title_ne="x")
        ok, reasons = chapter.is_publishable()
        self.assertFalse(ok)
        self.assertIn("missing body", reasons)
        self.assertIn("no MCQs", reasons)

    def test_publishable_with_body_and_mcqs(self):
        chapter = _make_chapter()
        ok, reasons = chapter.is_publishable()
        self.assertTrue(ok)
        self.assertEqual(reasons, [])


class ImportNotesIdempotencyTests(TestCase):
    def test_rerun_does_not_duplicate_or_wipe_mcqs(self):
        import tempfile
        from pathlib import Path

        exam = Exam.objects.create(slug="kharidar", title_ne="खरिदार", title_en="Kharidar")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "kharidar"
            chapter_dir = root / "paper-1" / "chapter-01-test"
            chapter_dir.mkdir(parents=True)
            (root / "index.md").write_text(
                "| # | Title | Desc | File | Status |\n|---|---|---|---|---|\n"
                "| 1 | परीक्षण (Test) | विवरण | paper-1/chapter-01-test/x.pdf | Approved |\n",
                encoding="utf-8",
            )
            (chapter_dir / "body.md").write_text("## एक\n\nसामग्री।\n", encoding="utf-8")
            (chapter_dir / "mcqs.md").write_text(
                "### Q1\nप्रश्न?\n- A) एक\n- B) दुई\n- C) तीन\n- D) चार\nउत्तर: A\nव्याख्या: किनभने।\n",
                encoding="utf-8",
            )

            out = StringIO()
            call_command("import_notes", f"--root={tmp}", stdout=out)
            chapter = Chapter.objects.get(slug="chapter-01-test")
            self.assertEqual(chapter.mcqs.count(), 1)

            # Admin edits an MCQ; re-import must not wipe it.
            mcq = chapter.mcqs.first()
            mcq.question_ne = "edited by admin"
            mcq.save()

            call_command("import_notes", f"--root={tmp}", stdout=out)
            chapter.refresh_from_db()
            self.assertEqual(chapter.mcqs.count(), 1)
            self.assertEqual(chapter.mcqs.first().question_ne, "edited by admin")
            self.assertEqual(Chapter.objects.filter(slug="chapter-01-test").count(), 1)
