# loksewa.net — SEO: current state

> Documents what's actually implemented in `backend/` today, verified against the code, not a
> performance report. Rankings/traffic numbers aren't something this document can see — pull
> those from Search Console / Analytics and drop them in the "Performance" section below when you
> have them.

## Summary

The site (Django monolith, server-rendered, bilingual `/ne/` + `/en/`) has a full, working SEO
layer: per-page titles/descriptions, Open Graph + Twitter cards, JSON-LD structured data on real
content, a generated sitemap with per-locale hreflang alternates, a crawl-budget-aware
`robots.txt`, a thin-content guard so empty pages don't compete for index space, and an
`Organization` schema site-wide. This was a dedicated pass (see `PLAN.md`, round 31), followed by a
second audit-and-fix pass once the gamification/rewards app and several new routes landed (round
39) — a `manage.py seo_audit` management command now exists specifically to re-run this kind of
check as new pages get added, rather than relying on a one-off manual review each time.

## What's in place

### Per-page metadata
- Every template overrides `{% block title %}` / `{% block meta_description %}` in `base.html`
  with content-specific copy (post title, notice title, exam name) — not one generic site-wide
  title repeated everywhere.
- `og:title`, `og:description`, `og:type`, `og:url`, `og:image`, `og:locale`, plus
  `twitter:card summary_large_image` and matching `twitter:*` tags — so a link shared on
  WhatsApp/Telegram/X renders with a real title, description, and image instead of a bare URL.
- `<link rel="canonical">` on every page, driven by `canonical_url` in context — prevents
  duplicate-content splitting between `/ne/` and `/en/` copies of the same logical page.

### Structured data (JSON-LD)
- Site-wide `WebSite` schema in `base.html` with a `SearchAction` pointing at the real search
  endpoint (`community:search`) — the hook Google uses for sitelinks search box.
- Site-wide `Organization` schema, also in `base.html`, **outside** the overridable
  `structured_data` block so it survives on pages (post/notice detail) that replace that block
  with their own schema — `name`, `url`, `logo` (the real site wordmark), and `sameAs` pointing at
  the real WhatsApp/Telegram links already in the footer.
- Community posts (`apps/community/views.py`) emit `DiscussionForumPosting` schema built from the
  real post (author, title, body, dates) — not placeholder data.
- Notices (`apps/notices/views.py`) emit `Article` schema the same way.
- Both go through a shared `safe_json_ld()` helper so there's one place that guarantees valid,
  escaped JSON — not an f-string format into a `<script>` tag.
- **Deliberately not added:** `BreadcrumbList` (the UI has no visible breadcrumb trail anywhere,
  just single "← back" links — structured data has to match what a user actually sees, so adding
  it would be markup describing a UI that doesn't exist) and a `LearningResource`/`Article` type
  for notes or mock tests (`/notes/` has no real content at all yet — see Known gaps — and a mock
  test's "detail" page is actually a login-gated action that immediately starts a private attempt,
  not a public content page; neither has real data to back a schema honestly).

### Internationalization
- `{% hreflang_links %}` templatetag emits `ne`/`en` alternate links (plus `x-default`) on every
  page under `i18n_patterns`, so Google treats the two locales as declared translations of each
  other rather than duplicate content. Pages outside `i18n_patterns` (`accounts:profile`,
  `accounts:public_profile` — same URL regardless of locale) correctly emit none at all, per the
  tag's own docstring.
- `sitemap.xml` lists every page in **both** locales, each carrying a reciprocal
  `<xhtml:link rel="alternate" hreflang="...">` to its sibling and to `x-default` — the sitemap's
  own equivalent of the per-page tag, added this round (it previously had none).
- **Fixed a real inconsistency this round:** `reverse()` (used to build sitemap URLs) always
  percent-encodes non-ASCII characters, per the sitemap protocol's own stated RFC-3986
  requirement — but `canonical_url` and `hreflang_links` both built their URLs from `request.path`,
  which Django hands back **decoded** (raw Unicode). For any page with a Devanagari slug (every
  notice, most posts), that meant the sitemap declared one literal URL for a page while that page's
  own `<link rel="canonical">`/hreflang tags declared a different literal string for itself —
  caught by `seo_audit` cross-checking a live page's hreflang against the sitemap's own `<loc>`
  entries. Both now `urllib.parse.quote(path, safe="/")` the same way, so there's one single
  representation of a non-ASCII URL everywhere on the site.

### Sitemap
- Hand-rolled at `/sitemap.xml` (`apps/common/views.py:sitemap_xml`) rather than
  `django.contrib.sitemaps`, deliberately — this project already has `SITE_URL` as the single
  source of truth for absolute URLs (also used for magic-link emails), so pulling in the Sites
  framework would just create a second place to keep that value in sync. Still a single file, not
  a sitemap index — nowhere near the 50,000-URL/50MB split threshold at this content volume
  (currently single digits to dozens of real URLs); revisit if that changes.
- Includes: home (static) — plus quiz index, mock-test list, and the leaderboard **only when they
  have real content** (see the thin-content guard below) — **every published notice** and **every
  visible community post**, each with a real `lastmod` from the row's `updated_at`.
- `notes` is never listed: unlike the other three, it isn't a page that's *currently* empty — it's
  a permanent "coming soon" placeholder with no model behind it at all.

### robots.txt
- Served at `/robots.txt` (`apps/common/views.py:robots_txt`), points at the real sitemap via
  `settings.SITE_URL`.
- Disallows `/admin/`, `/push/`, `/go/`, `/community/event/` (the click-tracking redirect and the
  community overlay's stat beacon — see below), the specific private/auth paths under `/accounts/`
  (sign-in, Google callback, magic-link,
  sign-out, your-own-profile), and — per locale — the action/auth-gated paths with no content for a
  bot to see anyway: new-post, favorites, edit/delete post-or-comment, vote/comment/favorite/report
  endpoints, quiz-taking/result/attempt pages, and the whole `rewards/` tree (list page and the
  redeem action both).
- Explicitly **not** the mechanism keeping any of those out of the index by itself — see the
  per-page `<meta name="robots">` below, which is what actually governs indexing once a page is
  reached.
- **Fixed this round** (previously flagged here as a known issue): `/accounts/` is no longer a
  blanket disallow. That used to also block `/accounts/u/<username>/` — the public profile page,
  which carries its own `noindex, follow` — meaning Google couldn't crawl it far enough to ever
  read that tag, risking a bare, snippet-less URL in results instead of clean suppression. Listing
  the real private paths individually leaves `/accounts/u/` crawlable, as `noindex, follow` always
  assumed it would be.
- **Also fixed:** two real content-mutating endpoints added since the last pass — post/comment
  edit and delete — had no robots.txt entry at all, unlike every sibling action endpoint
  (vote/favorite/comment). Added `community/post/*/edit/`, `community/post/*/delete/`,
  `community/comment/*/edit/`, `community/comment/*/delete/`.

### `/go/<channel>/` and `/community/event/` — non-indexable action/beacon endpoints
- `/go/<channel>/` is a 302 to the configured group URL that increments a same-day click counter
  first — reused by the community overlay (below) and the footer/sidebar social icons, which used
  to hardcode the raw `whatsapp.com`/`t.me` links directly. `whatsapp`/`telegram` are the only two
  valid values; anything else (and anything in the query string) is ignored — a 404, not an
  open-redirect.
- `/community/event/` (added this round) is a `POST`-only JSON beacon for the overlay's own funnel
  stats (sessions seen → shown → dismissed/joined) — an unknown `event` value is rejected (400), and
  it carries real CSRF protection, not an exemption, since it only ever runs from a page that
  already has the `csrftoken` cookie set.
- Both: `noindex` via a response header (`X-Robots-Tag: noindex`) *and* `robots.txt` —
  belt-and-braces for URLs that are a redirect/beacon, not a page, with nothing to show a crawler.
  Neither is in the sitemap — same reasoning as `/push/`.

### The community join overlay — page-experience rules it has to follow
Rebuilt this round from a corner card into a true modal `<dialog>` (`showModal()`, dimmed
`::backdrop`), and from a single flat trigger into five independent signals — so the "never
intrusive, never on first paint" bar had to be re-earned, not just carried over:
- **The search-entry rule**: if this is the first page view of the session *and*
  `document.referrer` is a search engine (Google/Bing/DuckDuckGo/Yahoo/Yandex/Baidu/Ecosia), the
  two "first page" triggers (engaged-scroll, returning-visitor) are suppressed on that page —  a
  visitor who just clicked a search result reads the actual page they searched for first. Only a
  later page in the same session, a post-quiz moment, or desktop exit-intent can still show it that
  day.
- **No trigger fires in the first 5 seconds of a page**, nor while an input/textarea is focused,
  the on-screen keyboard is open, another modal is open, or the visitor is actively
  scrolling/touching (800ms idle required) — the same "don't compete for attention" bar as before,
  now enforced per-trigger rather than by one global timer.
- **Progressive, not flat, frequency capping**: dismissing it snoozes for 3 days the first time, 14
  the second, 60 the third, and never auto-shows again after that — plus a hard "at most one
  overlay per session" cap regardless of snooze state.
- Still not an intrusive interstitial: no full-screen takeover on phones (a bottom sheet capped at
  60% of the viewport height), dismissible by the X, "Not now", Esc, or a backdrop click, and its
  content lives inside an inert `<template>` that JS only clones into the live DOM once a trigger's
  conditions are met — so it adds nothing to the page's indexable text or initial render.
- Zero CLS from it, confirmed with a `PerformanceObserver("layout-shift")` (native `<dialog>`
  top-layer rendering doesn't participate in document flow at all, which is structurally why).
- Shares a slot with the push-notification prompt (`static/js/popup-coordinator.js`) so the two can
  never show in the same session — the overlay has priority; push waits for the next session.

### Per-page `noindex`, including a thin-content guard
Pages with no public-facing content value, or that are personal/duplicate, declare
`{% block robots %}noindex, ...{% endblock %}`:
- `noindex, nofollow`: your own profile, quiz-taking, quiz result, new-post form, favorites,
  rewards store (all personal or action pages).
- `noindex, follow`: search results, public profile pages (not worth ranking individually, but
  their outbound links — to a user's real posts — still carry weight), `/notes/` (permanently —
  it's a placeholder with no model, not a page that merely happens to be empty right now).
- **Thin-content guard, added this round:** quiz index, mock-test list, and the leaderboard can
  each genuinely have nothing in them (confirmed against the live dev database while building
  this: zero leaderboard/Hall-of-Fame rows at the time). Each now computes
  `apps.common.seo.robots_directive(has_content=..., filtered=...)` and passes it to its template
  as `seo_robots`, rather than a hardcoded `index, follow` — `noindex, follow` while empty,
  `index, follow` once real content exists, checked live on every request, not a one-time flag.
  The exact same `has_content` check gates each one's sitemap entry (see above) — one signal, not
  two independent judgment calls that could disagree.
- **Query-string variants, also covered by the same helper:** the leaderboard's `?period=weekly`/
  `?period=monthly` are the same canonical page as `?period=all`/no query (the `canonical_url`
  context processor has always been deliberately path-only), but previously rendered
  `index, follow` regardless of whether a query string was present at all. Any request with
  `request.GET` set now gets `noindex, follow` — covered by the same `robots_directive()` call via
  its `filtered` argument.

### Crawlable assets
- Real favicon set (`favicon.ico`, 16/32px PNGs, Apple touch icon) — generated from the site's own
  wordmark, not a generic default.
- `og-default.png` as the fallback social-share image for pages that don't set their own.

### Headings & alt text
- Every page has exactly one real `<h1>` tied to its actual content (this was a gap closed in the
  original SEO pass — home and quiz-results previously had none).
- Post and reward-tile images use real `alt` text (the post's title / the reward's own name) rather
  than an empty `alt=""` — the reward-store image was a regression this round found: it shipped
  with `alt=""` when the rewards app was first built, after the original pass had already fixed
  this same pattern for post images.
- Post and reward images now also carry real `width`/`height` HTML attributes (read from Django's
  `ImageFieldFile.width`/`.height`, not stored separately — no migration needed) so the browser can
  reserve the correct on-screen space before the image loads, without changing how any image is
  cropped or displayed (the CSS that actually renders them, `width:100%; height:auto`, is
  untouched). Feed thumbnails and reward-tile images also got `loading="lazy"` — both are
  routinely below the fold; a post's own detail-page hero image did not, since that one is often
  the page's LCP element and lazy-loading it would work against, not for, load performance.
  Measured directly with Lighthouse rather than assumed: CLS = 0 on every page sampled (see
  Performance below).

### Per-page metadata gaps this round closed
Two pages built after the original SEO pass were missing pieces every other content template
already had:
- `templates/gamification/rewards.html` had a title but no `meta_description`/OG/Twitter blocks at
  all, silently inheriting the generic site-wide description — fixed with a real
  `seo.rewardsDescription` string (both locales).
- `templates/accounts/public_profile.html` had the same gap. Fixed with a description built from
  the user's own bio when they have one (via the existing `meta_excerpt` filter, same as
  post/notice bodies), falling back to a short templated sentence built from their name when they
  don't.
- `templates/notices/notice_detail.html` had two real bugs, both found by `seo_audit` reporting raw
  numbers rather than a pass/fail: (1) the rendered `<title>` ran to 206 characters for a real
  notice — government notice titles routinely stack several clauses with commas, well past any
  page's title budget — now truncated (word-boundary-safe, via the existing `plain_excerpt`
  helper) for the `<title>`/OG/Twitter tags specifically, while the visible on-page `<h1>` and the
  JSON-LD `headline` still show the real, full, untruncated title; (2) the English meta
  description/OG description/JSON-LD description were **completely empty** for any notice without
  an AI-written `summary_en` — the common case for a freshly scraped notice, which has no
  `body_en` field at all to fall back to. Now falls back through `summary_en` → `summary_ne` →
  `body_ne` (Nepali text on an English page, not ideal, but real content beats an empty tag) →
  the generic site description as a last resort. The same empty-string bug existed in the actual
  on-page body paragraph a visitor sees, not just the metadata — fixed identically there.

### The audit tool: `manage.py seo_audit`
`apps/common/management/commands/seo_audit.py` crawls one real sample of each content type (both
locales) as an anonymous visitor via Django's own test client — not a live HTTP scrape, so it works
offline and needs no running server — and, with `--as-user <username>`, also the login-gated routes
as that user. For each page it reports status/redirect, title and description character counts,
`<link rel="canonical">`, meta robots, the full hreflang set, OG/Twitter tags, `<h1>` count, every
JSON-LD block's `@type` and whether it parses, sitemap membership, and robots.txt coverage — then
**exits non-zero** (a real CI gate, not just a report) on structural violations: a sitemap entry
that doesn't return 200 anonymously, is noindexed, or is robots.txt-blocked; non-reciprocal
hreflang; invalid JSON-LD; a wrong `<h1>` count; a missing/relative/query-stringed canonical.

Run it with: `python manage.py seo_audit` (anonymous only) or
`python manage.py seo_audit --as-user <username>` (adds the login-gated routes).

**Deliberately not gated on:** raw title/description character length. It's reported for every row
so a regression is visible, but doesn't fail the run — see the next section for why.

### Why pre-existing title length isn't gated or rewritten
Computing the *actual* rendered `<title>` length (the page-specific fragment **plus** the
` | {siteName}` suffix every single template appends) shows most of the site's original,
already-published, already-ranking titles running past the nominal 60-char (en) / 50-char (ne)
budget — not a new-page problem, a sitewide pattern from the original pass. Rewriting all of that
copy now, on pages the owner describes as "performing really good", risks hurting rankings that are
already working, for a guideline rather than a hard requirement — Google trims an overlong
`<title>` in the result snippet; it doesn't penalize the page for having one. This round only
brought one genuine outlier back in line with that existing norm (see `notices:detail` above, which
was 206 characters, not ~50-75 like everything else) rather than rewriting working copy to hit a
number exactly.

## What this doesn't cover

- **Performance data** — Core Web Vitals, actual search impressions/clicks/position, which queries
  are driving traffic. None of that is visible from the codebase; pull it from Search Console.
- **Content strategy** — this document is about technical/on-page SEO plumbing, not keyword
  strategy, backlink building, or content calendar.
- **Nepali copy review** — the SEO-facing Nepali strings (titles, descriptions) were written
  reusing vocabulary already validated elsewhere in the app, not by a native speaker dedicated to
  SEO copywriting. Worth a native-speaker pass if ranking for specific Nepali search terms matters.
  This round added two more: `seo.rewardsDescription` and `seo.publicProfileDescSuffix` (both in
  `messages/ne.json`).
- **A site-wide icon-accessibility pattern, not something this round introduced or fixed** —
  decorative `<svg class="icon"><use .../></svg>` icons across the whole template tree (every
  template, old and new) aren't marked `aria-hidden="true"`. The new gamification/rewards templates
  follow the exact same existing convention as everything else, so this isn't a regression from new
  pages — flagging it here rather than bulk-editing dozens of unrelated templates in an "SEO audit
  of new pages" pass.
- **The header/footer brand logo** (`<img class="brand-logo">`) has no HTML `width`/`height`
  attributes — Lighthouse's `unsized-images` audit flags it. It doesn't actually cause layout shift
  (its CSS class already fixes its size), and it's a pre-existing, two-places, two-different-sizes
  image outside this round's "new pages" scope — a trivial fix later, not done now.
- **`loksewa-telegram-join/` at the repo root is still unrelated to this site.** It's a Discourse
  forum theme component from an earlier, separate session; this is a plain Django app with no
  Discourse installation anywhere, so it was never connected to any page here. The real, live
  WhatsApp/Telegram prompt on this site is the community join banner described above — a different,
  later piece of work, not that component.
- **Root `/` redirects to `/ne/` with a 302, not a 301** — this is Django's own `i18n_patterns`
  machinery (`prefix_default_language=True`), not project code; changing it would mean overriding
  Django's `LocaleMiddleware` internals for a one-time, first-visit redirect. Flagged, not changed.
- **HTTP→HTTPS and www/non-www normalization, and static-asset cache headers** — both are
  infra-level (whatever eventually fronts the app in production — see `PLAN.md` §11, still an open
  item), not Django code to check or fix today.

## Page experience, measured (Lighthouse, mobile, local dev server)

Not Search Console data — this is `npx lighthouse ... --form-factor=mobile` run directly against
the local dev server for 4 key pages, the real numbers it reported, not an estimate:

| Page | LCP | CLS | TBT | Performance score |
|---|---|---|---|---|
| Home | 3.7s | 0 | 0ms | 0.87 |
| Quiz index | 5.3s | 0 | 20ms | 0.79 |
| Mock-test list | 4.9s | 0 | 0ms | 0.82 |
| Leaderboard | 5.2s | 0 | 0ms | 0.80 |

CLS = 0 across every page confirms this round's image `width`/`height` fix is actually working,
not just theoretically correct. LCP running 3.7-5.3s is **not representative of production** — this
is Django's `runserver` with no static-file compression/caching/CDN in front of it (there's no
production deployment yet at all, see `PLAN.md` §11); treat these as a CLS/TBT sanity check, not a
production performance baseline.

## Performance (fill in from Search Console / Analytics)

| Metric | Value | As of |
|---|---|---|
| Indexed pages | — | — |
| Impressions (28d) | — | — |
| Clicks (28d) | — | — |
| Avg. position | — | — |
| Top queries | — | — |

---
*Generated 2026-12-18, updated 2026-12-18 (community join overlay rebuilt as a modal `<dialog>` with
five show-triggers + `/community/event/` stat beacon, alongside the earlier `/go/<channel>/`
redirect) from the actual `backend/` codebase and live local-server checks — not a crawl or an
external audit tool's own report.*
