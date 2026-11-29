from django.core.management.base import BaseCommand

from apps.exams.models import Exam

EXAMS = [
    dict(
        slug="kharidar",
        title_ne="खरिदार",
        title_en="Kharidar",
        description_ne="लोक सेवा आयोगको चौथो तहको परीक्षा।",
        description_en="Nepal PSC's 4th-level (Kharidar) examination.",
    ),
    dict(
        slug="nayab-subba",
        title_ne="नायब सुब्बा",
        title_en="Nayab Subba",
        description_ne="लोक सेवा आयोगको पाँचौं तहको परीक्षा।",
        description_en="Nepal PSC's 5th-level (Nayab Subba) examination.",
    ),
    dict(
        slug="adhikrit",
        title_ne="अधिकृत",
        title_en="Adhikrit",
        description_ne="लोक सेवा आयोगको राजपत्राङ्कित तृतीय श्रेणी अधिकृत परीक्षा।",
        description_en="Nepal PSC's Gazetted 3rd-class officer (Adhikrit) examination.",
    ),
]


class Command(BaseCommand):
    help = "Seeds the three launch exams (PLAN.md §2 decision 5). Idempotent."

    def handle(self, *args, **options):
        for data in EXAMS:
            _, created = Exam.objects.update_or_create(slug=data["slug"], defaults=data)
            self.stdout.write(f"{'✓ created' if created else '✓ updated'} {data['slug']}")
        self.stdout.write(f"\nexams table now has {Exam.objects.count()} row(s).")
