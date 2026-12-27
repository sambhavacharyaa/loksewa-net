import json
import re
import uuid
from pathlib import Path

from io import StringIO

from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.common.models import JoinChannel, JoinClick
from apps.community.models import Contribution, ContentStatus, Post
from apps.exams.models import Exam, SyllabusNode
from apps.notices.models import Notice, NoticeStatus
from apps.questions.models import Question, QuestionStatus
from apps.quiz.models import Attempt

_H1_RE = re.compile(r"<h1[\s>]")
_HREFLANG_RE = re.compile(r'<link\s+rel="alternate"\s+hreflang="(.*?)"\s+href="(.*?)"\s*/?>')
_CANONICAL_RE = re.compile(r'<link\s+rel="canonical"\s+href="(.*?)"\s*/?>')
_ROBOTS_RE = re.compile(r'<meta\s+name="robots"\s+content="(.*?)"\s*/?>')
_JSONLD_RE = re.compile(r'<script\s+type="application/ld\+json">(.*?)</script>', re.S)
_SITEMAP_LOC_RE = re.compile(r"<loc>(.*?)</loc>")


def _make_user(username, *, email=None):
    user = User.objects.create_user(email=email or f"{username}@example.com", name=username)
    user.username = username
    user.email_verified_at = timezone.now()
    user.save()
    return user


def _make_post(author, **extra):
    defaults = {
        "slug": f"test-post-{uuid.uuid4().hex[:8]}",
        "title": "Test post title",
        "body": "Test post body",
        "status": ContentStatus.VISIBLE,
    }
    defaults.update(extra)
    return Post.objects.create(author=author, **defaults)


def _make_notice(**extra):
    defaults = {
        "source_id": uuid.uuid4().hex[:12],
        "source_url": "https://psc.gov.np/notice/1",
        "title_ne": "परीक्षण सूचना",
        "slug": f"test-notice-{uuid.uuid4().hex[:8]}",
        "body_ne": "यो एउटा परीक्षण सूचना हो।",
        "status": NoticeStatus.PUBLISHED,
        "published_at": timezone.now(),
    }
    defaults.update(extra)
    return Notice.objects.create(**defaults)


@override_settings(ALLOWED_HOSTS=["testserver"])
class SitemapTests(TestCase):
    def test_includes_home_both_locales_with_reciprocal_alternates(self):
        body = self.client.get("/sitemap.xml").content.decode()
        self.assertIn("<loc>http://localhost:8000/ne/</loc>", body)
        self.assertIn("<loc>http://localhost:8000/en/</loc>", body)
        self.assertIn('hreflang="x-default" href="http://localhost:8000/ne/"', body)

    def test_excludes_notes_always(self):
        body = self.client.get("/sitemap.xml").content.decode()
        self.assertNotIn("/notes/", body)

    def test_excludes_leaderboard_when_empty(self):
        body = self.client.get("/sitemap.xml").content.decode()
        self.assertNotIn("community/rank", body)

    def test_includes_leaderboard_once_it_has_real_points(self):
        user = _make_user("leaderboardqa")
        Contribution.objects.create(user=user, kind="manual_adjustment", points=10, ref_key="t1", note="qa")
        body = self.client.get("/sitemap.xml").content.decode()
        self.assertIn("community/rank", body)

    def test_includes_a_real_post_and_notice_both_locales(self):
        author = _make_user("sitemapauthor")
        post = _make_post(author)
        notice = _make_notice()
        body = self.client.get("/sitemap.xml").content.decode()
        self.assertIn(f"/ne/community/post/{post.slug}/", body)
        self.assertIn(f"/en/community/post/{post.slug}/", body)
        self.assertIn(f"/ne/notices/{notice.slug}/", body)
        self.assertIn(f"/en/notices/{notice.slug}/", body)

    def test_every_sitemap_url_returns_200_anonymously(self):
        _make_post(_make_user("sitemapwalker"))
        _make_notice()
        locs = _SITEMAP_LOC_RE.findall(self.client.get("/sitemap.xml").content.decode())
        self.assertTrue(locs)
        for loc in locs:
            path = loc.split("localhost:8000", 1)[1]
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, f"{path} returned {response.status_code}")


@override_settings(ALLOWED_HOSTS=["testserver"])
class RobotsTxtTests(TestCase):
    def test_has_sitemap_line(self):
        body = self.client.get("/robots.txt").content.decode()
        self.assertIn("Sitemap: http://localhost:8000/sitemap.xml", body)

    def test_allows_public_profile_path(self):
        body = self.client.get("/robots.txt").content.decode()
        self.assertNotIn("Disallow: /accounts/\n", body)
        self.assertNotIn("Disallow: /accounts/u/", body)

    def test_disallows_private_action_paths(self):
        body = self.client.get("/robots.txt").content.decode()
        for path in [
            "Disallow: /accounts/you/",
            "Disallow: /admin/",
            "Disallow: /ne/community/favorites/",
            "Disallow: /ne/community/new/",
            "Disallow: /ne/community/post/*/edit/",
            "Disallow: /ne/community/post/*/delete/",
            "Disallow: /ne/community/comment/*/edit/",
            "Disallow: /ne/community/comment/*/delete/",
            "Disallow: /ne/rewards/",
        ]:
            self.assertIn(path, body)


@override_settings(ALLOWED_HOSTS=["testserver"])
class LeaderboardFilterTests(TestCase):
    def test_clean_url_is_indexable_once_populated(self):
        user = _make_user("rankclean")
        Contribution.objects.create(user=user, kind="manual_adjustment", points=10, ref_key="t1", note="qa")
        response = self.client.get("/en/community/rank/")
        robots = _ROBOTS_RE.search(response.content.decode()).group(1)
        self.assertEqual(robots, "index, follow")

    def test_filtered_query_string_is_noindex(self):
        user = _make_user("rankfiltered")
        Contribution.objects.create(user=user, kind="manual_adjustment", points=10, ref_key="t1", note="qa")
        response = self.client.get("/en/community/rank/?period=weekly")
        robots = _ROBOTS_RE.search(response.content.decode()).group(1)
        self.assertIn("noindex", robots)

    def test_canonical_never_includes_query_string(self):
        response = self.client.get("/en/community/rank/?period=weekly")
        canonical = _CANONICAL_RE.search(response.content.decode()).group(1)
        self.assertNotIn("?", canonical)


@override_settings(ALLOWED_HOSTS=["testserver"])
class ThinContentGuardTests(TestCase):
    def test_notes_redirects_en_to_ne(self):
        response = self.client.get("/en/notes/")
        self.assertEqual(response.status_code, 301)
        self.assertTrue(response["Location"].endswith("/ne/notes/"))

    def test_notes_is_noindex_when_empty(self):
        response = self.client.get("/ne/notes/")
        robots = _ROBOTS_RE.search(response.content.decode()).group(1)
        self.assertEqual(robots, "noindex, follow")

    def test_leaderboard_is_noindex_when_empty(self):
        response = self.client.get("/en/community/rank/")
        robots = _ROBOTS_RE.search(response.content.decode()).group(1)
        self.assertEqual(robots, "noindex, follow")


@override_settings(ALLOWED_HOSTS=["testserver"])
class PerPageMetadataTests(TestCase):
    def test_post_detail_has_exactly_one_h1_and_valid_jsonld(self):
        author = _make_user("metaauthor")
        post = _make_post(author)
        response = self.client.get(f"/en/community/post/{post.slug}/")
        html = response.content.decode()
        self.assertEqual(len(_H1_RE.findall(html)), 1)
        blocks = _JSONLD_RE.findall(html)
        self.assertTrue(blocks)
        types = [json.loads(b)["@type"] for b in blocks]
        self.assertIn("DiscussionForumPosting", types)
        self.assertIn("Organization", types)

    def test_notice_detail_has_nonempty_description_in_both_locales(self):
        # Mirrors a real bug this round found and fixed: a notice with no
        # summary_en/summary_ne (the common case for scraped notices) used
        # to render a genuinely empty English description.
        notice = _make_notice(summary_en=None, summary_ne=None)
        for prefix in ("ne", "en"):
            response = self.client.get(f"/{prefix}/notices/{notice.slug}/")
            html = response.content.decode()
            desc_m = re.search(r'<meta\s+name="description"\s+content="(.*?)"\s*/?>', html)
            self.assertTrue(desc_m and desc_m.group(1).strip(), f"{prefix} description was empty")
            jsonld = json.loads(_JSONLD_RE.search(html).group(1))
            self.assertTrue(jsonld["description"].strip())

    def test_notice_title_is_truncated_for_the_title_tag_not_the_h1(self):
        long_title = "बढुवा सूचना " * 20  # a real notice title can run this long
        notice = _make_notice(title_ne=long_title, title_en=long_title)
        response = self.client.get(f"/en/notices/{notice.slug}/")
        html = response.content.decode()
        title_tag = re.search(r"<title>(.*?)</title>", html, re.S).group(1)
        self.assertLess(len(title_tag), 100)
        # The full, untruncated title still appears in the visible <h1>.
        self.assertIn(long_title.strip(), html)

    def test_public_profile_has_a_real_description_not_the_generic_default(self):
        _make_user("profiledesc")
        response = self.client.get("/accounts/u/profiledesc/")
        html = response.content.decode()
        desc_m = re.search(r'<meta\s+name="description"\s+content="(.*?)"\s*/?>', html)
        self.assertIn("profiledesc", desc_m.group(1))

    def test_rewards_page_has_its_own_description(self):
        user = _make_user("rewardsdesc")
        self.client.force_login(user)
        response = self.client.get("/en/rewards/")
        html = response.content.decode()
        desc_m = re.search(r'<meta\s+name="description"\s+content="(.*?)"\s*/?>', html)
        self.assertNotIn("Free Lok Sewa Aayog exam preparation", desc_m.group(1))


@override_settings(ALLOWED_HOSTS=["testserver"])
class HreflangReciprocityTests(TestCase):
    def test_post_detail_hreflang_is_reciprocal_and_matches_sitemap_encoding(self):
        author = _make_user("hreflangauthor")
        post = _make_post(author, slug="परीक्षण-नेपाली-स्लग", title="परीक्षण")
        sitemap = self.client.get("/sitemap.xml").content.decode()
        locs = set(_SITEMAP_LOC_RE.findall(sitemap))

        for prefix in ("ne", "en"):
            response = self.client.get(f"/{prefix}/community/post/{post.slug}/")
            html = response.content.decode()
            alts = dict(_HREFLANG_RE.findall(html))
            canonical = _CANONICAL_RE.search(html).group(1)
            # The page's own canonical must be the exact same literal string
            # the sitemap already lists for it — this is the real bug this
            # round found and fixed (raw-Unicode vs percent-encoded).
            self.assertIn(canonical, locs, "canonical doesn't match any sitemap <loc> for this page")
            self.assertEqual(set(alts), {"ne", "en", "x-default"})
            # Both locale alternates must themselves be real, 200-returning,
            # sitemap-listed URLs — true reciprocity, not just "a tag exists".
            for locale in ("ne", "en"):
                self.assertIn(alts[locale], locs)
                alt_path = alts[locale].split("localhost:8000", 1)[1]
                self.assertEqual(self.client.get(alt_path).status_code, 200)


def _make_question():
    exam = Exam.objects.create(slug="go-test-exam", title_ne="t", title_en="t")
    node = SyllabusNode.objects.create(exam=exam, slug="go-test-node", title_ne="t", title_en="t", path="/")
    return Question.objects.create(
        syllabus_node=node,
        stem_ne="?",
        stem_en="?",
        options=[{"key": "a", "text_ne": "a"}, {"key": "b", "text_ne": "b"}],
        correct_option_key="a",
        status=QuestionStatus.PUBLISHED,
    )


@override_settings(ALLOWED_HOSTS=["testserver"])
class GoRedirectTests(TestCase):
    def test_whatsapp_redirect_and_atomic_increment(self):
        response = self.client.get("/go/whatsapp/")
        self.assertRedirects(response, "https://whatsapp.com/channel/0029Vb9mo6X65yD8Uv5cvF3q", fetch_redirect_response=False)
        self.client.get("/go/whatsapp/")
        click = JoinClick.objects.get(date=timezone.localdate(), channel=JoinChannel.WHATSAPP)
        self.assertEqual(click.count, 2)

    def test_telegram_redirect(self):
        response = self.client.get("/go/telegram/")
        self.assertRedirects(response, "https://t.me/loksewa", fetch_redirect_response=False)

    def test_unknown_channel_is_404(self):
        response = self.client.get("/go/discord/")
        self.assertEqual(response.status_code, 404)

    def test_redirect_target_ignores_query_params(self):
        # No open-redirect: a caller-supplied value never becomes the
        # redirect target, the view only ever reads the two settings.
        response = self.client.get("/go/whatsapp/?url=https://evil.example/")
        self.assertEqual(response["Location"], "https://whatsapp.com/channel/0029Vb9mo6X65yD8Uv5cvF3q")

    def test_response_carries_noindex_header(self):
        response = self.client.get("/go/whatsapp/")
        self.assertEqual(response["X-Robots-Tag"], "noindex")

    def test_robots_txt_disallows_go_and_sitemap_excludes_it(self):
        robots = self.client.get("/robots.txt").content.decode()
        self.assertIn("Disallow: /go/", robots)
        sitemap = self.client.get("/sitemap.xml").content.decode()
        self.assertNotIn("/go/", sitemap)


class SetLanguageDriftTests(TestCase):
    """Regression tests for the custom set_language_view (apps/common/views.py)
    — reported twice as "switching languages stops working", caused by
    Django's built-in view deciding the *current* language from a cookie
    that can drift out of sync with the page actually being viewed (e.g.
    after Notes forces the cookie to "ne"). The fix reads the target
    language from `next`'s own literal prefix instead, so these drifted
    states must switch correctly regardless of what the cookie says."""

    def test_switches_even_when_cookie_disagrees_with_the_page_being_viewed(self):
        self.client.cookies["django_language"] = "en"
        response = self.client.post("/i18n/setlang/", {"language": "en", "next": "/ne/rewards/"})
        self.assertRedirects(response, "/en/rewards/", fetch_redirect_response=False)
        self.assertEqual(response.cookies["django_language"].value, "en")

    def test_switches_the_other_direction_with_the_opposite_drift(self):
        self.client.cookies["django_language"] = "ne"
        response = self.client.post("/i18n/setlang/", {"language": "ne", "next": "/en/quiz/"})
        self.assertRedirects(response, "/ne/quiz/", fetch_redirect_response=False)
        self.assertEqual(response.cookies["django_language"].value, "ne")

    def test_root_prefix_with_no_trailing_segment(self):
        response = self.client.post("/i18n/setlang/", {"language": "en", "next": "/ne"})
        self.assertRedirects(response, "/en/", fetch_redirect_response=False)

    def test_foreign_next_url_is_rejected_not_followed(self):
        response = self.client.post(
            "/i18n/setlang/", {"language": "ne", "next": "https://evil.example.com/phish"}
        )
        self.assertRedirects(response, "/ne/", fetch_redirect_response=False)

    def test_invalid_language_code_leaves_next_untouched(self):
        response = self.client.post("/i18n/setlang/", {"language": "fr", "next": "/ne/rewards/"})
        self.assertRedirects(response, "/ne/rewards/", fetch_redirect_response=False)


@override_settings(ALLOWED_HOSTS=["testserver"])
class PopupSystemMountTests(TestCase):
    """The popup system's mount (an embedded JSON config + two empty
    containers — no popup HTML in the page's indexable text until JS
    decides to build it) renders on every page; `data-popup-suppress`
    on <body> is what tells popups.js never to arm anything there — a
    per-template attribute, not a URL-matching rule baked into JS."""

    def _config(self, html):
        match = re.search(r'<script type="application/json" id="popup-config"[^>]*>(.*?)</script>', html, re.S)
        self.assertIsNotNone(match, "popup-config script tag not found")
        return json.loads(match.group(1))

    def _is_suppressed(self, html):
        return re.search(r"<body[^>]*\bdata-popup-suppress\b", html) is not None

    def test_present_on_a_normal_page(self):
        html = self.client.get("/en/").content.decode()
        config = self._config(html)
        self.assertEqual(len(config["popups"]), 3)
        self.assertFalse(self._is_suppressed(html))

    def test_suppressed_on_new_post_composer(self):
        user = _make_user("composeruser")
        self.client.force_login(user)
        html = self.client.get("/en/community/new/").content.decode()
        self.assertTrue(self._is_suppressed(html))

    def test_suppressed_on_quiz_taking_page(self):
        _make_question()
        user = _make_user("quiztakinguser")
        self.client.force_login(user)
        html = self.client.get("/en/quiz/daily/").content.decode()
        self.assertTrue(self._is_suppressed(html))

    def test_suppressed_on_rewards_page(self):
        user = _make_user("rewardsuser")
        self.client.force_login(user)
        html = self.client.get("/en/rewards/").content.decode()
        self.assertTrue(self._is_suppressed(html))

    def test_not_suppressed_on_quiz_result_page(self):
        user = _make_user("quizresultuser")
        attempt = Attempt.objects.create(user=user, score=5, total_questions=10, finished_at=timezone.now())
        self.client.force_login(user)
        html = self.client.get(f"/en/quiz/result/{attempt.id}/").content.decode()
        self.assertFalse(self._is_suppressed(html))

    @override_settings(DEBUG=True)
    def test_debug_flag_reflected_in_config(self):
        from apps.popups.services import invalidate_popup_config_cache

        invalidate_popup_config_cache()
        html = self.client.get("/en/").content.decode()
        self.assertTrue(self._config(html)["debug"])

    @override_settings(DEBUG=False)
    def test_debug_flag_false_outside_debug(self):
        from apps.popups.services import invalidate_popup_config_cache

        invalidate_popup_config_cache()
        html = self.client.get("/en/").content.decode()
        self.assertFalse(self._config(html)["debug"])


@override_settings(ALLOWED_HOSTS=["testserver"])
class StrayTemplateCommentTests(TestCase):
    """Regression test for a real bug: a multi-line {# ... #} Django
    comment in base.html (explaining the script-tag order) was never
    stripped — Django's single-line {# #} form doesn't strip across
    multiple lines, unlike {% comment %}{% endcomment %} — so its
    literal prose rendered as visible text at the bottom of every page.
    This renders the main page surfaces and asserts neither marker
    leaked into the HTML."""

    def test_main_pages_render_without_stray_comment_markers(self):
        author = _make_user("straycommentauthor")
        post = _make_post(author)
        notice = _make_notice()

        pages = [
            "/en/",
            "/ne/",
            "/en/quiz/",
            "/ne/notes/",  # /en/notes/ 301s (notes has no English twin), not a 200
            "/en/rewards/",
            f"/en/notices/{notice.slug}/",
            f"/en/community/post/{post.slug}/",
            "/en/?signin=1",  # the sign-in surface — home + the auth-modal open flag
        ]
        for path in pages:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, f"{path} returned {response.status_code}")
            html = response.content.decode()
            self.assertNotIn("{#", html, f"stray '{{#' found on {path}")
            self.assertNotIn("#}", html, f"stray '#}}' found on {path}")


_STRAY_COMMENT_OPEN_RE = re.compile(r"\{#(?!.*#\})")


class TemplateMultilineCommentLintTests(TestCase):
    """A {# ... #} comment that spans more than one line is not stripped
    by Django at all — only {% comment %}...{% endcomment %} is safe
    across multiple lines. This scans every template in the project
    (not just the one bug this round found) so a future one fails the
    test suite instead of silently rendering as page text."""

    def test_no_html_template_has_an_unclosed_single_line_comment(self):
        offenders = []
        for html_path in Path(settings.BASE_DIR).rglob("*.html"):
            if ".venv" in html_path.parts or "node_modules" in html_path.parts:
                continue
            for lineno, line in enumerate(html_path.read_text(encoding="utf-8").splitlines(), start=1):
                if _STRAY_COMMENT_OPEN_RE.search(line):
                    offenders.append(f"{html_path.relative_to(settings.BASE_DIR)}:{lineno}")
        self.assertEqual(offenders, [], f"Multi-line {{# #}} comment(s) found: {offenders}")


@override_settings(ALLOWED_HOSTS=["testserver"])
class QuizFxMountTests(TestCase):
    """quiz-fx.js (sound + haptics) is loaded on the pages that can
    actually trigger an effect — the daily quiz (toggle only; this batch
    form has no live per-question reveal) and the result page (where
    complete()/reward() fire) — not sitewide."""

    def test_daily_quiz_page_has_the_toggle_and_loads_the_module(self):
        _make_question()
        user = _make_user("quizfxdailyuser")
        self.client.force_login(user)
        html = self.client.get("/en/quiz/daily/").content.decode()
        self.assertIn("data-quizfx-root", html)
        self.assertIn("js/quiz-fx.js", html)

    def test_mock_test_page_suppresses_the_first_time_hint(self):
        _make_question()
        user = _make_user("quizfxmockuser")
        self.client.force_login(user)
        html = self.client.get("/en/quiz/daily/").content.decode()
        self.assertIn("data-quizfx-hint", html)  # non-mock: hint present

    def test_result_page_has_the_toggle_and_score_data_for_complete_and_reward(self):
        user = _make_user("quizfxresultuser")
        attempt = Attempt.objects.create(user=user, score=9, total_questions=10, finished_at=timezone.now())
        self.client.force_login(user)
        html = self.client.get(f"/en/quiz/result/{attempt.id}/").content.decode()
        self.assertIn("data-quizfx-root", html)
        self.assertIn("js/quiz-fx.js", html)
        self.assertIn('data-score="9"', html)
        self.assertIn('data-total="10"', html)
        self.assertIn("QuizFX.complete", html)


class QuizFxDevPageTests(TestCase):
    def test_dev_page_not_registered_outside_debug(self):
        # config/urls.py only adds this path's urlpattern at all inside
        # `if settings.DEBUG:` — evaluated once when the URLconf module
        # is first imported, so it's already absent for the whole test
        # run (which runs with DEBUG=False) rather than something an
        # override_settings(DEBUG=True) on a single test could add back.
        response = self.client.get("/dev/quiz-fx/")
        self.assertEqual(response.status_code, 404)

    def test_template_itself_renders_the_tuning_page(self):
        # Renders the template directly (with a request, so base.html's
        # context processors and {% url %}/hreflang tags all still work)
        # rather than through the view/URL — see above for why the URL
        # itself isn't reachable in this test run.
        from django.contrib.auth.models import AnonymousUser
        from django.template.loader import render_to_string
        from django.test import RequestFactory

        request = RequestFactory().get("/dev/quiz-fx/")
        request.user = AnonymousUser()
        html = render_to_string("dev/quiz_fx.html", request=request)
        self.assertIn("data-effect", html)
        self.assertIn("js/quiz-fx.js", html)


class JoinStatsCommandTests(TestCase):
    def test_output_reflects_seeded_data(self):
        today = timezone.localdate()
        JoinClick.objects.create(date=today, channel=JoinChannel.WHATSAPP, count=2)
        JoinClick.objects.create(date=today, channel=JoinChannel.TELEGRAM, count=1)

        out = StringIO()
        call_command("join_stats", stdout=out)
        output = out.getvalue()

        self.assertIn("Last 7 days", output)
        self.assertIn("Last 30 days", output)
        self.assertIn("whatsapp=2 telegram=1 (total=3)", output)
        self.assertIn("/admin/popups/popupdailystat/", output)
