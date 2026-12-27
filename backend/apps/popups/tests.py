import json

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse

from .models import Popup, PopupDailyStat, PopupSettings, PopupType
from .services import get_popup_config, invalidate_popup_config_cache, is_bot_user_agent


class PopupSeedMigrationTests(TestCase):
    def test_migration_created_exactly_three_popups(self):
        self.assertEqual(Popup.objects.count(), 3)
        self.assertEqual(set(Popup.objects.values_list("type", flat=True)), {"pwa", "telegram", "whatsapp"})
        self.assertTrue(PopupSettings.objects.filter(pk=1).exists())

    def test_seeded_links_come_from_settings(self):
        telegram = Popup.objects.get(type=PopupType.TELEGRAM)
        whatsapp = Popup.objects.get(type=PopupType.WHATSAPP)
        self.assertTrue(telegram.link_url)
        self.assertTrue(whatsapp.link_url)


class PopupValidationTests(TestCase):
    def test_telegram_link_must_match_prefix(self):
        popup = Popup.objects.get(type=PopupType.TELEGRAM)
        popup.link_url = "https://example.com/not-telegram"
        with self.assertRaises(ValidationError):
            popup.clean()

    def test_whatsapp_link_must_match_prefix(self):
        popup = Popup.objects.get(type=PopupType.WHATSAPP)
        popup.link_url = "https://example.com/not-whatsapp"
        with self.assertRaises(ValidationError):
            popup.clean()

    def test_delay_max_must_not_be_below_delay_min(self):
        popup = Popup.objects.get(type=PopupType.PWA)
        popup.delay_min_seconds = 20
        popup.delay_max_seconds = 10
        with self.assertRaises(ValidationError):
            popup.clean()

    def test_delay_min_floor(self):
        popup = Popup.objects.get(type=PopupType.PWA)
        popup.delay_min_seconds = 5
        popup.delay_max_seconds = 30
        with self.assertRaises(ValidationError):
            popup.clean()

    def test_valid_popup_passes_clean(self):
        popup = Popup.objects.get(type=PopupType.PWA)
        popup.delay_min_seconds = 15
        popup.delay_max_seconds = 30
        popup.clean()  # should not raise


class PopupConfigCacheTests(TestCase):
    def setUp(self):
        invalidate_popup_config_cache()

    def test_config_has_three_popups_and_settings(self):
        config = get_popup_config("en")
        self.assertEqual(len(config["popups"]), 3)
        self.assertIn("enabled", config)
        self.assertIn("maxPerSession", config)
        self.assertIn("closeLabel", config)
        self.assertIn("iosShareLabel", config)

    def test_config_is_cached(self):
        get_popup_config("en")
        cache_key = "popups:config:v1:en"
        self.assertIsNotNone(cache.get(cache_key))

    def test_saving_popup_invalidates_cache(self):
        get_popup_config("en")
        get_popup_config("ne")
        popup = Popup.objects.get(type=PopupType.TELEGRAM)
        popup.title_en = "Changed title"
        popup.save()
        self.assertIsNone(cache.get("popups:config:v1:en"))
        self.assertIsNone(cache.get("popups:config:v1:ne"))
        config = get_popup_config("en")
        telegram = next(p for p in config["popups"] if p["type"] == "telegram")
        self.assertEqual(telegram["title"], "Changed title")

    def test_saving_settings_invalidates_cache(self):
        get_popup_config("en")
        settings_row = PopupSettings.load()
        settings_row.max_per_session = 3
        settings_row.save()
        self.assertIsNone(cache.get("popups:config:v1:en"))
        config = get_popup_config("en")
        self.assertEqual(config["maxPerSession"], 3)

    def test_locale_fallback_to_ne_when_english_copy_blank(self):
        popup = Popup.objects.get(type=PopupType.PWA)
        popup.title_en = ""
        popup.title_ne = "नेपाली शीर्षक"
        popup.save()
        config = get_popup_config("en")
        pwa = next(p for p in config["popups"] if p["type"] == "pwa")
        self.assertEqual(pwa["title"], "नेपाली शीर्षक")


class IsBotUserAgentTests(TestCase):
    def test_known_bot_strings_are_detected(self):
        self.assertTrue(is_bot_user_agent("Mozilla/5.0 (compatible; Googlebot/2.1)"))
        self.assertTrue(is_bot_user_agent("facebookexternalhit/1.1"))

    def test_real_browser_is_not_a_bot(self):
        self.assertFalse(is_bot_user_agent("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) AppleWebKit/605.1.15"))

    def test_empty_user_agent_is_not_a_bot(self):
        self.assertFalse(is_bot_user_agent(""))


class PopupEventEndpointTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.url = reverse("popup_event")
        # The rate limiter keys off REMOTE_ADDR in Django's cache, which
        # (unlike the DB) isn't reset between tests by TestCase — without
        # this, an earlier test's calls count against a later one's.
        cache.clear()

    def _post(self, payload, **headers):
        return self.client.post(
            self.url,
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_ORIGIN="http://testserver",
            **headers,
        )

    def test_valid_event_increments_stat(self):
        response = self._post({"type": "telegram", "event": "impression", "version": 1})
        self.assertEqual(response.status_code, 200)
        stat = PopupDailyStat.objects.get(popup__type="telegram")
        self.assertEqual(stat.impressions, 1)

    def test_repeated_events_increment_atomically(self):
        for _ in range(3):
            self._post({"type": "whatsapp", "event": "dismiss", "version": 1})
        stat = PopupDailyStat.objects.get(popup__type="whatsapp")
        self.assertEqual(stat.dismissals, 3)

    def test_unknown_event_is_rejected(self):
        response = self._post({"type": "telegram", "event": "not-a-real-event"})
        self.assertEqual(response.status_code, 400)

    def test_unknown_popup_type_is_silently_accepted(self):
        response = self._post({"type": "not-a-real-popup", "event": "impression"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(PopupDailyStat.objects.filter(popup__type="not-a-real-popup").exists())

    def test_disabled_popup_is_silently_accepted_without_counting(self):
        popup = Popup.objects.get(type=PopupType.PWA)
        popup.enabled = False
        popup.save()
        response = self._post({"type": "pwa", "event": "impression"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(PopupDailyStat.objects.filter(popup=popup).exists())

    def test_cross_origin_request_is_rejected(self):
        response = self.client.post(
            self.url,
            data=json.dumps({"type": "telegram", "event": "impression"}),
            content_type="application/json",
            HTTP_ORIGIN="http://evil.example.com",
        )
        self.assertEqual(response.status_code, 400)

    def test_rate_limit_returns_429_after_threshold(self):
        for _ in range(60):
            self._post({"type": "telegram", "event": "impression"})
        response = self._post({"type": "telegram", "event": "impression"})
        self.assertEqual(response.status_code, 429)

    def test_bot_user_agent_is_ignored(self):
        response = self._post({"type": "telegram", "event": "impression"}, HTTP_USER_AGENT="Googlebot/2.1")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(PopupDailyStat.objects.filter(popup__type="telegram").exists())

    def test_get_is_not_allowed(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 405)


class GoRedirectTests(TestCase):
    def test_redirect_uses_popup_link_url_and_counts_click(self):
        popup = Popup.objects.get(type=PopupType.TELEGRAM)
        popup.link_url = "https://t.me/loksewa_test"
        popup.save()
        response = self.client.get("/go/telegram/")
        self.assertRedirects(response, "https://t.me/loksewa_test", fetch_redirect_response=False)
        stat = PopupDailyStat.objects.get(popup=popup)
        self.assertEqual(stat.clicks, 1)

    def test_second_click_same_day_increments_not_duplicates(self):
        self.client.get("/go/whatsapp/")
        self.client.get("/go/whatsapp/")
        popup = Popup.objects.get(type=PopupType.WHATSAPP)
        stat = PopupDailyStat.objects.get(popup=popup)
        self.assertEqual(stat.clicks, 2)

    def test_invalid_channel_is_404(self):
        response = self.client.get("/go/pwa/")
        self.assertEqual(response.status_code, 404)

    def test_popup_with_no_link_is_404(self):
        popup = Popup.objects.get(type=PopupType.TELEGRAM)
        popup.link_url = ""
        popup.save()
        response = self.client.get("/go/telegram/")
        self.assertEqual(response.status_code, 404)


class PopupAdminStatsAggregationTests(TestCase):
    def test_admin_changelist_renders_summary_for_staff(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        staff = User.objects.create_user(email="staff@example.com", is_staff=True, is_superuser=True)
        self.client.force_login(staff)
        response = self.client.get(reverse("admin:popups_popupdailystat_changelist"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("popup_stats_summary", response.context)
        self.assertEqual(len(response.context["popup_stats_summary"]), 3)
