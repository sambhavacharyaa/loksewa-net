import re
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.exams.models import Exam
from apps.notes.models import Chapter, ChapterMCQ, Paper
from apps.notes.services import compute_reading_time_minutes, parse_front_matter, render_body

DEFAULT_CONTENT_ROOT = Path("data/content/notes/notes")

# The content folders use the PSC's full names; the pre-existing Exam
# rows (shared with the quiz bank) use shorter slugs for some levels.
LEVEL_FOLDER_TO_EXAM_SLUG = {"shakha-adhikrit": "adhikrit"}

_TABLE_ROW_RE = re.compile(r"^\|\s*(\d+)\s*\|(.*)\|(.*)\|(.*)\|(.*)\|\s*$")
_TITLE_RE = re.compile(r"^(.*?)\s*\(([^)]+)\)\s*$")
_PAPER_HEADING_RE = re.compile(r"^##\s*Paper\s+([IVX]+)\s*:?\s*(.*)$", re.I)

_MCQ_BLOCK_RE = re.compile(
    r"^###\s*Q(\d+)\s*\n(.*?)\n"
    r"-\s*A\)\s*(.*?)\n"
    r"-\s*B\)\s*(.*?)\n"
    r"-\s*C\)\s*(.*?)\n"
    r"-\s*D\)\s*(.*?)\n"
    r"\s*उत्तर:\s*([ABCDabcd])\s*\n"
    r"\s*व्याख्या:\s*(.*?)\s*$",
    re.M | re.S,
)


def _parse_index_md(text: str) -> list[dict]:
    """Returns one dict per chapter row: {order, title_ne, title_en,
    meta_description, file_path, paper_slug, chapter_slug}."""
    rows = []
    for line in text.splitlines():
        m = _TABLE_ROW_RE.match(line.strip())
        if not m:
            continue
        order_str, title_col, desc_col, file_col, _status_col = (c.strip() for c in m.groups())
        if title_col.lower() in ("title",):  # the header row itself also matches the pipe-table shape
            continue
        title_m = _TITLE_RE.match(title_col)
        title_ne, title_en = (title_m.group(1), title_m.group(2)) if title_m else (title_col, None)

        file_path = Path(file_col)
        parts = file_path.parts
        if len(parts) < 2:
            continue  # not the paper/chapter/file.pdf shape this importer expects
        paper_slug = parts[0]
        chapter_slug = parts[-2] if len(parts) >= 3 else file_path.stem

        rows.append(
            {
                "order": int(order_str),
                "title_ne": title_ne,
                "title_en": title_en,
                "meta_description": desc_col or None,
                "file_path": file_path,
                "paper_slug": paper_slug,
                "chapter_slug": chapter_slug,
            }
        )
    return rows


def _parse_paper_headings(text: str) -> dict[str, dict]:
    """Best-effort: some index.md files have a `## Paper I: <name> (<marks
    note>)` heading per paper (shakha-adhikrit, partly nayab-subba);
    kharidar has none at all. Returns {paper_slug_guess_by_order: {...}}
    keyed by the paper's 1-based order among the headings found — matched
    against the table rows' own paper slugs by position, not by name
    (the heading text and the file-path slug aren't always the same
    string)."""
    headings = {}
    roman_to_int = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6}
    for line in text.splitlines():
        m = _PAPER_HEADING_RE.match(line.strip())
        if not m:
            continue
        roman, rest = m.groups()
        n = roman_to_int.get(roman.upper())
        if not n:
            continue
        note_m = re.search(r"\(([^)]*)\)\s*$", rest)
        if note_m:
            note_text = note_m.group(1)
            name_ne = rest[: note_m.start()].strip()
            # Only kharidar/shakha-adhikrit-style "(preliminary, 100 MCQ, pass 45)"
            # parentheticals are a real marks scheme; nayab-subba's are a
            # descriptive subject note — fold those into the name instead.
            if re.search(r"\d|MCQ|pass|marks|पास|अंक", note_text, re.I):
                exam_marks = note_text
            else:
                exam_marks = None
                name_ne = name_ne or note_text
        else:
            name_ne, exam_marks = rest.strip(), None
        headings[n] = {"name_ne": name_ne or None, "exam_marks": exam_marks}
    return headings


def _parse_mcqs_md(text: str) -> list[dict]:
    mcqs = []
    for m in _MCQ_BLOCK_RE.finditer(text):
        n, question, a, b, c, d, correct, explanation = m.groups()
        mcqs.append(
            {
                "order": int(n),
                "question_ne": question.strip(),
                "options": [
                    {"key": "a", "text_ne": a.strip()},
                    {"key": "b", "text_ne": b.strip()},
                    {"key": "c", "text_ne": c.strip()},
                    {"key": "d", "text_ne": d.strip()},
                ],
                "correct_option_key": correct.lower(),
                "explanation_ne": explanation.strip(),
            }
        )
    return mcqs


class Command(BaseCommand):
    help = (
        "Imports Paper/Chapter rows from data/content/notes/notes/<level>/index.md, "
        "idempotent by (exam, paper slug, chapter slug). Every chapter imports as Draft — "
        "nothing here ever auto-publishes. Re-running always refreshes title/description/body "
        "from the source files (they're the source of truth) but never touches `status`, and "
        "only writes MCQs the first time a chapter has none (so admin corrections to MCQs "
        "already in the database survive a re-import)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--root", default=str(DEFAULT_CONTENT_ROOT), help="Path to the notes content root.")
        parser.add_argument("--level", help="Only import this one level slug (e.g. kharidar).")
        parser.add_argument("--dry-run", action="store_true", help="Parse and report only — write nothing.")

    def handle(self, *args, **options):
        root = Path(options["root"])
        if not root.is_absolute():
            root = Path(settings.BASE_DIR) / root
        if not root.exists():
            raise CommandError(f"Content root not found: {root}")

        dry_run = options["dry_run"]
        level_filter = options.get("level")

        created_papers = updated_papers = created_chapters = updated_chapters = 0
        created_mcq_sets = skipped_mcq_sets = 0

        for level_dir in sorted(p for p in root.iterdir() if p.is_dir()):
            if level_filter and level_dir.name != level_filter:
                continue
            index_path = level_dir / "index.md"
            if not index_path.exists():
                self.stdout.write(self.style.WARNING(f"{level_dir.name}: no index.md, skipped"))
                continue

            exam_slug = LEVEL_FOLDER_TO_EXAM_SLUG.get(level_dir.name, level_dir.name)
            try:
                exam = Exam.objects.get(slug=exam_slug)
            except Exam.DoesNotExist:
                self.stdout.write(self.style.ERROR(f"{level_dir.name}: no Exam with slug '{exam_slug}', skipped"))
                continue

            text = index_path.read_text(encoding="utf-8")
            rows = _parse_index_md(text)
            paper_headings = _parse_paper_headings(text)
            self.stdout.write(f"{level_dir.name}: {len(rows)} chapter row(s) in index.md")

            papers_by_slug: dict[str, Paper] = {}
            seen_paper_slugs_in_order: list[str] = []
            for row in rows:
                if row["paper_slug"] not in seen_paper_slugs_in_order:
                    seen_paper_slugs_in_order.append(row["paper_slug"])

            for position, paper_slug in enumerate(seen_paper_slugs_in_order, start=1):
                heading = paper_headings.get(position, {})
                paper_number_ne = "१२३४५६७८९"[position - 1] if position <= 9 else str(position)
                defaults = {
                    "name_ne": heading.get("name_ne") or f"पत्र {paper_number_ne}",
                    "name_en": f"Paper {position}",
                    "exam_marks": heading.get("exam_marks"),
                    "order": position,
                }
                if dry_run:
                    self.stdout.write(f"  [dry-run] Paper {paper_slug}: {defaults}")
                    continue
                paper, created = Paper.objects.update_or_create(exam=exam, slug=paper_slug, defaults=defaults)
                papers_by_slug[paper_slug] = paper
                created_papers += int(created)
                updated_papers += int(not created)

            for row in rows:
                chapter_dir = level_dir / row["file_path"].parent
                pdf_path = level_dir / row["file_path"]
                body_path = chapter_dir / "body.md"
                mcqs_path = chapter_dir / "mcqs.md"

                body_md = body_path.read_text(encoding="utf-8") if body_path.exists() else None
                front_matter = parse_front_matter(body_md) if body_md else {}

                meta_description = front_matter.get("meta_description") or row["meta_description"]
                syllabus_unit = front_matter.get("syllabus_unit")
                sources = front_matter.get("sources")

                defaults = {
                    "title_ne": row["title_ne"],
                    "title_en": row["title_en"],
                    "meta_description": meta_description,
                    "syllabus_unit": syllabus_unit,
                    "order": row["order"],
                }
                if body_md is not None:
                    body_html = render_body(body_md)
                    defaults["body_md"] = body_md
                    defaults["body_html"] = body_html
                    defaults["reading_time_minutes"] = compute_reading_time_minutes(body_md)
                    defaults["sources"] = sources

                if dry_run:
                    self.stdout.write(
                        f"  [dry-run] Chapter {row['paper_slug']}/{row['chapter_slug']}: "
                        f"body={'yes' if body_md else 'no'}, pdf={'yes' if pdf_path.exists() else 'no'}, "
                        f"mcqs={'yes' if mcqs_path.exists() else 'no'}"
                    )
                    continue

                paper = papers_by_slug.get(row["paper_slug"])
                if paper is None:
                    self.stdout.write(self.style.ERROR(f"  {row['chapter_slug']}: no matching Paper, skipped"))
                    continue

                existing = Chapter.objects.filter(paper=paper, slug=row["chapter_slug"]).first()
                content_changed = existing is None or (
                    body_md is not None and existing.body_html != defaults.get("body_html")
                )

                chapter, created = Chapter.objects.update_or_create(
                    paper=paper, slug=row["chapter_slug"], defaults=defaults
                )
                if content_changed:
                    chapter.content_updated_at = timezone.now()
                    chapter.save(update_fields=["content_updated_at"])

                if created and pdf_path.exists():
                    with open(pdf_path, "rb") as f:
                        chapter.pdf.save(pdf_path.name, File(f), save=True)
                elif not chapter.pdf and pdf_path.exists():
                    with open(pdf_path, "rb") as f:
                        chapter.pdf.save(pdf_path.name, File(f), save=True)

                created_chapters += int(created)
                updated_chapters += int(not created)

                if mcqs_path.exists() and not chapter.mcqs.exists():
                    mcqs = _parse_mcqs_md(mcqs_path.read_text(encoding="utf-8"))
                    for mcq in mcqs:
                        ChapterMCQ.objects.create(chapter=chapter, **mcq)
                    if mcqs:
                        created_mcq_sets += 1
                elif mcqs_path.exists():
                    skipped_mcq_sets += 1

        if dry_run:
            self.stdout.write(self.style.WARNING("--dry-run: no database writes made."))
            return

        self.stdout.write(
            self.style.SUCCESS(
                f"Papers: {created_papers} created, {updated_papers} updated. "
                f"Chapters: {created_chapters} created, {updated_chapters} updated. "
                f"MCQ sets: {created_mcq_sets} written, {skipped_mcq_sets} skipped (chapter already had MCQs)."
            )
        )
