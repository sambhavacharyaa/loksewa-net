import uuid

from django.core.management.base import BaseCommand

from apps.common.slugify import slugify
from apps.exams.models import Exam, SyllabusNode
from apps.questions.models import Question, QuestionStatus

# Placeholder/dev content, NOT real past-paper questions — the real
# Excel-based past-paper import (PLAN.md §3) needs the actual source
# file, which isn't present in this repo checkout. This exists only so
# the quiz/mock-test flow has something real to click through and test
# end to end.
SAMPLE_QUESTIONS = [
    dict(
        topic="नेपालको संविधान",
        topic_en="Constitution of Nepal",
        stem_ne="नेपालको संविधान कहिले जारी भएको हो?",
        stem_en="When was the Constitution of Nepal promulgated?",
        options=[
            {"key": "a", "text_ne": "२०७२ असोज ३", "text_en": "2015 September 20"},
            {"key": "b", "text_ne": "२०६३ जेठ ४", "text_en": "2006 May 18"},
            {"key": "c", "text_ne": "२०४७ कात्तिक २३", "text_en": "1990 November 9"},
            {"key": "d", "text_ne": "२०५१ चैत १५", "text_en": "1994 March 29"},
        ],
        correct="a",
    ),
    dict(
        topic="नेपालको संविधान",
        topic_en="Constitution of Nepal",
        stem_ne="नेपालको संविधानमा कुल कति धारा छन्?",
        stem_en="How many articles does the Constitution of Nepal have?",
        options=[
            {"key": "a", "text_ne": "३०८", "text_en": "308"},
            {"key": "b", "text_ne": "३३", "text_en": "33"},
            {"key": "c", "text_ne": "३९५", "text_en": "395"},
            {"key": "d", "text_ne": "२५१", "text_en": "251"},
        ],
        correct="c",
    ),
    dict(
        topic="नेपालको संविधान",
        topic_en="Constitution of Nepal",
        stem_ne="संघीय संसदका कति सदन छन्?",
        stem_en="How many houses does the Federal Parliament have?",
        options=[
            {"key": "a", "text_ne": "एक", "text_en": "One"},
            {"key": "b", "text_ne": "दुई", "text_en": "Two"},
            {"key": "c", "text_ne": "तीन", "text_en": "Three"},
            {"key": "d", "text_ne": "चार", "text_en": "Four"},
        ],
        correct="b",
    ),
    dict(
        topic="सामान्य ज्ञान",
        topic_en="General Knowledge",
        stem_ne="नेपालको राष्ट्रिय फूल के हो?",
        stem_en="What is the national flower of Nepal?",
        options=[
            {"key": "a", "text_ne": "गुराँस", "text_en": "Rhododendron"},
            {"key": "b", "text_ne": "कमल", "text_en": "Lotus"},
            {"key": "c", "text_ne": "सूर्यमुखी", "text_en": "Sunflower"},
            {"key": "d", "text_ne": "गुलाब", "text_en": "Rose"},
        ],
        correct="a",
    ),
    dict(
        topic="सामान्य ज्ञान",
        topic_en="General Knowledge",
        stem_ne="नेपालको सबैभन्दा अग्लो हिमचुली कुन हो?",
        stem_en="What is the highest mountain peak in Nepal?",
        options=[
            {"key": "a", "text_ne": "कञ्चनजंघा", "text_en": "Kanchenjunga"},
            {"key": "b", "text_ne": "सगरमाथा", "text_en": "Sagarmatha (Everest)"},
            {"key": "c", "text_ne": "अन्नपूर्ण", "text_en": "Annapurna"},
            {"key": "d", "text_ne": "मनास्लु", "text_en": "Manaslu"},
        ],
        correct="b",
    ),
    dict(
        topic="सामान्य ज्ञान",
        topic_en="General Knowledge",
        stem_ne="नेपालको एकमात्र ................. नदी कुन हो जो दक्षिणबाट उत्तरतिर बग्छ?",
        stem_en="Which river in Nepal is known for flowing from south to north (locally)?",
        options=[
            {"key": "a", "text_ne": "कोशी", "text_en": "Koshi"},
            {"key": "b", "text_ne": "रापती", "text_en": "Rapti"},
            {"key": "c", "text_ne": "कमला", "text_en": "Kamala"},
            {"key": "d", "text_ne": "मेची", "text_en": "Mechi"},
        ],
        correct="b",
    ),
]


class Command(BaseCommand):
    help = "Seeds sample/placeholder questions under the kharidar exam for end-to-end quiz testing. Idempotent."

    def handle(self, *args, **options):
        exam = Exam.objects.get(slug="kharidar")
        created_count = 0
        for q in SAMPLE_QUESTIONS:
            node_slug = slugify(q["topic"])
            node, _ = SyllabusNode.objects.get_or_create(
                exam=exam,
                slug=node_slug,
                defaults={
                    "id": uuid.uuid4(),
                    "title_ne": q["topic"],
                    "title_en": q["topic_en"],
                    "depth": 0,
                    "path": node_slug,
                },
            )
            _, created = Question.objects.get_or_create(
                syllabus_node=node,
                stem_ne=q["stem_ne"],
                defaults={
                    "stem_en": q["stem_en"],
                    "options": q["options"],
                    "correct_option_key": q["correct"],
                    "status": QuestionStatus.PUBLISHED,
                },
            )
            created_count += created

        self.stdout.write(f"✓ {created_count} new sample question(s) created.")
        self.stdout.write(f"questions table now has {Question.objects.count()} row(s).")
