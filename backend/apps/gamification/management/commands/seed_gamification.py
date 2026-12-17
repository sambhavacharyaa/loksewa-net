from django.core.management.base import BaseCommand

from apps.gamification.models import Badge, Level

LEVELS = [
    (0, "आकांक्षी", "Aspirant"),
    (100, "शिक्षार्थी", "Learner"),
    (500, "विद्वान", "Scholar"),
    (1500, "उपलब्धिकर्ता", "Achiever"),
    (5000, "टपर", "Topper"),
]

BADGES = [
    ("first_quiz", "पहिलो क्विज", "First Quiz", "पहिलो क्विज पूरा गर्नुभयो", "Completed your first quiz", "icon-star"),
    ("streak_7", "७-दिने स्ट्रिक", "7-Day Streak", "लगातार ७ दिन क्विज खेल्नुभयो", "7 days in a row", "icon-flame"),
    ("streak_30", "३०-दिने स्ट्रिक", "30-Day Streak", "लगातार ३० दिन क्विज खेल्नुभयो", "30 days in a row", "icon-flame"),
    ("perfect_score", "पूर्ण अंक", "Perfect Score", "क्विजमा सबै प्रश्न सही गर्नुभयो", "Got every question right", "icon-check"),
    ("weekly_top3", "साप्ताहिक शीर्ष ३", "Weekly Top 3", "यो हप्ताको शीर्ष ३ मा परियो", "Finished in the weekly top 3", "icon-trophy"),
    ("monthly_champion", "मासिक च्याम्पियन", "Monthly Champion", "यो महिनाको नम्बर १", "Number 1 for the month", "icon-trophy"),
]


class Command(BaseCommand):
    help = "Seeds the 5 gamification levels and 6 badges (idempotent — safe to re-run)."

    def handle(self, *args, **options):
        for min_points, name_ne, name_en in LEVELS:
            Level.objects.update_or_create(
                min_points=min_points, defaults={"name_ne": name_ne, "name_en": name_en}
            )
        for slug, name_ne, name_en, desc_ne, desc_en, icon in BADGES:
            Badge.objects.update_or_create(
                slug=slug,
                defaults={
                    "name_ne": name_ne,
                    "name_en": name_en,
                    "description_ne": desc_ne,
                    "description_en": desc_en,
                    "icon": icon,
                },
            )
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(LEVELS)} levels and {len(BADGES)} badges."))
