from django.urls import path

from . import views

app_name = "notices"
urlpatterns = [
    # str, not slug: Post/Notice slugs are allow_unicode=True (Devanagari
    # titles are the common case), and Django's built-in `slug` path
    # converter only matches ASCII [-a-zA-Z0-9_]+ — it would 404 on every
    # Nepali-titled notice.
    path("<str:slug>/", views.notice_detail, name="detail"),
]
