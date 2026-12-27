from django.conf import settings
from django.db import migrations

_DEFAULTS = [
    {
        "type": "pwa",
        "priority": 0,
        "title_ne": "एप इन्स्टल गर्नुहोस्",
        "title_en": "Install the app",
        "description_ne": "छिटो पहुँच र राम्रो अनुभवका लागि लोकसेवा नेटवर्क आफ्नो फोनमा इन्स्टल गर्नुहोस्।",
        "description_en": "Install Loksewa Network on your phone for faster access.",
        "primary_button_ne": "एप इन्स्टल गर्नुहोस्",
        "primary_button_en": "Install app",
        "maybe_later_ne": "पछि",
        "maybe_later_en": "Maybe later",
        "link_url": "",
    },
    {
        "type": "telegram",
        "priority": 1,
        "title_ne": "टेलिग्राम समूहमा जोडिनुहोस्",
        "title_en": "Join our Telegram group",
        "description_ne": "दैनिक अपडेट र नोट्स पाउन टेलिग्राममा जोडिनुहोस्।",
        "description_en": "Get daily updates and notes on Telegram.",
        "primary_button_ne": "टेलिग्राम जोइन गर्नुहोस्",
        "primary_button_en": "Join Telegram",
        "maybe_later_ne": "पछि",
        "maybe_later_en": "Maybe later",
        "link_url_setting": "TELEGRAM_GROUP_URL",
    },
    {
        "type": "whatsapp",
        "priority": 2,
        "title_ne": "WhatsApp च्यानल फलो गर्नुहोस्",
        "title_en": "Follow on WhatsApp",
        "description_ne": "अपडेटका लागि हाम्रो WhatsApp च्यानल फलो गर्नुहोस्।",
        "description_en": "Follow our WhatsApp Channel for updates.",
        "primary_button_ne": "फलो गर्नुहोस्",
        "primary_button_en": "Follow on WhatsApp",
        "maybe_later_ne": "पछि",
        "maybe_later_en": "Maybe later",
        "link_url_setting": "WHATSAPP_GROUP_URL",
    },
]


def seed_popups(apps, schema_editor):
    Popup = apps.get_model("popups", "Popup")
    PopupSettings = apps.get_model("popups", "PopupSettings")
    PopupSettings.objects.get_or_create(pk=1)
    for defaults in _DEFAULTS:
        defaults = dict(defaults)
        link_setting = defaults.pop("link_url_setting", None)
        if link_setting:
            defaults["link_url"] = getattr(settings, link_setting, "")
        Popup.objects.get_or_create(type=defaults.pop("type"), defaults=defaults)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("popups", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_popups, noop_reverse),
    ]
