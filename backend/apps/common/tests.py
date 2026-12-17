import json
import re
import uuid

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.community.models import Contribution, ContentStatus, Post
from apps.notices.models import Notice, NoticeStatus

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
