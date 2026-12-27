import re
import time

import markdown
import nh3
from django.core import signing
from django.db import transaction
from django.db.models import Q
from django.db.models.functions import Greatest

from .models import Chapter, ChapterQuizResult, ChapterStatus

# --- Markdown rendering + sanitization --------------------------------------

_FRONT_MATTER_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
_FRONT_MATTER_LIST_ITEM_RE = re.compile(r'^\s*-\s*"?(.*?)"?\s*$')
_FRONT_MATTER_KEY_RE = re.compile(r'^([a-zA-Z_][a-zA-Z0-9_]*):\s*(.*)$')


def parse_front_matter(raw_md: str) -> dict:
    """A tiny hand-rolled parser for `body.md`'s front matter — just
    `key: "value"` pairs and one-level `key:` + indented `- "item"`
    lists (used by `sources`), not a general YAML parser. Avoids a third
    new dependency for a format this project fully controls."""
    m = _FRONT_MATTER_RE.match(raw_md or "")
    if not m:
        return {}
    data: dict = {}
    current_list_key = None
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        list_item = _FRONT_MATTER_LIST_ITEM_RE.match(line) if line.startswith(("  ", "\t")) else None
        if list_item and current_list_key:
            data.setdefault(current_list_key, []).append(list_item.group(1))
            continue
        key_match = _FRONT_MATTER_KEY_RE.match(line)
        if not key_match:
            continue
        key, value = key_match.groups()
        value = value.strip()
        if value == "":
            current_list_key = key
            data[key] = []
        else:
            current_list_key = None
            data[key] = value.strip('"')
    return data

_ALLOWED_TAGS = {
    "h2", "h3", "h4", "p", "strong", "em", "ul", "ol", "li",
    "table", "thead", "tbody", "tr", "th", "td",
    "blockquote", "details", "summary", "a", "code", "pre", "br", "hr", "sup", "sub",
}
_ALLOWED_ATTRS = {
    "*": {"id"},
    "a": {"href", "title", "target"},
    "th": {"align"},
    "td": {"align"},
}


def strip_front_matter(raw_md: str) -> str:
    """`body.md`'s own YAML front matter is parsed separately by
    `import_notes` — this just drops it before rendering so it never
    leaks into the body itself."""
    return _FRONT_MATTER_RE.sub("", raw_md, count=1)


def render_body(raw_md: str) -> str:
    """Markdown -> sanitized HTML, run once on import/save, never on the
    request path. `toc` gives every h2/h3 a stable `id` for the sidebar
    TOC; `md_in_html` lets a hand-written `<details markdown="1">` block
    (the subjective-question answer outlines) have real Markdown — lists,
    bold — inside it instead of being frozen as raw, unprocessed text."""
    body = strip_front_matter(raw_md)
    body = _HTML_COMMENT_RE.sub("", body)
    md = markdown.Markdown(extensions=["extra", "toc", "sane_lists", "md_in_html"])
    html = md.convert(body)
    return nh3.clean(html, tags=_ALLOWED_TAGS, attributes=_ALLOWED_ATTRS, link_rel="noopener noreferrer")


def compute_reading_time_minutes(raw_md: str) -> int:
    """~200 words/minute, same rough heuristic regardless of script —
    good enough for a "~N min read" label, not a precise claim."""
    word_count = len(strip_front_matter(raw_md or "").split())
    return max(1, round(word_count / 200))


_HEADING_RE = re.compile(r'<h([234])\s+id="([^"]*)"[^>]*>(.*?)</h\1>', re.S)
_TAG_RE = re.compile(r"<[^>]+>")


def extract_toc(body_html: str) -> list[dict]:
    """Walks the already-rendered, already-sanitized body HTML for its
    h2/h3/h4 ids — reading the real output rather than re-running
    `markdown.Markdown` a second time just to get its `.toc_tokens`,
    which would mean keeping two renders of the same source in sync."""
    return [
        {"id": heading_id, "text": _TAG_RE.sub("", text).strip(), "level": int(level)}
        for level, heading_id, text in _HEADING_RE.findall(body_html or "")
    ]


# --- Search ------------------------------------------------------------------


def search_chapters(query: str, limit: int = 20):
    """Plain `icontains` over title + a few keyword-bearing fields — same
    convention as `apps.community.services.search_posts`; no pg_trgm."""
    return (
        Chapter.objects.filter(status=ChapterStatus.PUBLISHED)
        .filter(
            Q(title_ne__icontains=query)
            | Q(title_en__icontains=query)
            | Q(syllabus_unit__icontains=query)
            | Q(meta_description__icontains=query)
        )
        .select_related("paper", "paper__exam")
        .order_by("paper__exam__slug", "order")[:limit]
    )


# --- Quiz: stateless start token + server-side scoring -----------------------

_QUIZ_TOKEN_SALT = "apps.notes.quiz_start"
MIN_SECONDS_BETWEEN_START_AND_SUBMIT = 30
PASSING_SCORE = 6
CHAPTER_QUIZ_POINTS = 15


QUIZ_TOKEN_MAX_AGE_SECONDS = 3600  # a stale token (tab left open over an hour) just has to be re-issued


def issue_quiz_start_token(chapter_id) -> str:
    """A signed, stateless "I started this quiz at time T" token — no DB
    row needed just to enforce a minimum-time anti-abuse rule. Tampering
    (or an expired/mismatched chapter id) just makes `verify_quiz_elapsed_seconds`
    return None, which `submit_chapter_quiz` treats as "too fast" (no
    points), never a hard error — the quiz itself still scores and
    displays normally either way."""
    return signing.dumps({"chapter_id": str(chapter_id), "issued_at": time.time()}, salt=_QUIZ_TOKEN_SALT)


def verify_quiz_elapsed_seconds(token: str, chapter_id) -> float | None:
    """Returns real elapsed seconds since the token was issued, or None
    if it's missing/invalid/expired/for a different chapter."""
    if not token:
        return None
    try:
        data = signing.loads(token, salt=_QUIZ_TOKEN_SALT, max_age=QUIZ_TOKEN_MAX_AGE_SECONDS)
    except (signing.BadSignature, signing.SignatureExpired):
        return None
    if not isinstance(data, dict) or data.get("chapter_id") != str(chapter_id):
        return None
    issued_at = data.get("issued_at")
    if not isinstance(issued_at, (int, float)):
        return None
    return time.time() - issued_at


def score_answers(chapter: Chapter, answers: dict[str, str]) -> tuple[int, int, list[dict]]:
    """`answers` is {mcq_id: chosen_option_key}. Scores server-side from
    `ChapterMCQ.correct_option_key` — never trusts a client-sent score."""
    mcqs = list(chapter.mcqs.all())
    results = []
    score = 0
    for mcq in mcqs:
        chosen = answers.get(str(mcq.id))
        is_correct = chosen == mcq.correct_option_key
        if is_correct:
            score += 1
        results.append(
            {
                "mcq_id": str(mcq.id),
                "chosen_option_key": chosen,
                "correct_option_key": mcq.correct_option_key,
                "is_correct": is_correct,
                "explanation": mcq.explanation_ne,
            }
        )
    return score, len(mcqs), results


def submit_chapter_quiz(user, chapter: Chapter, answers: dict[str, str], token: str) -> dict:
    """Scores the quiz, always records the attempt (pass or fail), and
    awards points exactly once per (user, chapter) — only on a PASSING
    attempt, and only if at least `MIN_SECONDS_BETWEEN_START_AND_SUBMIT`
    really elapsed since the token was issued. A too-fast or failing
    attempt still updates `ChapterQuizResult` (so progress is visible)
    but never touches the points ledger.

    `user` may be None (anonymous) — the quiz still scores, nothing is
    persisted, consistent with "anyone can read, take the quiz and
    download without logging in"."""
    score, total, results = score_answers(chapter, answers)
    elapsed = verify_quiz_elapsed_seconds(token, chapter.id)
    too_fast = elapsed is None or elapsed < MIN_SECONDS_BETWEEN_START_AND_SUBMIT
    passed = total > 0 and score >= PASSING_SCORE

    awarded_points = 0
    if user is not None and user.is_authenticated:
        with transaction.atomic():
            result, _ = ChapterQuizResult.objects.select_for_update().get_or_create(
                user=user, chapter=chapter, defaults={"best_score": 0, "last_score": 0, "attempts_count": 0}
            )
            ChapterQuizResult.objects.filter(pk=result.pk).update(
                best_score=Greatest("best_score", score),
                last_score=score,
                attempts_count=result.attempts_count + 1,
            )

            if passed and not too_fast:
                from apps.gamification.services import is_eligible_to_score

                if is_eligible_to_score(user):
                    from apps.community.models import Contribution

                    _, created = Contribution.objects.get_or_create(
                        user=user,
                        kind="chapter_quiz_completed",
                        ref_key=str(chapter.id),
                        defaults={"points": CHAPTER_QUIZ_POINTS},
                    )
                    if created:
                        awarded_points = CHAPTER_QUIZ_POINTS

    return {
        "score": score,
        "total": total,
        "results": results,
        "passed": passed,
        "too_fast": too_fast,
        "awarded_points": awarded_points,
    }
