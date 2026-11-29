import uuid
from pathlib import Path

import openpyxl
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.common.slugify import slugify
from apps.exams.models import Exam, SyllabusNode
from apps.questions.models import Question, QuestionSource, QuestionStatus

# Read by header name, never by column letter (PLAN.md §7) — a sheet that
# adds/reorders columns still imports correctly, or fails loudly with a
# clear "expected X, found [...]" error instead of silently misreading data.
REQUIRED_COLUMNS = ["ID", "Subject", "Chapter/Lesson", "Question", "Option A", "Option B", "Option C", "Option D", "Answer"]
OPTIONAL_COLUMNS = ["Answer Text"]
ANSWER_KEYS = {"A": "a", "B": "b", "C": "c", "D": "d"}


class Command(BaseCommand):
    help = (
        "Imports real past-paper questions from an Excel question bank (PLAN.md §7). "
        "Idempotent — re-running only inserts rows not already imported (matched on the "
        "sheet's own ID column, stored in Question.source_ref)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            default=str(settings.BASE_DIR / "data" / "loksewa_question_bank.xlsx"),
            help="Path to the .xlsx file.",
        )
        parser.add_argument("--sheet", default="Questions", help="Sheet name to read.")
        parser.add_argument(
            "--exam",
            default="kharidar",
            help="Exam slug every imported question is filed under (this sheet has no per-row exam column).",
        )
        parser.add_argument(
            "--draft",
            action="store_true",
            help="Import as status=draft for admin review instead of publishing immediately.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Parse and validate only — print the report, write nothing to the database.",
        )

    def handle(self, *args, **options):
        path = Path(options["file"])
        if not path.exists():
            raise CommandError(f"File not found: {path}")

        try:
            exam = Exam.objects.get(slug=options["exam"])
        except Exam.DoesNotExist:
            raise CommandError(f"No Exam with slug={options['exam']!r}. Existing slugs: " + ", ".join(Exam.objects.values_list("slug", flat=True)))

        wb = openpyxl.load_workbook(path, data_only=True)
        if options["sheet"] not in wb.sheetnames:
            raise CommandError(f"Sheet {options['sheet']!r} not found. Sheets in file: {wb.sheetnames}")
        ws = wb[options["sheet"]]

        header_row = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
        col_index = {name: header_row.index(name) for name in header_row if name}
        missing = [c for c in REQUIRED_COLUMNS if c not in col_index]
        if missing:
            raise CommandError(f"Missing required column(s) {missing}. Headers found: {header_row}")

        dry_run = options["dry_run"]
        status = QuestionStatus.DRAFT if options["draft"] else QuestionStatus.PUBLISHED

        self.stdout.write(f"Sheet {options['sheet']!r}: headers OK, importing under exam={exam.slug!r}, status={status}.")
        if dry_run:
            self.stdout.write(self.style.WARNING("--dry-run: validating only, no database writes."))

        subject_nodes: dict[str, SyllabusNode] = {}
        chapter_nodes: dict[tuple[str, str], SyllabusNode] = {}
        next_sort_order = 0
        inserted = skipped_existing = skipped_invalid = 0
        warnings: list[str] = []

        def get(row, name):
            return row[col_index[name]]

        with transaction.atomic():
            for row in ws.iter_rows(min_row=2, values_only=True):
                row_id = get(row, "ID")
                if row_id is None:
                    continue  # trailing blank row

                subject = (get(row, "Subject") or "").strip()
                chapter = (get(row, "Chapter/Lesson") or "").strip()
                stem = (get(row, "Question") or "").strip()
                option_texts = {k: (get(row, f"Option {k}") or "").strip() for k in "ABCD"}
                answer_raw = str(get(row, "Answer") or "").strip().upper()

                if not subject or not chapter or not stem:
                    warnings.append(f"{row_id}: missing subject/chapter/question text — skipped")
                    skipped_invalid += 1
                    continue
                if any(not option_texts[k] for k in "ABCD"):
                    warnings.append(f"{row_id}: at least one option (A-D) is empty — skipped")
                    skipped_invalid += 1
                    continue
                if answer_raw not in ANSWER_KEYS:
                    warnings.append(f"{row_id}: unrecognized Answer value {answer_raw!r} (expected A-D) — skipped")
                    skipped_invalid += 1
                    continue

                if "Answer Text" in col_index:
                    answer_text = (get(row, "Answer Text") or "").strip()
                    if answer_text and answer_text != option_texts[answer_raw]:
                        warnings.append(
                            f"{row_id}: 'Answer Text' ({answer_text!r}) doesn't match "
                            f"Option {answer_raw} ({option_texts[answer_raw]!r}) — imported anyway, worth a manual look"
                        )

                # --- subject node (depth 0) ---
                if subject not in subject_nodes:
                    subject_slug = slugify(subject) or f"subject-{len(subject_nodes) + 1}"
                    if dry_run:
                        node = SyllabusNode(
                            id=uuid.uuid4(), exam=exam, slug=subject_slug, title_ne=subject, title_en=subject,
                            depth=0, path=subject_slug, sort_order=next_sort_order,
                        )
                    else:
                        node, _ = SyllabusNode.objects.get_or_create(
                            exam=exam,
                            slug=subject_slug,
                            defaults={
                                "id": uuid.uuid4(), "title_ne": subject, "title_en": subject,
                                "depth": 0, "path": subject_slug, "sort_order": next_sort_order,
                            },
                        )
                    next_sort_order += 1
                    subject_nodes[subject] = node
                subject_node = subject_nodes[subject]

                # --- chapter node (depth 1, parented to its subject) ---
                chapter_key = (subject, chapter)
                if chapter_key not in chapter_nodes:
                    chapter_slug = f"{subject_node.slug}-{slugify(chapter)}" or f"{subject_node.slug}-chapter-{len(chapter_nodes) + 1}"
                    if dry_run:
                        node = SyllabusNode(
                            id=uuid.uuid4(), exam=exam, parent=subject_node, slug=chapter_slug,
                            title_ne=chapter, title_en=chapter, depth=1,
                            path=f"{subject_node.path}/{chapter_slug}", sort_order=next_sort_order,
                        )
                    else:
                        node, _ = SyllabusNode.objects.get_or_create(
                            exam=exam,
                            slug=chapter_slug,
                            defaults={
                                "id": uuid.uuid4(), "parent": subject_node, "title_ne": chapter, "title_en": chapter,
                                "depth": 1, "path": f"{subject_node.path}/{chapter_slug}", "sort_order": next_sort_order,
                            },
                        )
                    next_sort_order += 1
                    chapter_nodes[chapter_key] = node
                chapter_node = chapter_nodes[chapter_key]

                if not dry_run and Question.objects.filter(syllabus_node=chapter_node, source_ref=str(row_id)).exists():
                    skipped_existing += 1
                    continue

                options = [{"key": k.lower(), "text_ne": option_texts[k]} for k in "ABCD"]
                if not dry_run:
                    Question.objects.create(
                        syllabus_node=chapter_node,
                        stem_ne=stem,
                        options=options,
                        correct_option_key=ANSWER_KEYS[answer_raw],
                        source=QuestionSource.PAST_PAPER,
                        status=status,
                        source_ref=str(row_id),
                    )
                inserted += 1

            if dry_run:
                transaction.set_rollback(True)

        self.stdout.write("")
        self.stdout.write(f"Subjects: {len(subject_nodes)}, Chapters: {len(chapter_nodes)}")
        self.stdout.write(self.style.SUCCESS(f"Inserted: {inserted}"))
        if skipped_existing:
            self.stdout.write(f"Skipped (already imported): {skipped_existing}")
        if skipped_invalid:
            self.stdout.write(self.style.WARNING(f"Skipped (invalid row): {skipped_invalid}"))
        for w in warnings:
            self.stdout.write(self.style.WARNING(f"  - {w}"))
        if not dry_run:
            total = Question.objects.filter(syllabus_node__exam=exam).count()
            self.stdout.write(f"{exam.slug} now has {total} question(s) total.")
