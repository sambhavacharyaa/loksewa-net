import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .models import Entitlement, MagicLinkToken, SocialAccount, User

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


def _get_or_create_entitlement(user: User) -> None:
    Entitlement.objects.get_or_create(user=user)


def sign_in(request):
    """The one page every locale's bottom-nav "You" tab links to when
    signed out — a plain Django template, session auth, no JWT handshake
    needed now that the browser talks to this server directly."""
    locale = getattr(request, "LANGUAGE_CODE", "ne")[:2]
    redirect_uri = request.build_absolute_uri(reverse("accounts:google_callback"))
    google_url = GOOGLE_AUTH_URL + "?" + urlencode(
        {
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "online",
            "prompt": "select_account",
        }
    )
    return render(request, "accounts/sign_in.html", {"google_url": google_url, "locale": locale})


def google_callback(request):
    code = request.GET.get("code")
    if not code:
        return redirect("accounts:sign_in")

    redirect_uri = request.build_absolute_uri(reverse("accounts:google_callback"))
    token_response = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=10,
    )
    if not token_response.ok:
        return render(request, "accounts/sign_in_error.html", {"detail": token_response.text}, status=400)

    google_access_token = token_response.json().get("access_token")
    userinfo = requests.get(
        GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {google_access_token}"}, timeout=10
    ).json()
    email = userinfo.get("email")
    if not email:
        return render(request, "accounts/sign_in_error.html", {"detail": "Google account has no email"}, status=400)

    user, created = User.objects.get_or_create(
        email=email, defaults={"name": userinfo.get("name"), "image": userinfo.get("picture")}
    )
    if created:
        user.set_unusable_password()
        user.email_verified_at = timezone.now()
        user.save()
    SocialAccount.objects.get_or_create(
        provider="google", provider_account_id=userinfo["sub"], defaults={"user": user}
    )
    _get_or_create_entitlement(user)

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("home")


@require_http_methods(["POST"])
def magic_link_request(request):
    email = (request.POST.get("email") or "").strip().lower()
    if not email:
        return render(request, "accounts/sign_in.html", {"error": "email_required"}, status=400)

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    MagicLinkToken.objects.create(
        email=email, token_hash=token_hash, expires_at=timezone.now() + timedelta(minutes=15)
    )

    verify_path = reverse("accounts:magic_link_verify")
    link = request.build_absolute_uri(f"{verify_path}?{urlencode({'token': raw_token, 'email': email})}")

    if settings.EMAIL_HOST:
        send_mail(
            subject="Your loksewa.net sign-in link",
            message=f"Sign in here (expires in 15 minutes): {link}",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
        )
    else:
        # No SMTP configured (local dev) — print rather than silently do
        # nothing, so the flow stays testable end to end.
        print(f"[magic-link] no EMAIL_HOST configured. Link for {email}: {link}", flush=True)

    return render(request, "accounts/verify_request.html")


def magic_link_verify(request):
    raw_token = request.GET.get("token")
    email = (request.GET.get("email") or "").strip().lower()
    if not raw_token or not email:
        return render(request, "accounts/sign_in_error.html", {"detail": "Missing token or email"}, status=400)

    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    try:
        link_token = MagicLinkToken.objects.get(token_hash=token_hash, email=email)
    except MagicLinkToken.DoesNotExist:
        return render(request, "accounts/sign_in_error.html", {"detail": "Invalid or already-used link"}, status=400)

    if link_token.used_at is not None:
        return render(request, "accounts/sign_in_error.html", {"detail": "This link has already been used"}, status=400)
    if link_token.expires_at < timezone.now():
        return render(request, "accounts/sign_in_error.html", {"detail": "This link has expired"}, status=400)

    link_token.used_at = timezone.now()
    link_token.save()

    user, created = User.objects.get_or_create(email=email)
    if created:
        user.set_unusable_password()
    user.email_verified_at = timezone.now()
    user.save()
    _get_or_create_entitlement(user)

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("home")


@require_http_methods(["POST"])
def sign_out(request):
    logout(request)
    return redirect("home")


@login_required
def profile(request):
    from apps.community.services import get_user_total_points
    from apps.quiz.models import TopicMastery
    from apps.quiz.services import get_current_streak

    mastery = (
        TopicMastery.objects.filter(user=request.user)
        .select_related("syllabus_node")
        .order_by("-last_seen_at")[:10]
    )
    return render(
        request,
        "accounts/profile.html",
        {
            "streak": get_current_streak(request.user),
            "points": get_user_total_points(request.user),
            "mastery": mastery,
        },
    )
