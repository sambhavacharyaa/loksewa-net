from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.common import views as common_views

# admin/ and i18n/setlang/ stay unprefixed — admin is a single tool, not
# per-locale content, and set_language has to be reachable before a
# locale prefix is even decided. accounts/ also stays unprefixed: Google's
# OAuth redirect_uri must match exactly what's registered in the Google
# Cloud Console, and a locale-prefixed callback would need a separate
# registered URI per locale (and again per environment) for no real
# benefit — google_callback always redirects to "home" regardless of
# locale, and LocaleMiddleware still picks up the right language from the
# django_language cookie even on an unprefixed URL. Everything else a
# student visits lives under i18n_patterns so /ne/... and /en/... match
# the original Next.js app's URL structure (PLAN.md §12).
urlpatterns = [
    path("admin/", admin.site.urls),
    # Not django.conf.urls.i18n's set_language — see its docstring in
    # apps/common/views.py for why a custom view replaces it.
    path("i18n/setlang/", common_views.set_language_view, name="set_language"),
    path("accounts/", include("apps.accounts.urls")),
    # A plain JSON API called from a service worker, not a page a
    # student navigates to — no locale prefix needed.
    path("push/", include("apps.notifications.urls")),
    # Click-tracked redirect to the WhatsApp/Telegram groups — a 302, not
    # content a student browses, so it stays unprefixed like push/.
    path("go/<str:channel>/", common_views.go_redirect, name="go_redirect"),
    # Analytics beacon for the popup system's funnel (sent via
    # sendBeacon) — not page content, stays unprefixed for the same
    # reason as push/ and go/.
    path("popups/", include("apps.popups.urls")),
    # Root, not /static/sw.js: a service worker's scope defaults to the
    # directory it's served from, and this one needs to cover every page.
    path("sw.js", common_views.service_worker, name="service_worker"),
    # Same reasoning as sw.js — a manifest's `scope` is relative to its
    # own URL unless set explicitly (it is, to "/", in the file itself),
    # but installability checks conventionally look for it at the root.
    path("manifest.json", common_views.manifest_json, name="manifest_json"),
    # Crawlers look for both at the site root, unprefixed, same as sw.js.
    path("robots.txt", common_views.robots_txt, name="robots_txt"),
    path("sitemap.xml", common_views.sitemap_xml, name="sitemap"),
]

urlpatterns += i18n_patterns(
    path("", common_views.home, name="home"),
    path("notes/", include("apps.notes.urls")),
    path("quiz/", include("apps.quiz.urls")),
    path("community/", include("apps.community.urls")),
    path("notices/", include("apps.notices.urls")),
    path("rewards/", include("apps.gamification.urls")),
    prefix_default_language=True,
)

if settings.DEBUG:
    # Dev-only: in production, media (user-uploaded post images) is served
    # by the web server/object storage in front of Django, not by Django
    # itself.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    # Dev-only tuning page for the quiz-fx sound/haptics module — never
    # registered (and so 404s) when DEBUG is off.
    urlpatterns += [path("dev/quiz-fx/", common_views.quiz_fx_dev, name="quiz_fx_dev")]
