import json
import re
import sys

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import translation

from apps.community.models import ContentStatus, Post
from apps.gamification.models import Reward
from apps.notices.models import Notice, NoticeStatus
from apps.quiz.models import MockTest

LOCALES = ("ne", "en")

_TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)
_META_DESC_RE = re.compile(r'<meta\s+name="description"\s+content="(.*?)"\s*/?>', re.S)
_META_ROBOTS_RE = re.compile(r'<meta\s+name="robots"\s+content="(.*?)"\s*/?>', re.S)
_CANONICAL_RE = re.compile(r'<link\s+rel="canonical"\s+href="(.*?)"\s*/?>', re.S)
_HREFLANG_RE = re.compile(r'<link\s+rel="alternate"\s+hreflang="(.*?)"\s+href="(.*?)"\s*/?>', re.S)
_OG_RE = re.compile(r'<meta\s+property="(og:[a-z_:]+)"\s+content="(.*?)"\s*/?>', re.S)
_TWITTER_RE = re.compile(r'<meta\s+name="(twitter:[a-z_:]+)"\s+content="(.*?)"\s*/?>', re.S)
_H1_RE = re.compile(r"<h1[\s>]", re.S)
_JSONLD_RE = re.compile(r'<script\s+type="application/ld\+json">(.*?)</script>', re.S)
_SITEMAP_LOC_RE = re.compile(r"<loc>(.*?)</loc>")
_ROBOTS_DISALLOW_RE = re.compile(r"^Disallow:\s*(\S+)\s*$", re.M)


def _unescape(value: str) -> str:
    return value.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">")


def _disallow_pattern_to_regex(pattern: str) -> re.Pattern:
    # robots.txt wildcards: "*" matches anything, "$" (unused here) means
    # end-of-string. Only "*" shows up in this project's own robots.txt.
    escaped = re.escape(pattern).replace(r"\*", ".*")
    return re.compile("^" + escaped)


class Command(BaseCommand):
    help = (
        "Crawls a sample of real pages (one per content type, both locales) as an "
        "anonymous visitor — and, with --as-user, also as a logged-in user — and "
        "reports per-page SEO facts: status, title/description length, canonical, "
        "meta robots, hreflang set, OG/Twitter tags, H1 count, JSON-LD validity, "
        "sitemap membership, and robots.txt coverage. Exits non-zero (a real CI "
        "gate) on structural violations — a sitemap entry that 404s, isn't "
        "indexable, or is noindexed; a noindex page still listed in the sitemap; "
        "broken JSON-LD; a wrong H1 count; non-reciprocal hreflang. Raw title/"
        "description character counts are reported, not gated — see SEO.md for "
        "why pre-existing copy isn't rewritten to fit a retroactive budget."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--as-user", dest="as_user", default=None, help="Also crawl the login-gated routes as this username."
        )

    def handle(self, *args, **options):
        with override_settings(ALLOWED_HOSTS=list(settings.ALLOWED_HOSTS) + ["testserver"]):
            violations = self._run(options["as_user"])
        if violations:
            self.stdout.write("")
            self.stdout.write(self.style.ERROR(f"{len(violations)} violation(s):"))
            for v in violations:
                self.stdout.write(self.style.ERROR(f"  - {v}"))
            sys.exit(1)
        self.stdout.write(self.style.SUCCESS("\nNo gate violations."))

    def _run(self, as_user):
        client = Client()
        violations = []

        sitemap_locs = self._fetch_sitemap_locs(client)
        robots_rules = self._fetch_robots_rules(client)

        routes = self._build_routes()
        rows = []
        for label, name, kwargs in routes:
            group = {}
            for locale in LOCALES:
                with translation.override(locale):
                    path = reverse(name, kwargs=kwargs)
                group[locale] = path
            rows.append((label, group))

        self.stdout.write(self._header())
        for label, group in rows:
            fetched = {locale: client.get(path) for locale, path in group.items()}
            for locale, response in fetched.items():
                path = group[locale]
                row = self._inspect(label, locale, path, response, sitemap_locs, robots_rules)
                self.stdout.write(self._format_row(row))
                violations += row["violations"]
            # Reciprocity: each locale's hreflang set must point back at the
            # other locale's own real path for this same logical page. Skip
            # routes that aren't under i18n_patterns at all (same path for
            # both locales, e.g. accounts:public_profile) — `hreflang_links`
            # itself deliberately emits nothing there (see its own
            # docstring), so there's no alternate tag to check reciprocity
            # on in the first place.
            if group["ne"] == group["en"]:
                continue
            for locale, response in fetched.items():
                if response.status_code != 200:
                    continue
                html = response.content.decode(errors="replace")
                alts = dict(_HREFLANG_RE.findall(html))
                for other_locale, other_path in group.items():
                    want = settings.SITE_URL + other_path
                    got = _unescape(alts.get(other_locale, ""))
                    if got != want:
                        violations.append(
                            f"{label} [{locale}]: hreflang '{other_locale}' -> {got!r}, expected {want!r}"
                        )

        if as_user:
            User = get_user_model()
            try:
                user = User.objects.get(username=as_user)
            except User.DoesNotExist:
                violations.append(f"--as-user {as_user!r}: no such user")
            else:
                client.force_login(user)
                self.stdout.write(f"\n-- as {as_user} --")
                for label, name, kwargs in self._build_login_routes():
                    for locale in LOCALES:
                        with translation.override(locale):
                            path = reverse(name, kwargs=kwargs)
                        response = client.get(path)
                        row = self._inspect(label, locale, path, response, sitemap_locs, robots_rules)
                        self.stdout.write(self._format_row(row))
                        violations += row["violations"]

        return violations

    # -- sample routes ----------------------------------------------------

    def _build_routes(self):
        routes = [
            ("home", "home", None),
            ("quiz:index", "quiz:index", None),
            ("quiz:mock_list", "quiz:mock_list", None),
            ("notes", "notes", None),
            ("community:leaderboard", "community:leaderboard", None),
            ("community:search", "community:search", None),
            ("gamification:rewards", "gamification:rewards", None),
        ]
        post = Post.objects.filter(status=ContentStatus.VISIBLE).order_by("-created_at").first()
        if post:
            routes.append(("community:post_detail (sample)", "community:post_detail", {"slug": post.slug}))
        notice = Notice.objects.filter(status=NoticeStatus.PUBLISHED).order_by("-published_at").first()
        if notice:
            routes.append(("notices:detail (sample)", "notices:detail", {"slug": notice.slug}))
        profile_owner = (
            Post.objects.filter(status=ContentStatus.VISIBLE, author__username__isnull=False)
            .exclude(author__username="")
            .values_list("author__username", flat=True)
            .first()
        )
        if profile_owner:
            routes.append(("accounts:public_profile (sample)", "accounts:public_profile", {"username": profile_owner}))
        return routes

    def _build_login_routes(self):
        routes = [
            ("accounts:profile", "accounts:profile", None),
            ("community:favorites", "community:favorites", None),
            ("community:new_post", "community:new_post", None),
            ("quiz:daily", "quiz:daily", None),
        ]
        mock_test = MockTest.objects.first()
        if mock_test:
            routes.append(("quiz:mock_detail (sample)", "quiz:mock_detail", {"mock_test_id": mock_test.id}))
        reward = Reward.objects.first()
        if reward:
            # POST-only action — expect 405 for a plain GET, not content to
            # inspect; included so it's visible in the crawl table at all.
            routes.append(("gamification:redeem (sample, POST-only)", "gamification:redeem", {"reward_id": reward.id}))
        return routes

    # -- fetch helpers ------------------------------------------------------

    def _fetch_sitemap_locs(self, client):
        response = client.get("/sitemap.xml")
        if response.status_code != 200:
            return set()
        return set(_SITEMAP_LOC_RE.findall(response.content.decode(errors="replace")))

    def _fetch_robots_rules(self, client):
        response = client.get("/robots.txt")
        if response.status_code != 200:
            return []
        return [_disallow_pattern_to_regex(p) for p in _ROBOTS_DISALLOW_RE.findall(response.content.decode())]

    # -- per-page inspection --------------------------------------------

    def _inspect(self, label, locale, path, response, sitemap_locs, robots_rules):
        loc = settings.SITE_URL + path
        in_sitemap = loc in sitemap_locs
        blocked = any(rule.match(path) for rule in robots_rules)
        violations = []

        row = {
            "label": label,
            "locale": locale,
            "path": path,
            "status": response.status_code,
            "redirect": response.get("Location", ""),
            "in_sitemap": in_sitemap,
            "blocked": blocked,
            "violations": violations,
        }

        if response.status_code in (301, 302, 303, 307, 308):
            if in_sitemap:
                violations.append(f"{label} [{locale}]: redirects ({response.status_code}) but is listed in sitemap")
            row.update(title_len=None, desc_len=None, robots=None, canonical=None, h1=None, jsonld="", og_ok=None)
            return row

        if response.status_code != 200:
            if in_sitemap:
                violations.append(f"{label} [{locale}]: status {response.status_code} but is listed in sitemap")
            row.update(title_len=None, desc_len=None, robots=None, canonical=None, h1=None, jsonld="", og_ok=None)
            return row

        html = response.content.decode(errors="replace")
        title_m = _TITLE_RE.search(html)
        desc_m = _META_DESC_RE.search(html)
        robots_m = _META_ROBOTS_RE.search(html)
        canonical_m = _CANONICAL_RE.search(html)
        h1_count = len(_H1_RE.findall(html))
        robots_value = _unescape(robots_m.group(1)) if robots_m else "index, follow"
        is_indexable = "noindex" not in robots_value

        og = dict(_OG_RE.findall(html))
        twitter = dict(_TWITTER_RE.findall(html))
        og_image_present = bool(og.get("og:image")) and bool(twitter.get("twitter:image"))

        jsonld_types = []
        for block in _JSONLD_RE.findall(html):
            try:
                data = json.loads(block)
            except json.JSONDecodeError as exc:
                violations.append(f"{label} [{locale}]: invalid JSON-LD ({exc})")
                continue
            jsonld_types.append(data.get("@type", "?"))

        if in_sitemap and not is_indexable:
            violations.append(f"{label} [{locale}]: noindex but listed in sitemap")
        if in_sitemap and blocked:
            violations.append(f"{label} [{locale}]: robots.txt-disallowed but listed in sitemap")
        if h1_count != 1:
            violations.append(f"{label} [{locale}]: {h1_count} <h1> tags (expected exactly 1)")
        if not canonical_m or not canonical_m.group(1).startswith(settings.SITE_URL):
            violations.append(f"{label} [{locale}]: canonical missing or not absolute")
        if "?" in (canonical_m.group(1) if canonical_m else ""):
            violations.append(f"{label} [{locale}]: canonical includes a query string")

        row.update(
            title_len=len(_unescape(title_m.group(1))) if title_m else 0,
            desc_len=len(_unescape(desc_m.group(1))) if desc_m else 0,
            robots=robots_value,
            canonical=canonical_m.group(1) if canonical_m else "",
            h1=h1_count,
            jsonld=",".join(jsonld_types) or "-",
            og_ok=og_image_present,
        )
        return row

    # -- output ------------------------------------------------------------

    def _header(self):
        cols = ["label", "loc", "status", "title", "desc", "robots", "h1", "jsonld", "sitemap", "robots.txt"]
        return " | ".join(c.ljust(14) for c in cols)

    def _format_row(self, row):
        def fmt(v, width):
            return str(v if v is not None else "-").ljust(width)[:width]

        return " | ".join(
            [
                fmt(row["label"], 14),
                fmt(row["locale"], 14),
                fmt(row["status"], 14),
                fmt(row.get("title_len"), 14),
                fmt(row.get("desc_len"), 14),
                fmt(row.get("robots"), 14),
                fmt(row.get("h1"), 14),
                fmt(row.get("jsonld"), 14),
                fmt("yes" if row["in_sitemap"] else "no", 14),
                fmt("blocked" if row["blocked"] else "-", 14),
            ]
        )
