from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.common import views as common_views

# admin/ and i18n/setlang/ stay unprefixed — admin is a single tool, not
# per-locale content, and set_language has to be reachable before a
# locale prefix is even decided. Everything a student visits lives under
# i18n_patterns so /ne/... and /en/... match the original Next.js app's
# URL structure (PLAN.md §12).
urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),
    # A plain JSON API called from a service worker, not a page a
    # student navigates to — no locale prefix needed.
    path("push/", include("apps.notifications.urls")),
]

urlpatterns += i18n_patterns(
    path("", common_views.home, name="home"),
    path("notes/", common_views.notes, name="notes"),
    path("accounts/", include("apps.accounts.urls")),
    path("quiz/", include("apps.quiz.urls")),
    path("community/", include("apps.community.urls")),
    path("notices/", include("apps.notices.urls")),
    prefix_default_language=True,
)

if settings.DEBUG:
    # Dev-only: in production, media (user-uploaded post images) is served
    # by the web server/object storage in front of Django, not by Django
    # itself.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
