import time

from django.core.management.base import BaseCommand

from apps.questions.ai_explain import ExplanationResponse, build_explanation_request, explanation_rows_from_response
from apps.questions.models import Explanation, Question, QuestionStatus


class Command(BaseCommand):
    help = (
        "Generates missing explanations for published questions via the Claude Batch API "
        "(PLAN.md §6). Costs real API usage — run deliberately, not on a schedule."
    )

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=50)

    def handle(self, *args, **options):
        import anthropic

        client = anthropic.Anthropic()

        # A question needs explaining if it doesn't already have all 4
        # rows (ne/en x standard/simple).
        candidates = []
        for q in Question.objects.filter(status=QuestionStatus.PUBLISHED)[: options["limit"]]:
            existing = set(Explanation.objects.filter(question=q).values_list("locale", "level"))
            needed = {(loc, lvl) for loc in ("ne", "en") for lvl in ("standard", "simple")}
            if needed - existing:
                candidates.append(q)

        if not candidates:
            self.stdout.write("Nothing to do — every published question already has all 4 explanation rows.")
            return

        self.stdout.write(f"Requesting explanations for {len(candidates)} question(s)...")
        requests = [build_explanation_request(q) for q in candidates]
        batch = client.messages.batches.create(requests=requests)
        self.stdout.write(f"Batch {batch.id} created, status={batch.processing_status}")

        while True:
            batch = client.messages.batches.retrieve(batch.id)
            if batch.processing_status == "ended":
                break
            self.stdout.write(f"  ...status={batch.processing_status}")
            time.sleep(10)

        self.stdout.write(
            f"Batch ended: succeeded={batch.request_counts.succeeded} errored={batch.request_counts.errored}"
        )

        created = 0
        for result in client.messages.batches.results(batch.id):
            if result.result.type != "succeeded":
                self.stdout.write(self.style.WARNING(f"  [{result.custom_id}] {result.result.type}"))
                continue

            msg = result.result.message
            text_block = next((b.text for b in msg.content if b.type == "text"), None)
            if not text_block:
                continue

            parsed = ExplanationResponse.model_validate_json(text_block)
            for row in explanation_rows_from_response(result.custom_id, parsed):
                Explanation.objects.update_or_create(
                    question_id=row["question_id"],
                    locale=row["locale"],
                    level=row["level"],
                    defaults={
                        "body": row["body"],
                        "distractor_notes": row["distractor_notes"],
                        "model": row["model"],
                    },
                )
                created += 1

        self.stdout.write(self.style.SUCCESS(f"Wrote {created} explanation row(s)."))
