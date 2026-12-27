"""
Django settings for loksewa.net.

The whole app, not just an API: Django owns the database, authentication
(plain sessions — no JWT handshake, since the browser talks to this
server directly), templates, and all business logic. The earlier Next.js
app is no longer the live frontend — see PLAN.md's top section for the
full history of that pivot.
"""

import os
from pathlib import Path

from celery.schedules import crontab
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env.local")
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key-do-not-use-in-production")
DEBUG = os.environ.get("DJANGO_DEBUG", "true").lower() == "true"
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]

# --- Production hardening (DEBUG=false only) ------------------------------
# Dev deliberately skips these: secure-only cookies break local plain-http
# testing, and `manage.py check --deploy` won't pass with DEBUG=true anyway
# (W018). Found and fixed while running a pre-production check — this
# project had never actually set any of these before.
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 7  # 1 week to start; raise once confirmed safe in prod
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = False  # preload submission is effectively one-way — opt in deliberately later
    CSRF_TRUSTED_ORIGINS = [
        f"https://{h}" for h in ALLOWED_HOSTS if h not in ("localhost", "127.0.0.1")
    ]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "apps.common",
    "apps.accounts",
    "apps.exams",
    "apps.questions",
    "apps.quiz",
    "apps.community",
    "apps.notices",
    "apps.notifications",
    "apps.gamification",
    "apps.notes",
    "apps.popups",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.common.context_processors.shell_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# --- Database ---------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("DB_NAME", "loksewa_dev"),
        "USER": os.environ.get("DB_USER", os.environ.get("USER", "postgres")),
        "PASSWORD": os.environ.get("DB_PASSWORD", ""),
        "HOST": os.environ.get("DB_HOST", "localhost"),
        "PORT": os.environ.get("DB_PORT", "5432"),
    }
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- i18n ---------------------------------------------------------------
# Nepali is the default locale and the source of truth for exam content
# (carried over from the original build's own convention, PLAN.md §12).
LANGUAGE_CODE = "ne"
LANGUAGES = [("ne", "Nepali"), ("en", "English")]
# Not using Django's gettext/.po i18n machinery — a custom JSON-dict-based
# `t` template tag (apps/common/templatetags/i18n_extras.py) is used
# instead, directly reusing the original Next.js build's messages/*.json
# content rather than re-translating everything through a .po toolchain
# this project has no other need for.
TIME_ZONE = "UTC"  # storage only — display timezone is Asia/Kathmandu, handled in templates
USE_I18N = True
USE_TZ = True

STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_URL = "static/"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "accounts:sign_in"
LOGIN_REDIRECT_URL = "home"

# --- This app's own config -------------------------------------------
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b-instruct-q4_K_M")
GOOGLE_OAUTH_CLIENT_ID = os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "")
GOOGLE_OAUTH_CLIENT_SECRET = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "")
SITE_URL = os.environ.get("SITE_URL", "http://localhost:8000")
EMAIL_HOST = os.environ.get("EMAIL_SERVER_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_SERVER_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_SERVER_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_SERVER_PASSWORD", "")
EMAIL_USE_TLS = True
DEFAULT_FROM_EMAIL = os.environ.get("EMAIL_FROM", "loksewa.net <no-reply@loksewa.net>")
VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY", "")
VAPID_SUBJECT = os.environ.get("VAPID_SUBJECT", "mailto:admin@loksewa.net")

# --- Community join banner -------------------------------------------
# Single source of truth for these two URLs — the sidebar/footer social
# icons and the "/go/<channel>/" click-tracking redirect all read from
# here instead of each hardcoding the link separately.
WHATSAPP_GROUP_URL = os.environ.get("WHATSAPP_GROUP_URL", "https://whatsapp.com/channel/0029Vb9mo6X65yD8Uv5cvF3q")
TELEGRAM_GROUP_URL = os.environ.get("TELEGRAM_GROUP_URL", "https://t.me/loksewa")
COMMUNITY_PROMPT_ENABLED = os.environ.get("COMMUNITY_PROMPT_ENABLED", "true").lower() == "true"
# Five independent "first signal wins" triggers (see community-prompt.js
# for the full guard list each still has to clear — idle scroll, no
# input focus, no other modal, the search-entry rule, etc.):
#   A) next page   — the 2nd+ page view this session, after this delay.
#   B) engaged     — FIRST_VISIT_SECONDS on the (page-1-only) first page,
#                    having scrolled at least SCROLL_PERCENT of it.
#   C) returning   — a visit on an earlier calendar day (page-1-only).
#   D) post-quiz   — the next non-excluded page after a quiz result.
#   E) exit-intent — desktop only, pointer leaving through the top edge.
COMMUNITY_PROMPT_NEXT_PAGE_SECONDS = int(os.environ.get("COMMUNITY_PROMPT_NEXT_PAGE_SECONDS", "3"))
COMMUNITY_PROMPT_FIRST_VISIT_SECONDS = int(os.environ.get("COMMUNITY_PROMPT_FIRST_VISIT_SECONDS", "15"))
COMMUNITY_PROMPT_SCROLL_PERCENT = int(os.environ.get("COMMUNITY_PROMPT_SCROLL_PERCENT", "25"))
COMMUNITY_PROMPT_RETURNING_SECONDS = int(os.environ.get("COMMUNITY_PROMPT_RETURNING_SECONDS", "5"))
COMMUNITY_PROMPT_POST_QUIZ_SECONDS = int(os.environ.get("COMMUNITY_PROMPT_POST_QUIZ_SECONDS", "2"))
# Progressive snooze after a dismiss, comma-separated days for the 1st,
# 2nd, 3rd dismissal; a 4th dismissal (beyond the list) never auto-shows
# again. Kept as a raw string (parsed client-side) rather than exploded
# into three settings, since the list itself — not just its values — is
# what a deployment might want to change (e.g. a 4-tier schedule).
COMMUNITY_PROMPT_SNOOZE_DAYS = os.environ.get("COMMUNITY_PROMPT_SNOOZE_DAYS", "3,14,60")
# Empty by default — the banner never shows a member count unless this is set.
COMMUNITY_MEMBER_COUNT_TEXT = os.environ.get("COMMUNITY_MEMBER_COUNT_TEXT", "")

# --- Celery --------------------------------------------------------------
CELERY_BROKER_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"
CELERY_BEAT_SCHEDULE = {
    "scrape-psc-every-30-minutes": {
        "task": "apps.notices.tasks.scrape_psc_notices",
        "schedule": 30 * 60,
    },
    "close-gamification-week": {
        "task": "apps.gamification.tasks.close_weekly_period",
        "schedule": crontab(day_of_week="monday", hour=0, minute=5),
    },
    "close-gamification-month": {
        "task": "apps.gamification.tasks.close_monthly_period",
        "schedule": crontab(day_of_month="1", hour=0, minute=10),
    },
}
