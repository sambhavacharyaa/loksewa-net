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
from apps.common.models import CommunityPromptEvent, CommunityPromptStat, JoinChannel, JoinClick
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
    def test_notes_is_noindex(self):
        response = self.client.get("/en/notes/")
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


@override_settings(ALLOWED_HOSTS=["testserver"])
class CommunityPromptMountTests(TestCase):
    """The mount (the inert <template>, per the no-indexable-text
    requirement) must render by default and disappear on the pages the
    brief excludes, via each template's own `{% block community_prompt
    %}{% endblock %}` override — not a URL-matching rule in JS."""

    def _has_mount(self, html):
        return 'id="community-prompt-template"' in html

    def test_present_on_a_normal_page(self):
        html = self.client.get("/en/").content.decode()
        self.assertTrue(self._has_mount(html))

    def test_absent_on_magic_link_request_page(self):
        response = self.client.post("/accounts/magic-link/request/", {"email": "someone@example.com"})
        self.assertFalse(self._has_mount(response.content.decode()))

    def test_absent_on_sign_in_error_page(self):
        response = self.client.get("/accounts/magic-link/verify/")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self._has_mount(response.content.decode()))

    def test_absent_on_new_post_composer(self):
        user = _make_user("composeruser")
        self.client.force_login(user)
        html = self.client.get("/en/community/new/").content.decode()
        self.assertFalse(self._has_mount(html))

    def test_absent_on_quiz_result_page(self):
        user = _make_user("quizresultuser")
        attempt = Attempt.objects.create(user=user, score=5, total_questions=10, finished_at=timezone.now())
        self.client.force_login(user)
        html = self.client.get(f"/en/quiz/result/{attempt.id}/").content.decode()
        self.assertFalse(self._has_mount(html))

    def test_absent_on_quiz_taking_page(self):
        _make_question()
        user = _make_user("quiztakinguser")
        self.client.force_login(user)
        html = self.client.get("/en/quiz/daily/").content.decode()
        self.assertFalse(self._has_mount(html))

    @override_settings(COMMUNITY_PROMPT_ENABLED=False)
    def test_disabled_setting_removes_the_mount_everywhere(self):
        html = self.client.get("/en/").content.decode()
        self.assertFalse(self._has_mount(html))


class CommunityPromptI18nKeysTests(TestCase):
    def test_en_and_ne_have_the_same_prompt_keys(self):
        with open("messages/en.json", encoding="utf-8") as f:
            en = json.load(f)
        with open("messages/ne.json", encoding="utf-8") as f:
            ne = json.load(f)
        self.assertEqual(set(en["community"]["prompt"].keys()), set(ne["community"]["prompt"].keys()))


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
            "/en/notes/",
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
class CommunityEventEndpointTests(TestCase):
    """/community/event/ is the overlay's funnel beacon — whitelist,
    atomic increments, rate limiting and real CSRF enforcement (unlike
    /push/'s subscribe endpoint, this one is never exempt, since every
    page that could call it already has the csrftoken cookie set)."""

    def setUp(self):
        cache.clear()

    def _csrf_client(self):
        client = Client(enforce_csrf_checks=True)
        client.get("/en/")  # any page sets the csrftoken cookie
        return client

    def _post(self, client, payload):
        token = client.cookies["csrftoken"].value
        return client.post(
            "/community/event/",
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )

    def test_whitelisted_event_increments_atomically(self):
        client = self._csrf_client()
        self.assertEqual(self._post(client, {"event": "shown"}).status_code, 200)
        self.assertEqual(self._post(client, {"event": "shown"}).status_code, 200)
        stat = CommunityPromptStat.objects.get(date=timezone.localdate(), event=CommunityPromptEvent.SHOWN)
        self.assertEqual(stat.count, 2)

    def test_unknown_event_is_rejected(self):
        client = self._csrf_client()
        response = self._post(client, {"event": "not-a-real-event"})
        self.assertEqual(response.status_code, 400)

    def test_missing_csrf_token_is_rejected(self):
        client = Client(enforce_csrf_checks=True)
        client.get("/en/")
        response = client.post(
            "/community/event/", data=json.dumps({"event": "shown"}), content_type="application/json"
        )
        self.assertEqual(response.status_code, 403)

    def test_get_is_not_allowed(self):
        response = self.client.get("/community/event/")
        self.assertEqual(response.status_code, 405)

    def test_rate_limited_after_the_per_minute_cap(self):
        client = self._csrf_client()
        for _ in range(30):
            self.assertEqual(self._post(client, {"event": "shown"}).status_code, 200)
        self.assertEqual(self._post(client, {"event": "shown"}).status_code, 429)

    def test_response_carries_noindex_header(self):
        client = self._csrf_client()
        self.assertEqual(self._post(client, {"event": "shown"})["X-Robots-Tag"], "noindex")

    def test_robots_txt_disallows_it_and_sitemap_excludes_it(self):
        robots = self.client.get("/robots.txt").content.decode()
        self.assertIn("Disallow: /community/event/", robots)
        sitemap = self.client.get("/sitemap.xml").content.decode()
        self.assertNotIn("/community/event/", sitemap)


class CommunityPromptDebugHelperTests(TestCase):
    """?community_prompt=1/reset must do nothing outside DEBUG — enforced
    server-side (the template simply never renders the capability),
    not by a client-side check a visitor could just skip past."""

    @override_settings(DEBUG=True, ALLOWED_HOSTS=["testserver"])
    def test_debug_helpers_attribute_present_when_debug(self):
        html = self.client.get("/en/").content.decode()
        self.assertIn('data-debug-helpers="true"', html)

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
    def test_debug_helpers_attribute_absent_when_not_debug(self):
        html = self.client.get("/en/").content.decode()
        self.assertNotIn("data-debug-helpers", html)


class JoinStatsCommandTests(TestCase):
    def test_output_reflects_seeded_data(self):
        today = timezone.localdate()
        CommunityPromptStat.objects.create(date=today, event=CommunityPromptEvent.SESSION, count=10)
        CommunityPromptStat.objects.create(date=today, event=CommunityPromptEvent.SHOWN, count=4)
        CommunityPromptStat.objects.create(date=today, event=CommunityPromptEvent.DISMISSED, count=2)
        CommunityPromptStat.objects.create(date=today, event=CommunityPromptEvent.SHOWN_A, count=3)
        CommunityPromptStat.objects.create(date=today, event=CommunityPromptEvent.SHOWN_B, count=1)
        JoinClick.objects.create(date=today, channel=JoinChannel.WHATSAPP, count=2)

        out = StringIO()
        call_command("join_stats", stdout=out)
        output = out.getvalue()

        self.assertIn("Sessions: 10", output)
        self.assertIn("Shown: 4 (REACH 40.0%)", output)
        self.assertIn("Dismissed: 2", output)
        self.assertIn("whatsapp=2 telegram=0 (total=2)", output)
        self.assertIn("Click-through: 50.0% (2/4)", output)
        self.assertIn("A=3 B=1 C=0 D=0 E=0", output)
